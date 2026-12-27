"""Review and explicitly accept template rows before calculating."""
from datetime import date
import pandas as pd
import streamlit as st
from . import files as f, ui
from .consumer import money
S=st.session_state
ALIASES={"attempt_id":["transaction_id","attempt"],"attempt_date":["date","transaction_date"],
         "payment_id":["obligation_id","invoice_id"],"bank_name":["bank"],"status":["outcome","result"],
         "amount":["amount_inr","value"],"decline_category":["reason","decline_type"],
         "attempt_number":["sequence","retry_number"],"event_date":["date"],
         "event_name":["name","description"],"event_type":["type"]}


def sample(period=None):
    if period:
        y,m=period
        return pd.DataFrame([[date(y,m,d).isoformat(),name,kind,v] for d,name,kind,v in [
            (3,"EMI","AUTOPAY",12000),(7,"Rent","AUTOPAY",5000),(10,"Salary","INCOME",30000),
            (15,"Insurance","AUTOPAY",2000),(19,"Supplies","PLANNED_EXPENSE",450)]],columns=f.EVENTS)
    return pd.DataFrame([[f"T{i}",p,f"2024-01-0{i}","Riverglass Bank" if i<4 else "Cloverpeak Bank",
        500,s,"TECHNICAL" if i==1 else "BUSINESS" if i==3 else "",2 if i==2 else 1]
        for i,(p,s) in enumerate([("P1","FAILED"),("P1","SUCCESS"),("P2","FAILED"),("P3","PENDING"),("P4","UNKNOWN")],1)],columns=f.ATTEMPTS)


def matching_headers(columns, fields):
    """Reuse the mapper's aliases, including normalized CSV and Excel headers."""
    return {k:next((name for name in (k,*ALIASES[k]) if name in columns),"Skip")
            for k in fields}


def other_module(columns, period):
    """Use distinctive field combinations. A shared date or amount alone is inconclusive."""
    fields = {key for key,value in matching_headers(columns,ALIASES).items() if value!="Skip"}
    business = {"attempt_id","status"}<=fields
    schedule = set(f.EVENTS)<=fields or {"event_name","event_type"}<=set(columns)
    if period and business and not set(f.EVENTS)<=fields:
        return "history"
    if not period and schedule and not set(f.REQUIRED_ATTEMPTS)<=fields:
        return "safety"
    return None


def show_mismatch(app,target):
    if target=="history":
        st.warning("**This looks like Business Payment History.**  \n"
                   "Past attempts and their outcomes cannot become scheduled events. "
                   "Open Payment History Analysis and choose the file again.",icon=":material/swap_horiz:")
        app.link("history","Open Payment History Analysis","import_history","secondary",":material/arrow_forward:")
    else:
        st.warning("**This looks like a Personal Payment Schedule.**  \n"
                   "Open AutoPay Safety Check, select the matching month and year, then choose the file "
                   "under Import a schedule. Nothing has been transferred.",icon=":material/swap_horiz:")
        app.link("safety","Open AutoPay Safety Check","import_safety","secondary",":material/arrow_forward:")


def templates(period):
    label = "schedule" if period else "history"
    example = sample(period)
    required = f.EVENTS if period else f.REQUIRED_ATTEMPTS
    ui.title("Import Personal Payment Schedule" if period else "Import Business Payment History",
             (f"Plan income, debits and expenses for {date(*period,1):%B %Y}. Use one event per row."
              if period else "Review past collections. Use one row per attempt, including retries."), surface=True)
    detail = ("Event types · "+", ".join(f.TYPES) if period else
              "Optional columns · "+", ".join(k for k in f.ATTEMPTS if k not in required))
    st.html('<div class="import-fields"><div class="stack"><strong>Required columns</strong>'+
            "".join(f"<span>{key}</span>" for key in required)+f'</div><div class="mini">{detail}</div></div>')
    st.caption(f"UTF-8 CSV or one plain XLSX sheet · {f.MAX_BYTES//1024**2} MiB ({f.MAX_BYTES:,} bytes) · "
               f"{f.MAX_ROWS:,} data rows · {f.MAX_COLS} columns · YYYY-MM-DD or DD/MM/YYYY")
    def downloads(name,df):
        with st.container(horizontal=True):
            for ext,content in [("csv",f.csv_bytes(df)),("xlsx",f.workbook({"Template":df}))]:
                st.download_button(name+" "+ext.upper(),content,f"{label}_{name}.{ext}",
                                   icon=":material/download:",on_click="ignore")
    downloads("Blank",example.iloc[:0])
    with st.expander("Blank and synthetic example templates"):
        st.caption("Use a blank template above for your data or download a filled example below.")
        downloads("Example",example)
        ui.table(example,hide_index=True,width="stretch")


def preview(data,valid,issues,dup,period,upload):
    rejected=len(data)-len(valid)
    checked=issues.loc[issues.Action.eq("Review"),"Row"].nunique()
    ui.title("Validation preview",f"{upload.name} · All {len(data):,} rows · Scroll to inspect rows before confirming.")
    ui.badges([(f"Uploaded {len(data):,}",ui.WHITE),(f"Accepted {len(valid):,}",ui.GREEN if len(valid) else ui.WHITE),
               (f"Rejected {rejected:,}",ui.CORAL if rejected else ui.WHITE),
               (f"Duplicate rows {dup:,}",ui.ORANGE if dup else ui.WHITE),
               (f"Review {checked:,}",ui.ORANGE if checked else ui.WHITE)])
    view=data.copy()
    view.insert(0,"Row",range(2,len(view)+2))
    flags=issues.groupby("Row").Action.first()
    view.insert(1,"Check",view.Row.map(flags).fillna("Accepted"))
    if not period and len(valid):
        view.insert(2,"Mapped status",view.Row.map(valid.set_index("row").status).fillna("—"))
    ui.table(view,hide_index=True,width="stretch",height=min(460,40+35*len(view)))
    if period:
        outside=issues.Reason.str.contains("Outside selected month",regex=False).sum()
        if outside:
            st.warning(f"{outside:,} of {len(data):,} rows fall outside {date(*period,1):%B %Y}. "
                       "Choose the matching month and year above or use a schedule for the selected month.")
    with st.expander("Field completeness"):
        st.dataframe(data.ne("").mean().mul(100).round(2).rename("Complete %"))
    if len(issues):
        st.dataframe(issues,hide_index=True,width="stretch")
        st.download_button("Download validation report",f.csv_bytes(issues),"validation.csv",on_click="ignore")
    if valid.empty:
        st.error("No rows passed validation. Correct the issues above before importing.")
        return None
    if rejected and not st.checkbox("I understand that rejected records will be excluded",
                                    key=f"ack_{upload.file_id}_{period}"):
        return None
    st.caption(f"Confirm to replace the current schedule with {len(valid):,} accepted events." if period else
               f"Confirm to analyse {len(valid):,} accepted attempts. Review flags stay included.")
    return valid,not rejected


def choose_file(label):
    # Streamlit 1.51 reads the HTTP buffer at server start, then reads the picker
    # limit when building the widget. Only lower that second value. Both pages
    # and every session use the same cap. read_file independently checks bytes.
    from streamlit import config
    limit = f.MAX_BYTES // 1024**2
    if config.get_option("server.maxUploadSize") > limit:
        config.set_option("server.maxUploadSize",limit)
    return st.file_uploader("Choose "+label+" file",type=["csv","xlsx"],key=f"upload_{label}_{S.get('epoch',0)}")


def review(app,period=None):
    label="schedule" if period else "history"
    templates(period)
    upload=choose_file(label)
    if upload is None:
        return None
    try:
        source=f.read_file(upload.name,upload.getvalue())
    except f.UploadError as exc:
        target=other_module(exc.headers,period)
        if target:
            show_mismatch(app,target)
        st.error(str(exc),icon=":material/error_outline:")
        return None
    target=other_module(source.columns,period)
    if target:
        st.caption(f"Found {len(source):,} data rows and {len(source.columns)} columns. Nothing imported.")
        show_mismatch(app,target)
        return None
    fields=f.EVENTS if period else f.ATTEMPTS
    defaults=matching_headers(source.columns,fields)
    selected={}
    try:
        with st.expander("Review column mapping"):
            options=["Skip",*source.columns]
            for k in fields:
                actual=st.selectbox(k,options,index=options.index(defaults[k]),key=f"map_{label}_{k}_{upload.file_id}")
                if actual!="Skip":
                    if actual in selected:
                        raise ValueError("Assign each source column once.")
                    selected[actual]=k
        data=source[list(selected)].rename(columns=selected)
        mapping={}
        if not period and "status" in data:
            unknown=sorted(set(data.status.str.upper())-set(f.STATUSES)-{""})
            if unknown:
                with st.expander("Map alternative statuses · unmapped values stay unknown"):
                    for i,status in enumerate(unknown[:20]):
                        st.text(status)
                        mapping[status]=st.selectbox(f"Status mapping {i+1}",f.STATUSES,index=3,key=f"status_{upload.file_id}_{i}")
                    if len(unknown)>20:
                        st.caption("Additional labels stay unknown. Standardise them in the template to map them.")
        valid,issues,dup=f.validate(data,period,mapping)
    except ValueError as exc:
        st.error(f"**Check the {label} file · {len(source):,} rows**  \n{exc}",icon=":material/error_outline:")
        st.caption("Review column mapping above or use the blank template for this page.")
        return None
    return preview(data,valid,issues,dup,period,upload)


def schedule_import(app,year,month,update):
    reviewed=review(app,(year,month))
    if reviewed is not None and st.button("Replace schedule with accepted rows",type="primary"):
        rows=[dict(Day=r.date.day,Name=r.event_name,Amount=r.paise/100,Type=r.event_type,Category="Other")
              for r in reviewed[0].itertuples()]
        update(rows)
        st.rerun()


def history(app):
    app.header("Payment History Analysis","Review attempts, completed outcomes and repeated payment obligations.","For businesses")
    st.caption("Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials.")
    with st.container(border=True):
        reviewed=review(app)
    if reviewed is not None:
        complete=st.checkbox("I supplied the complete attempt history for each obligation")
        if st.button("Analyse accepted rows",type="primary"):
            S.accepted=reviewed[0],bool(complete and reviewed[1])
    if "accepted" not in S:
        return
    data,complete=S.accepted
    ui.section("Last confirmed history","User-provided records")
    st.caption("Changing the preview does not replace these results until you confirm the new analysis.")
    totals=data.status.value_counts().reindex(f.STATUSES,fill_value=0)
    done=totals.SUCCESS+totals.FAILED
    approval=100*totals.SUCCESS/done if done else None
    ui.cards([("Attempts",len(data),"Accepted records","Each retry counts as another attempt."),
              ("Completed",int(done),"Success + failed","Pending and unknown are excluded."),
              ("Approval",ui.fmt(approval),"Completed only","Success divided by completed."),
              ("Failure rate",ui.fmt(100-approval if done else None),"Completed only","Failed divided by completed.")])
    ui.badges([(f"Successful {totals.SUCCESS}",ui.GREEN),(f"Failed {totals.FAILED}",ui.CORAL),
               (f"Pending {totals.PENDING}",ui.ORANGE),(f"Unknown {totals.UNKNOWN}","#A0A0A3")])
    if done and st.button("Transfer approval to planner"):
        S.business=dict(a=float(approval),imported=True,method="Quick calculator",n=int(done))
        S.revision=S.get("revision",0)+1
        S.pop("result",None)
        app.go("planner")
    tabs=st.tabs(["Declines","Banks","Reporting periods","Obligations"])
    failed=data[data.status.eq("FAILED")]
    with tabs[0]:
        if len(failed):
            counts=failed.decline_category.replace({"OTHER":"UNCLASSIFIED","UNKNOWN":"UNCLASSIFIED"}).value_counts()
            counts=counts.reindex(["BUSINESS","TECHNICAL","UNCLASSIFIED"],fill_value=0)
            st.dataframe(pd.DataFrame({"Failures":counts,"Share %":counts*100/len(failed)}))
        else:
            st.caption("No failed attempts in this selection.")
        if data.paise.notna().all():
            for label,part in [("Attempted",data),("Successful attempts",data[data.status=="SUCCESS"]),("Failed attempts",failed)]:
                st.text(label+" · "+money(sum(int(v) for v in part.paise)))
        else:
            st.info("Incomplete amounts. Monetary totals are withheld.")
        st.caption("Failed value can include retries. Success describes the reported attempt. Settlement and revenue require separate evidence.")
    with tabs[1]:
        st.dataframe(f.breakdown(data.assign(bank=data.bank_name.replace("","Unspecified")),"bank"))
    with tabs[2]:
        freq=st.radio("Group dates",["Daily","Weekly","Monthly"],horizontal=True)
        groups=pd.to_datetime(data.date).dt.to_period({"Daily":"D","Weekly":"W","Monthly":"M"}[freq]).astype(str)
        st.dataframe(f.breakdown(data.assign(period=groups),"period"))
    with tabs[3]:
        ledger=f.obligations(data,complete)
        st.caption("Obligation totals require complete IDs, amounts, ordered attempts from 1 and final known outcomes. A recovery is a success after an earlier failure.")
        if ledger.empty:
            st.info("Supply payment IDs to distinguish obligations and retries.")
        else:
            extra=ledger.Attempts.sum()-len(ledger)
            st.write(f"Identified obligations {len(ledger)} · Repeat attempts {extra} ({ui.fmt(100*extra/ledger.Attempts.sum())}) · Observed recoveries {ledger.Recovered.sum()}")
            st.caption(f"{data.payment_id.eq('').sum()} attempts have no obligation ID.")
            if ledger.Value.notna().all() and data.payment_id.ne("").all():
                st.text("Unique value · "+money(ledger.Value.sum())+" | Recovered · "+money(ledger[ledger.Recovered].Value.sum())+
                         " | Observed outstanding · "+money(ledger[ledger.Latest=="FAILED"].Value.sum()))
            else:
                st.info("Incomplete or ambiguous histories. Obligation amounts are withheld.")
            ui.table(ledger.drop(columns="Value"),hide_index=True,width="stretch")
