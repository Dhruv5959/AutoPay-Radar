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
    if not period:
        st.caption("For recovery analysis include payment_id, amount and attempt_number from 1. Use SUCCESS, FAILED, PENDING or UNKNOWN. Keep each payment and all retries in one file.")
    downloads("Blank",example.iloc[:0])
    if not period:
        st.caption("For practice, upload the fictional coaching or gym payment history from the synthetic package. Use either format once.")
    with st.expander("Blank and synthetic example templates"):
        st.caption("Use a blank template above for your data or download a filled example below.")
        downloads("Example",example)
        ui.table(example,hide_index=True,width="stretch")


def switch_period(target):
    version=S.get("event_version",0)
    S[f"year{version}"],S[f"month{version}"]=target


def show_dates(data,period):
    field="event_date" if period else "attempt_date"
    dates=[]
    for raw in data[field].unique():
        try:
            dates.append(f.parse_date(raw))
        except ValueError:
            continue
    if not dates:
        st.warning("No valid dates detected. Use YYYY-MM-DD or DD/MM/YYYY.")
        return
    st.caption(f"Detected dates · {min(dates):%d %b %Y} – {max(dates):%d %b %Y}")
    if not period:
        return
    periods=sorted({(d.year,d.month) for d in dates})
    label=lambda p:date(*p,1).strftime("%B %Y")
    if len(periods)>1:
        st.info("This file spans multiple months. Import one month at a time. Other months stay in the preview and require explicit exclusion.")
        target=st.selectbox("File month to analyse",periods,index=periods.index(period) if period in periods else 0,format_func=label)
    else:
        target=periods[0]
    if target!=period:
        detected=(f"{len(data):,} "+("event" if len(data)==1 else "events")+f" from {label(target)}" if len(periods)==1 and len(dates)==data.event_date.nunique() else label(target))
        st.warning(f"Your file includes {detected}. You have selected {label(period)}. "
                   "Switch the analysis month to review these events. File dates stay unchanged.")
        st.button("Switch to "+label(target),on_click=switch_period,args=(target,))
        return False
    return True


def preview(data,valid,issues,dup,period,upload):
    rejected=len(data)-len(valid)
    checked=issues.loc[issues.Action.eq("Review"),"Row"].nunique()
    ui.title("Validation preview",f"{upload.name} · {len(data):,} "+("row" if len(data)==1 else "rows")+" · Review before confirming.")
    ui.badges([(f"Uploaded {len(data):,}",ui.WHITE),(f"Accepted {len(valid):,}",ui.GREEN if len(valid) else ui.WHITE),
               (f"Rejected {rejected:,}",ui.CORAL if rejected else ui.WHITE),
               (f"Duplicate rows {dup:,}",ui.ORANGE if dup else ui.WHITE),
               (f"Review {checked:,}",ui.ORANGE if checked else ui.WHITE)])
    selected=show_dates(data,period)
    view=data.copy()
    view.insert(0,"Row",range(2,len(view)+2))
    flags=issues.groupby("Row").Action.first()
    view.insert(1,"Check",view.Row.map(flags).fillna("Accepted"))
    if not period and len(valid):
        view.insert(2,"Mapped status",view.Row.map(valid.set_index("row").status).fillna("—"))
    ui.table(view,hide_index=True,width="stretch",height=min(460,40+35*len(view)))
    if period and selected is not False:
        outside=issues.Reason.str.contains("Outside selected month",regex=False).sum()
        if outside:
            st.warning(f"{outside:,} of {len(data):,} rows fall outside {date(*period,1):%B %Y}. "
                       "Choose the matching month and year above or use a schedule for the selected month.")
    with st.expander("Field completeness"):
        st.dataframe(data.ne("").mean().mul(100).round(2).rename("Complete %"))
    if len(issues):
        st.dataframe(issues,hide_index=True,width="stretch")
        st.download_button("Download validation report",f.csv_bytes(issues),"validation.csv",on_click="ignore")
    if selected is False:
        return None
    if valid.empty:
        st.error("No rows passed validation. Correct the issues above before importing.")
        return None
    if rejected and not st.checkbox("I understand that rejected records will be excluded",
                                    key=f"ack_{upload.file_id}_{period}"):
        return None
    unit="event" if period else "attempt"
    amount=f"{len(valid):,} accepted {unit}"+("s" if len(valid)!=1 else "")
    st.caption(f"Confirm to replace the current schedule with {amount}." if period else
               f"Confirm to replace any prior history and analyse {amount}. Review flags stay included.")
    return valid,not rejected


def upload_key(label):
    version=S.get("schedule_picker",0) if label=="schedule" else 0
    return f"upload_{label}_{S.get('epoch',0)}_{version}"


def choose_file(label):
    # Streamlit 1.51 reads the HTTP buffer at server start, then reads the picker
    # limit when building the widget. Only lower that second value. Both pages
    # and every session use the same cap. read_file independently checks bytes.
    from streamlit import config
    limit = f.MAX_BYTES // 1024**2
    if config.get_option("server.maxUploadSize") > limit:
        config.set_option("server.maxUploadSize",limit)
    key=upload_key(label)
    return st.file_uploader("Choose "+label+" file",type=["csv","xlsx"],key=key,
                            on_change=reset_history if label=="history" else None)


def reset_history():
    if S.get(upload_key("history")) is None:
        S.pop("accepted",None)
    reset_planner()


def reset_planner():
    if S.get("business",{}).get("imported"):
        S.pop("business",None)
        S.pop("result",None)
        S.revision=S.get("revision",0)+1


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
    upload=S.get(upload_key("schedule"))
    if upload is None:
        return False
    selection=(upload.file_id,year,month,
               pd.util.hash_pandas_object(reviewed[0]).values.tobytes() if reviewed is not None else None)
    if reviewed is not None and st.button("Replace schedule with accepted rows",type="primary"):
        rows=[dict(Day=r.date.day,Name=r.event_name,Amount=r.paise/100,Type=r.event_type,Category="Other")
              for r in reviewed[0].itertuples()]
        update(rows)
        S.imported_month=(year,month)
        S.schedule_selection=selection
        S.schedule_label="Synthetic simulation" if upload.name.lower().startswith(("synthetic","household_autopay_schedule.","schedule_example.")) else "Uploaded schedule simulation"
        st.rerun()
    return S.get("schedule_selection")!=selection


def history(app):
    app.header("Payment History Analysis","Uploaded attempts and obligations · separate from bank benchmarks and planning assumptions.","For businesses")
    st.html('<div class="steps"><span>Upload</span><span>Review</span><span>Confirm</span><span>Analyse</span><span>Download</span></div>')
    st.caption("Use an anonymous reference per attempt. Omit names, contact details, account numbers and credentials.")
    results=st.container(key="history_results")
    with st.container(border=True):
        reviewed=review(app)
    upload=S.get(upload_key("history"))
    if reviewed is not None:
        data,all_rows=reviewed
        st.caption("Confirm completeness only when every payment includes its first attempt and every retry. Otherwise you can still analyse individual attempts.")
        complete=st.checkbox("I supplied the complete attempt history for each obligation",
                             key="complete_"+upload.file_id)
        if not all_rows:
            st.info("Rejected rows prevent confirmation of complete payment histories. Attempt analysis is still available.")
        example=upload.name.lower().startswith(("synthetic","gym_payment_history.","coaching_payment_history.","history_example."))
        synthetic=st.checkbox("Synthetic demonstration data",value=example,key="demo_"+upload.file_id)
        label="Synthetic demonstration" if synthetic else "User-provided payment history"
        signature=(upload.file_id,complete,synthetic,all_rows,pd.util.hash_pandas_object(data,index=True).values.tobytes())
        if st.button("Analyse accepted rows",type="primary"):
            S.accepted=(data,bool(complete and all_rows),label,signature)
            ui.reveal_results()
            reset_planner()
        elif S.get("accepted") and S.accepted[-1]!=signature:
            st.info("Preview changed. Confirm this selection to see its results.")
            return
    elif upload is not None:
        return
    if "accepted" not in S:
        return
    data,complete,label,_=S.accepted
    with results:
        show_history(app,data,complete,label)


def show_history(app,data,complete,label):
    from .reports import history_report
    totals,ledger=f.history_summary(data,complete)
    ui.section("Last confirmed history","Attempt outcomes")
    st.caption(f"{label} · {data.date.min():%d %b %Y} – {data.date.max():%d %b %Y} · Review or replace the upload below.")
    done=totals["Completed"]
    approval=totals["Approval rate"]
    ui.cards([("Attempts",f"{len(data):,}","Accepted records","Each retry counts as another attempt."),
              ("Completed",f"{done:,}","Success + failed","Pending and unknown are excluded."),
              ("Approval",ui.fmt(approval),"Completed only","Successful divided by completed."),
              ("Failed attempts",f'{totals["Failed"]:,}',ui.fmt(totals["Failure rate"])+" failure rate" if done else "Rate unavailable","Failed divided by completed.")])
    ui.badges([(f"{k} {totals[k]:,}",color) for k,color in zip(["Successful","Failed","Pending","Unknown"],
                                                               [ui.GREEN,ui.CORAL,ui.ORANGE,"#A0A0A3"])])
    if not done:
        st.info("No completed attempts. Approval and failure rates are unavailable.")
    if totals["Unique obligations"] is not None:
        ui.title("Payment obligations","Each payment ID counts once, including its retries.")
        ui.cards([(key,money(totals[key]) if key=="Recovered value" else f"{totals[key]:,}",caption,helptext)
                  for key,caption,helptext in [
            ("Unique obligations","Distinct payments","One per payment ID."),
            ("Confirmed recoveries","After failure","A successful retry after one or more failures."),
            ("Recovered value","Successful retries","Each recovered payment amount counted once."),
            ("Unresolved obligations","No final success","Includes failed, pending and unknown final outcomes.")]])
        st.caption(f'Successful obligations · {money(totals["Successful obligations"])}  |  Final failures · {totals["Last outcome failed"]:,} ({money(totals["Outstanding after failure"])})  |  Pending or uncertain · {totals["Pending / uncertain obligations"]:,}')
    else:
        st.info("Obligation totals withheld. Supply payment IDs, complete and consistent histories and confirm completeness above.")
    tabs=st.tabs(["Declines","Banks","Reporting periods","Obligations"])
    banks=f.breakdown(data.assign(bank=data.bank_name.replace("","Unspecified")),"bank")
    monthly=f.breakdown(data.assign(period=data.date.dt.strftime("%Y-%m")),"period")
    with tabs[0]:
        if totals["Failed"]:
            counts=pd.Series({k:totals[k] for k in ["Business declines","Technical declines","Other / unknown failures"]})
            st.dataframe(pd.DataFrame({"Failures":counts,"Share %":counts*100/totals["Failed"]}))
        else:
            st.caption("No failed attempts in this selection.")
        for key in ["Attempted value","Successful attempt value","Failed attempt value"]:
            st.text(key+" · "+(money(totals[key]) if totals[key] is not None else "Unavailable · missing amounts"))
        st.caption("Failed value can include retries. Success describes the reported attempt. Settlement and revenue require separate evidence.")
    with tabs[1]:
        st.dataframe(banks)
    with tabs[2]:
        freq=st.radio("Group dates",["Daily","Weekly","Monthly"],index=2,horizontal=True)
        groups=data.date.dt.to_period({"Daily":"D","Weekly":"W","Monthly":"M"}[freq]).astype(str)
        st.dataframe(monthly if freq=="Monthly" else f.breakdown(data.assign(period=groups),"period"))
    with tabs[3]:
        st.caption("Number attempts consecutively from 1. Dates may repeat but cannot run backwards. A confirmed recovery requires earlier failures, one final success and the same amount throughout.")
        if totals["Unique obligations"] is not None:
            st.text(" · ".join(f"{k} {totals[k]:,}" for k in ["First-attempt successes","Repeat attempts","Successful retries"]))
        if len(ledger):
            view=ledger.drop(columns="Value")
            if not complete:
                view=view.drop(columns="Recovered")
            ui.table(view,hide_index=True,width="stretch")
    ui.title("Download analysis","Approval is a reported outcome. Settlement needs separate confirmation.")
    history_report(totals,ledger,banks,monthly,label,complete)
    if done and st.button("Transfer approval to planner"):
        S.business=dict(a=float(approval),imported=label,method="Quick calculator",n=int(done))
        S.revision=S.get("revision",0)+1
        S.pop("result",None)
        app.go("planner")
