"""Bounded in-memory template readers. Original row numbers survive validation."""
import csv
import io
from itertools import groupby
import re
import zipfile
from datetime import datetime,date
from pathlib import Path
from defusedxml import ElementTree
from openpyxl import load_workbook
import xlsxwriter
import pandas as pd
from .consumer import paise,TYPES
from .business import count

ATTEMPTS="attempt_id payment_id attempt_date bank_name amount status decline_category attempt_number".split()
EVENTS="event_date event_name event_type amount".split()
REQUIRED_ATTEMPTS=["attempt_id","attempt_date","status"]
MAX_BYTES=2*1024**2
MAX_ROWS=5000
MAX_COLS=20
STATUSES=["SUCCESS","FAILED","PENDING","UNKNOWN"]
CATEGORIES=["BUSINESS","TECHNICAL","OTHER","UNKNOWN"]


def safe(value):
    if pd.isna(value):
        return ""
    if isinstance(value,str) and (value.lstrip().startswith(("=","+","-","@")) or value.startswith(("\t","\n","\r"))):
        return "'"+value
    return value


def csv_bytes(frame):
    return frame.map(safe).to_csv(index=False).encode("utf-8-sig")


def workbook(tables):
    out=io.BytesIO()
    options={"in_memory":True,"strings_to_formulas":False,"strings_to_urls":False,
             "default_date_format":"yyyy-mm-dd"}
    with xlsxwriter.Workbook(out,options) as book:
        bg,fg = ("#19191B","#FFFFFF") if list(tables)==["Template"] else ("#11243D","#65EAD9")
        heading=book.add_format({"bg_color":bg,"font_color":fg,"bold":True})
        for name,df in tables.items():
            sheet=book.add_worksheet(name[:31])
            sheet.write_row(0,0,[safe(x) for x in df.columns],heading)
            sheet.set_row(0,24)
            for i,row in enumerate(df.itertuples(index=False,name=None),1):
                sheet.write_row(i,0,[safe(x) for x in row])
            for j,column in enumerate(df.columns):
                width=max([len(str(column)),*df[column].astype(str).str.len().tolist()])
                sheet.set_column(j,j,min(72,max(15,width+4)))
            sheet.freeze_panes(1,0)
            if name!="Template" and len(df):
                sheet.autofilter(0,0,len(df),len(df.columns)-1)
    return out.getvalue()


class UploadError(ValueError):
    """User-safe diagnostics. Never expose exception details from file parsers."""

    def __init__(self, message, headers=()):
        super().__init__(message)
        self.headers = headers


def headers_of(row):
    return [re.sub(r"[\s-]+", "_", str(x).strip().lower()) if x is not None else "" for x in row]


def row_error(total, headers):
    return UploadError(
        f"Found {total:,} data rows. The limit is {MAX_ROWS:,} per file, excluding the header. "
        "No rows were imported. Split the file into smaller files and keep retries for each payment together.",
        headers,
    )


def xlsx_rows(data):
    last_row = 0
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        expanded = sum(x.file_size for x in entries)
        if len(entries)>100 or expanded>12*1024**2:
            raise UploadError(f"Workbook contains {len(entries):,} parts and expands to {expanded:,} bytes. "
                              "Limits are 100 parts and 12 MiB expanded.")
        names=archive.namelist()
        if len(set(names))!=len(names) or "xl/workbook.xml" not in names:
            raise UploadError("Invalid workbook. Save a fresh copy using the blank Excel template.")
        for item in entries:
            name=item.filename.lower()
            if item.flag_bits&1 or any(k in name for k in (".bin","vba","externallinks","embeddings","macrosheet","activex","connections.xml","querytables")):
                raise UploadError("Remove encryption, active content and external connections.")
            if name.endswith((".xml",".rels")):
                blob=archive.read(item)
                if b"macroenabled" in blob.lower():
                    raise UploadError("Macro-enabled files are unsupported.")
                for _,node in ElementTree.iterparse(io.BytesIO(blob),events=["end"]):
                    tag=node.tag.rsplit("}",1)[-1]
                    if tag in {"f","externalReference","definedName","formula"} or node.get("TargetMode","").lower()=="external":
                        raise UploadError("Use plain cells without formulas, named ranges or external links.")
                    if (tag in {"sheetProtection","protectedRange"} or
                            (tag=="workbookProtection" and any(v.lower() not in {"0","false",""} for v in node.attrib.values()))):
                        raise UploadError("Protected workbook or worksheet. Use an unprotected template copy.")
                    if tag in {"mergeCell","chartsheet"} or (tag=="sheet" and node.get("state","visible")!="visible"):
                        raise UploadError("Use one visible plain worksheet without merged cells or chart sheets.")
                    if tag=="row":
                        # Include gaps exactly as the worksheet reader does. Never expand a sparse sheet here.
                        last_row=max(last_row,int(node.get("r","0")))
                    node.clear()
    book=load_workbook(io.BytesIO(data),read_only=True,data_only=False,keep_links=False)
    try:
        if len(book.sheetnames)!=1:
            raise UploadError(f"Found {len(book.sheetnames)} sheets. Use exactly one worksheet.")
        sheet=book.active
        sheet.reset_dimensions()
        if last_row>MAX_ROWS+1:
            first = next(sheet.iter_rows(max_row=1, max_col=MAX_COLS, values_only=True), ())
            raise row_error(last_row-1, headers_of(first))
        for row in sheet.iter_rows():
            if any(cell.data_type in ("f","e") for cell in row):
                raise UploadError("Remove formulas or Excel errors.")
            yield [cell.value for cell in row]
    finally:
        book.close()


def read_file(filename,data):
    if not data:
        raise UploadError("The file is empty. Add a header and at least one data row.")
    if len(data)>MAX_BYTES:
        raise UploadError(f"File size is {len(data):,} bytes. The limit is {MAX_BYTES:,} bytes (2 MiB).")
    ext=Path(filename).suffix.lower()
    if ext==".xlsx" and data.startswith(bytes.fromhex("D0CF11E0")):
        raise UploadError("Encrypted or legacy workbook. Save an unprotected XLSX copy.")
    if ext not in (".csv",".xlsx"):
        raise UploadError("Unsupported file type. Choose a UTF-8 CSV or a plain XLSX worksheet.")
    if (ext==".xlsx")!=data.startswith(b"PK\x03\x04"):
        raise UploadError("Save this workbook as a genuine XLSX file." if ext==".xlsx" else
                          "This CSV contains a workbook. Upload the XLSX file or export a UTF-8 CSV.")
    rows=[]
    try:
        source=xlsx_rows(data) if ext==".xlsx" else csv.reader(io.StringIO(data.decode("utf-8-sig")),strict=True)
        for position,row in enumerate(source,1):
            if position>MAX_ROWS+1:
                # Count only. No over-limit data reaches validation or the preview.
                raise row_error(position-1+sum(1 for _ in source), headers_of(rows[0]))
            if len(row)>MAX_COLS:
                raise UploadError(f"Row {position:,} has {len(row):,} columns. The limit is {MAX_COLS}.")
            values=["" if x is None else str(x).strip() for x in row]
            for col,x in enumerate(values,1):
                where=f"Row {position:,}, column {col}"
                if x.startswith("="):
                    raise UploadError(f"{where} contains a formula. Use plain values.")
                if re.search(r"[\x00-\x1f]",x):
                    raise UploadError(f"{where} contains a control character. Use plain text.")
                if len(x)>160:
                    raise UploadError(f"{where} contains {len(x):,} characters. The limit is 160.")
            rows.append(values)
    except UploadError:
        raise
    except UnicodeDecodeError:
        raise UploadError("Save the CSV with UTF-8 encoding and try again.") from None
    except csv.Error:
        raise UploadError(f"Cannot read CSV row {len(rows)+1:,}. Check quotation marks and field lengths.") from None
    except Exception:
        raise UploadError("Cannot read the Excel workbook. Save a plain, unprotected single sheet." if ext==".xlsx"
                          else "Cannot read this CSV. Save it with UTF-8 encoding and comma separators.") from None
    if len(rows)<2 or len(rows[0])<2:
        raise UploadError(f"Found {max(0,len(rows)-1):,} data rows. Supply a header with at least two columns and one or more rows.")
    names=headers_of(rows[0])
    if "" in names or len(set(names))!=len(names):
        raise UploadError("Use distinct nonempty headers. Check for repeated names, spaces and hyphens.")
    for position,row in enumerate(rows[1:],2):
        if len(row)>len(names) or (ext==".csv" and len(row)!=len(names)):
            raise UploadError(f"Row {position:,} has {len(row)} columns. The header has {len(names)}.")
    return pd.DataFrame([row+[""]*(len(names)-len(row)) for row in rows[1:]],columns=names)


def parse_date(value):
    for fmt in ("%Y-%m-%d","%Y-%m-%d %H:%M:%S","%d/%m/%Y","%d-%m-%Y"):
        try:
            dt=datetime.strptime(str(value),fmt)
            if 1900<=dt.year<=2200:
                return dt
        except ValueError:
            continue
    raise ValueError("Use a valid date such as 2026-01-31.")


def validate(frame,period=None,mapping=None):
    required=EVENTS if period else REQUIRED_ATTEMPTS
    fields=EVENTS if period else ATTEMPTS
    if not set(required)<=set(frame.columns):
        raise ValueError("Missing columns · "+", ".join(k for k in required if k not in frame.columns))
    data=frame.reindex(columns=fields,fill_value="").astype("string").fillna("").astype(str)
    if period:
        def canonical(row):
            try:
                return (parse_date(row.event_date).date(),row.event_name.casefold(),
                        row.event_type.upper(),paise(row.amount))
            except ValueError:
                return tuple(row)
        duplicates=data.apply(canonical,axis=1).duplicated(keep=False)
    else:
        duplicates=data.attempt_id.ne("") & data.duplicated(["attempt_id"],keep=False)
    accepted=[]
    notes=[]
    for i,record in enumerate(data.to_dict("records")):
        errors=[]
        review=[]
        if duplicates.iloc[i]:
            errors.append("Duplicate entry or attempt ID")
        if any(not record[k].strip() for k in required):
            errors.append("Required value missing")
        try:
            when=parse_date(record[fields[0] if period else "attempt_date"])
            record["date"]=when
            if period and (when.year,when.month)!=period:
                errors.append("Outside selected month")
            if record["amount"]:
                record["paise"]=paise(record["amount"])
                if not record["paise"]:
                    errors.append("Amount must be positive")
            else:
                record["paise"]=None
            if period:
                record["event_type"]=record["event_type"].upper()
                if record["event_type"] not in TYPES:
                    errors.append("Unsupported event type")
            else:
                record["raw_status"]=record["status"]
                status=record["status"].strip().upper()
                code=(mapping or {}).get(status,status)
                record["status"]=code if code in STATUSES else "UNKNOWN"
                if record["status"]=="UNKNOWN":
                    review.append("Unknown status" if status=="UNKNOWN" else "Unsupported status mapped to UNKNOWN. Map it or correct the file.")
                record["raw_category"]=record["decline_category"]
                category=record["decline_category"].strip().upper()
                if category and record["status"]!="FAILED":
                    review.append("Failure reason on a non-failed outcome. Verify the status and reason.")
                record["decline_category"]=category if category in CATEGORIES else "UNKNOWN"
                if record["status"]=="FAILED" and record["decline_category"]=="UNKNOWN":
                    review.append("Unclassified failure")
                if record["attempt_number"]:
                    try:
                        if not re.fullmatch(r"[0-9]+(?:\.0+)?", record["attempt_number"]):
                            raise ValueError
                        record["sequence"]=count(record["attempt_number"])
                    except ValueError:
                        raise ValueError("Use a whole attempt number starting at 1.") from None
                    if record["sequence"]<1:
                        errors.append("Attempt numbers start at 1")
                else:
                    record["sequence"]=None
        except ValueError as exc:
            errors.append(str(exc))
        if not errors:
            record["row"]=i+2
            accepted.append(record)
        if errors:
            notes.append([i+2,"Rejected"," · ".join(errors+review)])
        else:
            notes.extend([i+2,"Review",warning] for warning in review)
    valid=pd.DataFrame(accepted)
    if period and len(valid):
        valid["paise"]=valid.paise.astype("int64")
    if not period and len(valid):
        for _,g,problem in histories(valid):
            if problem:
                notes.extend([r.row,"Review",problem] for r in g)
        notes.extend([i,"Review","Missing payment ID. Only attempt analysis is available."]
                     for i in valid.loc[valid.payment_id.eq(""),"row"])
    issues=pd.DataFrame(notes,columns=["Row","Action","Reason"]).drop_duplicates()
    return valid,issues,int(duplicates.sum())


def validation_counts(uploaded, accepted, issues):
    review = issues.loc[issues.Action.eq("Review"), "Row"]
    rejected = set(issues.loc[issues.Action.eq("Rejected"), "Row"])
    rows = set(accepted["row"]) if len(accepted) else set()
    if (len(rows) != len(accepted) or rows & rejected or rows | rejected != set(range(2, uploaded+2))
            or not set(review) <= rows):
        raise ValueError("Row counts do not reconcile. Review the file before continuing.")
    return dict(clean=len(rows - set(review)), flagged=review.nunique(), warnings=len(review),
                accepted=len(rows), rejected=len(rejected), uploaded=uploaded)


def failure_labels(data):
    reasons = data.decline_category.map({"BUSINESS":"Business decline", "TECHNICAL":"Technical decline",
                                         "OTHER":"Other"}).fillna("Unknown reason")
    return data.status.map({"SUCCESS":"Not applicable", "PENDING":"Not yet determined",
                            "UNKNOWN":"Outcome unknown"}).fillna(reasons)


def failure_quality(data):
    failed = data.status.eq("FAILED")
    raw = data.get("raw_category", data.decline_category).fillna("").str.strip().str.upper()
    reasons = raw[failed]
    n = len(reasons)
    known = int(reasons.isin(["BUSINESS", "TECHNICAL", "OTHER"]).sum())
    filled = int(reasons.ne("").sum())
    return {"Filled failure reasons":filled, "Known failure reasons":known,
            "Other failures":int(reasons.eq("OTHER").sum()),
            "Unknown reasons":n-known, "Blank reasons":n-filled,
            "Explicit UNKNOWN reasons":int(reasons.eq("UNKNOWN").sum()),
            "Failure field population %":100*raw.ne("").sum()/len(data) if len(data) else None,
            "Failed rows populated %":100*filled/n if n else None,
            "Known failure coverage %":100*known/n if n else None}


def breakdown(frame,by):
    totals=pd.crosstab(frame[by],frame.status).reindex(columns=STATUSES,fill_value=0)
    done=totals.SUCCESS+totals.FAILED
    totals.insert(0,"Attempts",totals.sum(axis=1))
    totals.insert(1,"Completed",done)
    totals["Approval %"]=totals.SUCCESS.div(done.where(done>0))*100
    totals["Failure %"]=totals.FAILED.div(done.where(done>0))*100
    for category in ("BUSINESS","TECHNICAL"):
        subset=frame.status.eq("FAILED") & frame.decline_category.eq(category)
        totals[category.title()+" declines"]=frame.loc[subset,by].value_counts().reindex(totals.index,fill_value=0)
    return totals


def history_check(group):
    """A numbered trail determines order even if a file was exported newest first."""
    if any(pd.isna(r.sequence) for r in group):
        return "Missing attempt number. Number every attempt from 1."
    if [r.sequence for r in group]!=list(range(1,len(group)+1)):
        return "Incomplete or repeated attempt numbers. Use consecutive numbers from 1."
    if any(a.date>b.date for a,b in zip(group,group[1:])):
        return "Attempt dates run backwards. Check retry order."
    if any(pd.isna(r.paise) or r.paise!=group[0].paise for r in group):
        return "Missing or conflicting amount for this payment."
    prior=group[:-1]
    if any(r.status=="SUCCESS" for r in prior):
        return "Another attempt follows success. Check the payment ID and duplicate outcomes."
    if any(r.status!="FAILED" for r in prior):
        return "Earlier pending or unknown outcome. Verify the history before counting a recovery."
    return ""


def histories(data):
    known=data[data.payment_id.ne("")].sort_values(["payment_id","sequence"],kind="stable")
    for payment,rows in groupby(known.itertuples(index=False),key=lambda row:row.payment_id):
        g=list(rows)
        yield payment,g,history_check(g)


def obligations(data,complete=False):
    """Only a complete, consistent trail can establish a final value or recovery."""
    results=[]
    for payment,g,problem in histories(data):
        final=g[-1].status if not problem else "AMBIGUOUS"
        trusted=complete and not problem
        closed=trusted and final in ("SUCCESS","FAILED")
        results.append({"Payment":payment,"Attempts":len(g),"Latest":final,
                        "Recovered":bool(closed and final=="SUCCESS" and len(g)>1),
                        "Value":int(g[0].paise) if closed else None,
                        "Review":problem})
    return pd.DataFrame(results,columns=["Payment","Attempts","Latest","Recovered","Value","Review"])


def history_summary(data,complete):
    """One result for the cards, drill-down tables and downloads. Amounts are in paise."""
    counts=data.status.value_counts().reindex(STATUSES,fill_value=0)
    done=int(counts.SUCCESS+counts.FAILED)
    yes=data.status.eq("SUCCESS")
    no=data.status.eq("FAILED")
    def value(amounts):
        return sum(map(int,amounts)) if amounts.notna().all() else None
    ledger=obligations(data,complete)
    trustworthy=complete and data.payment_id.ne("").all() and not ledger.Review.ne("").any()
    success=ledger.Latest.eq("SUCCESS")
    failed=ledger.Latest.eq("FAILED")
    classified=data.loc[no,"decline_category"].value_counts()
    bd=int(classified.get("BUSINESS",0))
    td=int(classified.get("TECHNICAL",0))
    recoveries=int(ledger.Recovered.sum())
    totals={
        "Attempts":len(data),"Unique obligations":len(ledger) if trustworthy else None,
        "Completed":done,"Successful":int(counts.SUCCESS),"Failed":int(counts.FAILED),
        "Pending":int(counts.PENDING),"Unknown":int(counts.UNKNOWN),
        "Approval rate":100*int(counts.SUCCESS)/done if done else None,
        "Failure rate":100*int(counts.FAILED)/done if done else None,
        "Business declines":bd,"Technical declines":td,"Other / unknown failures":int(no.sum())-bd-td,
        "Attempted value":value(data.paise),"Successful attempt value":value(data.loc[yes,"paise"]),
        "Failed attempt value":value(data.loc[no,"paise"])}
    totals.update(failure_quality(data))
    totals["Missing amounts"] = int(data.paise.isna().sum())
    for status in ("PENDING", "UNKNOWN"):
        totals[status.title()+" attempt value"] = value(data.loc[data.status.eq(status),"paise"])
    totals["Awaiting verification value"] = value(data.loc[~(yes | no), "paise"])
    total = totals["Attempted value"]
    totals["Unexplained difference"] = (None if total is None else
        total - sum(totals[k+" attempt value"] for k in ("Successful","Failed","Pending","Unknown")))
    grouped={
        "Unique bill value":value(data.drop_duplicates("payment_id").paise) if trustworthy else None,
        "Resolved bills":int(success.sum()),
        "Pending bills":int(ledger.Latest.eq("PENDING").sum()),
        "Unknown bills":int(ledger.Latest.eq("UNKNOWN").sum()),
        "Bill success rate":100*int(success.sum())/len(ledger) if len(ledger) else None,
        "First-attempt successes":int((success & ledger.Attempts.eq(1)).sum()),
        "Successful retries":recoveries,"Confirmed recoveries":recoveries,
        "Unresolved obligations":int((~success).sum()),"Last outcome failed":int(failed.sum()),
        "Pending / uncertain obligations":int((~(failed|success)).sum()),
        "Successful obligations":value(ledger.loc[success,"Value"]),
        "Recovered value":value(ledger.loc[ledger.Recovered.eq(True),"Value"]),
        "Outstanding after failure":value(ledger.loc[failed,"Value"]),
        "Repeat attempts":len(data)-len(ledger)}
    totals.update({k:v if trustworthy else None for k,v in grouped.items()})
    if not trustworthy:
        ledger["Recovered"] = None
        ledger["Value"] = None
    return totals,ledger


def attention(data, ledger):
    """Export only confirmed, structurally valid histories that lack a final success."""
    final = data.sort_values("sequence").drop_duplicates("payment_id", keep="last")
    rows = ledger.loc[ledger.Latest.ne("SUCCESS")].merge(
        final, left_on="Payment", right_on="payment_id", validate="one_to_one")
    reasons = {"FAILED": "Latest attempt failed. Confirm current status.",
               "PENDING": "Await provider confirmation.",
               "UNKNOWN": "Verify outcome with provider."}
    return pd.DataFrame({
        "Bill reference": rows.Payment,
        "Latest attempt date": rows.date.dt.strftime("%Y-%m-%d"),
        "Payment amount INR": rows.paise / 100,
        "Attempts": rows.Attempts,
        "Latest status": rows.Latest,
        "Failure category": failure_labels(rows),
        "Source category": rows.get("raw_category",rows.decline_category),
        "Review reason": rows.Latest.map(reasons),
    }).sort_values(["Latest status", "Latest attempt date"])
