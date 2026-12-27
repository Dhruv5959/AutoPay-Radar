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


def review(period=None):
    label="schedule" if period else "history"
    example=sample(period)
    ui.title("Import Personal Payment Schedule" if period else "Import Business Payment History",
             "Anonymous labels only · UTF-8 CSV or XLSX · One sheet · YYYY-MM-DD or DD/MM/YYYY",surface=True)
    required = f.EVENTS if period else ["attempt_id","attempt_date","status"]
    ui.note("Required columns · "+", ".join(required),
            "Validation limit · 2 MiB, 5,000 rows, 20 columns. The uploader allows 3 MB before validation.")
    with st.expander("Blank and synthetic example templates"):
        for name,df in [("Blank",example.iloc[:0]),("Example",example)]:
            with st.container(horizontal=True):
                for ext,content in [("csv",f.csv_bytes(df)),("xlsx",f.workbook({"Template":df}))]:
                    st.download_button(name+" "+ext.upper(),content,f"{label}_{name}.{ext}",on_click="ignore")
        ui.table(example,hide_index=True)
    upload=st.file_uploader("Choose "+label+" file",type=["csv","xlsx"],key=f"upload_{label}_{S.get('epoch',0)}")
    if upload is None:
        return None
    try:
        source=f.read_file(upload.name,upload.getvalue())
        fields=f.EVENTS if period else f.ATTEMPTS
        selected={}
        with st.expander("Review column mapping"):
            options=["Skip",*source.columns]
            for k in fields:
                chosen=next((a for a in [k,*ALIASES[k]] if a in source),"Skip")
                actual=st.selectbox(k,options,index=options.index(chosen),key=f"map_{label}_{k}")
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
                        mapping[status]=st.selectbox(f"Status mapping {i+1}",f.STATUSES,index=3)
                    if len(unknown)>20:
                        st.caption("Additional labels stay unknown. Standardise them in the template to map them.")
        valid,issues,dup=f.validate(data,period,mapping)
    except ValueError as exc:
        st.error("**Check the "+label+" file**  \n"+str(exc),icon=":material/error_outline:")
        return None
    ui.title("Validation preview","First 20 rows · Check mapping before accepting")
    ui.table(data.head(20),hide_index=True,width="stretch")
    checked=issues.loc[issues.Action.eq("Review"),"Row"].nunique()
    st.write(f"Uploaded {len(data)} · Accepted {len(valid)} · Rejected {len(data)-len(valid)} · Duplicate rows {dup} · Review {checked}")
    with st.expander("Field completeness"):
        st.dataframe(data.ne("").mean().mul(100).round(2).rename("Complete %"))
    if len(issues):
        st.dataframe(issues,hide_index=True)
        st.download_button("Download validation report",f.csv_bytes(issues),"validation.csv",on_click="ignore")
    if valid.empty:
        return None
    if len(valid)<len(data) and not st.checkbox("I understand that rejected records will be excluded"):
        return None
    return valid,len(valid)==len(data)


def schedule_import(year,month,update):
    reviewed=review((year,month))
    if reviewed is not None and st.button("Replace schedule with accepted rows"):
        rows=[dict(Day=r.date.day,Name=r.event_name,Amount=r.paise/100,Type=r.event_type,Category="Other")
              for r in reviewed[0].itertuples()]
        update(rows)
        st.rerun()


def history(app):
    app.header("Payment History Analysis","Review attempts, completed outcomes and repeated payment obligations.","For businesses")
    st.caption("Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials.")
    with st.container(border=True):
        reviewed=review()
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
