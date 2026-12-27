"""Bounded in-memory template readers. Original row numbers survive validation."""
import csv
import io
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
    if ext not in (".csv",".xlsx") or (ext==".xlsx")!=data.startswith(b"PK\x03\x04"):
        raise UploadError("Choose a UTF-8 CSV or a genuine XLSX workbook.")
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
        raise UploadError("Cannot read this file. Use a UTF-8 CSV or one plain, unprotected XLSX worksheet.") from None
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
    data=frame.reindex(columns=fields,fill_value="").fillna("").astype(str)
    if period:
        def canonical(row):
            try:
                return (parse_date(row.event_date).date(),row.event_name.casefold(),
                        row.event_type.upper(),paise(row.amount))
            except ValueError:
                return tuple(row)
        duplicates=data.apply(canonical,axis=1).duplicated(keep=False)
    else:
        duplicates=data.duplicated(["attempt_id"],keep=False)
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
                status=record["status"].strip().upper()
                code=(mapping or {}).get(status,status)
                record["status"]=code if code in STATUSES else "UNKNOWN"
                if record["status"]=="UNKNOWN":
                    review.append("Unknown status")
                category=record["decline_category"].upper()
                record["decline_category"]=category if category in CATEGORIES else "UNKNOWN"
                if record["status"]=="FAILED" and record["decline_category"]=="UNKNOWN":
                    review.append("Unclassified failure")
                if record["attempt_number"]:
                    record["sequence"]=count(record["attempt_number"])
                    if record["sequence"]<1:
                        errors.append("Attempt numbers start at 1")
                else:
                    record["sequence"]=None
        except ValueError as exc:
            errors.append(str(exc))
        if not errors:
            record["row"]=i+2
            accepted.append(record)
        if errors or review:
            notes.append([i+2,"Rejected" if errors else "Review"," · ".join(errors+review)])
    valid=pd.DataFrame(accepted)
    if period and len(valid):
        valid["paise"]=valid.paise.astype("int64")
    if not period and len(valid):
        known=valid[valid.payment_id.ne("")]
        for _,g in known.groupby("payment_id"):
            if g.paise.nunique()>1 or (len(g)>1 and (g.sequence.isna().any() or g.sequence.duplicated().any())):
                notes.extend([i,"Review","Inconsistent amount or incomplete retry order"] for i in g.row)
    issues=pd.DataFrame(notes,columns=["Row","Action","Reason"]).drop_duplicates()
    return valid,issues,int(duplicates.sum())


def breakdown(frame,by):
    totals=pd.crosstab(frame[by],frame.status).reindex(columns=STATUSES,fill_value=0)
    done=totals.SUCCESS+totals.FAILED
    totals["Approval %"]=totals.SUCCESS.div(done.where(done>0))*100
    totals["Failure %"]=totals.FAILED.div(done.where(done>0))*100
    return totals


def obligations(data,complete=False):
    """Treat each ID as one obligation. Withhold amounts on incomplete retry histories."""
    results=[]
    for payment,g in data[data.payment_id.ne("")].groupby("payment_id"):
        g=g.sort_values(["date","sequence"])
        seq=g.sequence.tolist()
        ordered=(len(g)==1 or (g.sequence.isna().all() and g.date.is_unique) or
                 (g.sequence.notna().all() and not g.sequence.duplicated().any() and g.sequence.is_monotonic_increasing))
        final=g.status.iloc[-1] if ordered else "AMBIGUOUS"
        settled_before=g.iloc[:-1].status.eq("SUCCESS").any()
        recovered=final=="SUCCESS" and g.iloc[:-1].status.eq("FAILED").any() and not settled_before
        sequence_ok=seq==list(range(1,len(g)+1)) or (g.sequence.isna().all() and g.date.is_unique)
        reliable=(complete and sequence_ok and g.paise.notna().all()
                  and g.paise.nunique()==1 and final in ("FAILED","SUCCESS")
                  and not settled_before and g.status.isin(["SUCCESS","FAILED"]).all())
        results.append({"Payment":payment,"Attempts":len(g),"Latest":final,"Recovered":recovered,
                        "Value":int(g.paise.iloc[0]) if reliable else None})
    return pd.DataFrame(results,columns=["Payment","Attempts","Latest","Recovered","Value"])
