"""Bounded in-memory template readers. Original row numbers survive validation."""
import csv
import io
import re
import zipfile
from datetime import datetime,date
from pathlib import Path
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
import xlsxwriter
import pandas as pd
from .consumer import paise,TYPES
from .business import count

ATTEMPTS="attempt_id payment_id attempt_date bank_name amount status decline_category attempt_number".split()
EVENTS="event_date event_name event_type amount".split()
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
        heading=book.add_format({"bg_color":"#11243D","font_color":"#65EAD9","bold":True})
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


def xlsx_rows(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        if len(entries)>100 or sum(x.file_size for x in entries)>12*1024**2:
            raise ValueError("The expanded workbook exceeds the limit.")
        names=archive.namelist()
        if len(set(names))!=len(names) or "xl/workbook.xml" not in names:
            raise ValueError("Invalid workbook.")
        for item in entries:
            name=item.filename.lower()
            if item.flag_bits&1 or any(k in name for k in (".bin","vba","externallinks","embeddings","macrosheet","activex","connections.xml","querytables")):
                raise ValueError("Remove encryption, active content and external connections.")
            if name.endswith((".xml",".rels")):
                blob=archive.read(item)
                if b"macroenabled" in blob.lower():
                    raise ValueError("Macro-enabled files are unsupported.")
                for _,node in ElementTree.iterparse(io.BytesIO(blob),events=["end"]):
                    tag=node.tag.rsplit("}",1)[-1]
                    if tag in {"f","externalReference","definedName","formula"} or node.get("TargetMode","").lower()=="external":
                        raise ValueError("Use plain cells without formulas, named ranges or external links.")
                    if tag=="row" and int(node.get("r","0"))>MAX_ROWS+1:
                        raise ValueError("Too many worksheet rows.")
                    node.clear()
    book=load_workbook(io.BytesIO(data),read_only=True,data_only=False,keep_links=False)
    try:
        if len(book.sheetnames)!=1:
            raise ValueError("Provide one worksheet.")
        sheet=book.active
        sheet.reset_dimensions()
        for row in sheet.iter_rows():
            if any(cell.data_type in ("f","e") for cell in row):
                raise ValueError("Remove formulas or Excel errors.")
            yield [cell.value for cell in row]
    finally:
        book.close()


def read_file(filename,data):
    if not data or len(data)>MAX_BYTES:
        raise ValueError("Choose a nonempty file up to 2 MiB.")
    ext=Path(filename).suffix.lower()
    if ext not in (".csv",".xlsx") or (ext==".xlsx")!=data.startswith(b"PK\x03\x04"):
        raise ValueError("Choose a UTF-8 CSV or a genuine XLSX workbook.")
    try:
        source=xlsx_rows(data) if ext==".xlsx" else csv.reader(io.StringIO(data.decode("utf-8-sig")),strict=True)
        rows=[]
        for row in source:
            if len(rows)>MAX_ROWS or len(row)>MAX_COLS:
                raise ValueError("Maximum 5,000 records and 20 columns.")
            values=["" if x is None else str(x).strip() for x in row]
            if any(len(x)>160 or re.search(r"[\x00-\x1f]",x) or x.startswith("=") for x in values):
                raise ValueError("Remove formulas, control characters or cells over 160 characters.")
            rows.append(values)
    except Exception:
        raise ValueError("Check the file format and size. Use one plain, unprotected sheet without formulas, links or macros.") from None
    if len(rows)<2 or len(rows[0])<2:
        raise ValueError("Supply a header and at least one row.")
    names=[re.sub(r"[\s-]+","_",x.lower()) for x in rows[0]]
    if "" in names or len(set(names))!=len(names):
        raise ValueError("Use distinct nonempty headers.")
    if any(len(r)>len(names) or (ext==".csv" and len(r)!=len(names)) for r in rows[1:]):
        raise ValueError("Row length differs from the header.")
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
    required=EVENTS if period else ["attempt_id","attempt_date","status"]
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
