"""Review and explicitly accept template rows before calculating."""
from datetime import date
from pathlib import Path
import plotly.graph_objects as go
from . import charts
import pandas as pd
import streamlit as st
from . import files as f, ui
from .consumer import money
S=st.session_state
FIELDS = dict(zip(f.ATTEMPTS, ["Transaction reference", "Bill reference", "Payment attempt date",
              "Bank name", "Payment amount", "Payment status", "Failure category", "Attempt number"]))
FIELDS.update(event_date="Event date", event_name="Event name", event_type="Event type")
SAMPLES = Path(__file__).resolve().parents[2] / "01_Data" / "02_Synthetic_Data"
EXAMPLES = {"Coaching": "Small business · Coaching", "Gym": "Larger business · Gym",
            "Household": "Household AutoPay"}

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
            "".join(f"<span>{FIELDS[key]}</span>" for key in required)+'</div></div>')
    st.caption(f"UTF-8 CSV or one plain XLSX sheet · {f.MAX_BYTES//1024**2} MiB ({f.MAX_BYTES:,} bytes) · "
               f"{f.MAX_ROWS:,} data rows · {f.MAX_COLS} columns · YYYY-MM-DD or DD/MM/YYYY")
    def downloads(name,df):
        with st.container(horizontal=True):
            for ext,content in [("csv",f.csv_bytes(df)),("xlsx",f.workbook({"Template":df}))]:
                st.download_button(name+" "+ext.upper(),content,f"{label}_{name}.{ext}",
                                   icon=":material/download:",on_click="ignore")
    if not period:
        st.write("Download a blank file, keep its headers and enter one anonymous row per attempt. Save it, choose Upload my data, review flagged rows and confirm whether every retry is included.")
        st.caption("Failure categories · BUSINESS, TECHNICAL, OTHER or UNKNOWN")
    with st.expander("Column names and file requirements"):
        st.caption(detail)
        for key in example.columns:
            st.write(f"{FIELDS[key]} · `{key}`")
        if not period:
            st.write("Use SUCCESS, FAILED, PENDING or UNKNOWN. Include bill reference, amount and consecutive attempt numbers from 1 for recovery analysis. Keep all retries for a bill together.")
    downloads("Blank",example.iloc[:0])
    if not period:
        st.caption("For practice, upload the fictional coaching or gym payment history from the synthetic package. Use either format once.")
    with st.expander("Blank and synthetic example templates"):
        st.caption("Use a blank template above for your data or download a filled example below.")
        downloads("Example",example)
        ui.table(example,hide_index=True,width="stretch")


def switch_period(target):
    version = S.get("event_version",0)
    if S.get("schedule_mode") == "upload":
        version = f"upload_{version}"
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
        target=st.selectbox("File month to analyse",periods,filter_mode=None,index=periods.index(period) if period in periods else 0,format_func=label)
    else:
        target=periods[0]
    if target!=period:
        detected=(f"{len(data):,} "+("event" if len(data)==1 else "events")+f" from {label(target)}" if len(periods)==1 and len(dates)==data.event_date.nunique() else label(target))
        st.warning(f"Your file includes {detected}. You have selected {label(period)}. "
                   "Switch the analysis month to review these events. File dates stay unchanged.")
        st.button("Switch to "+label(target),on_click=switch_period,args=(target,))
        return False
    return True


def quality_summary(counts, duplicates):
    ui.badges([(f"Uploaded {counts['uploaded']:,}",ui.WHITE),
               (f"Accepted without flags {counts['clean']:,}",ui.GREEN),
               (f"Accepted with flags {counts['flagged']:,}",ui.ORANGE),
               (f"Rejected {counts['rejected']:,}",ui.CORAL),
               (f"Total accepted {counts['accepted']:,}",ui.GREEN)])
    st.caption(f"{counts['warnings']:,} review warnings across {counts['flagged']:,} accepted rows. "
               f"{duplicates:,} duplicate rows are included in rejections. Each row counts once.")


def coverage(data):
    metrics = f.failure_quality(data)
    failed = int(data.status.eq("FAILED").sum())
    if not failed:
        st.caption("Not applicable — no failed attempts")
        return
    st.write(f"Known failure classification coverage · {metrics['Known failure reasons']:,} of "
             f"{failed:,} failed attempts ({ui.fmt(metrics['Known failure coverage %'])})")
    st.caption(f"Accepted attempts · Raw field populated on {ui.fmt(metrics['Failure field population %'])} of all rows "
               f"and {ui.fmt(metrics['Failed rows populated %'])} of failures. Only business, technical and other "
               "are known. Blank, UNKNOWN and unsupported reasons need checking.")


def validation_report(view, issues):
    # One row per original record, even when it has several warnings.
    grouped = issues.groupby("Row").agg(Action=("Action","first"), Reason=("Reason"," | ".join))
    return view.join(grouped,on="Row").fillna({"Action":"Accepted","Reason":""})


def preview(data,valid,issues,dup,period,upload):
    rejected=len(data)-len(valid)
    counts=f.validation_counts(len(data),valid,issues)
    ui.title("Check your schedule" if period else "Step 2 of 5 · Check your information", upload.name)
    selected = show_dates(data, period)
    view = data.copy()
    view.insert(0, "Row", range(2, len(view)+2))
    view.insert(1, "Check", view.Row.map(issues.groupby("Row").Action.first()).fillna("Accepted"))
    if not period and len(valid):
        view.insert(2, "Mapped status", view.Row.map(valid.set_index("row").status).fillna("—"))
        view.insert(3, "Failure reason", view.Row.map(f.failure_labels(valid).set_axis(valid.row)).fillna("Unavailable"))
    view = view.rename(columns=FIELDS).rename(columns={"Failure category":"Source category"})
    report = validation_report(view.drop(columns="Check"),issues)
    if issues.empty:
        unit = "events" if period else "attempts"
        st.success(f"{len(valid):,} {unit} accepted · No validation errors · Ready to analyse")
    else:
        quality_summary(counts,dup)
        with st.expander("Review affected records", expanded=bool(rejected)):
            st.dataframe(issues, hide_index=True)
            st.dataframe(view[view.Row.isin(issues.Row)], hide_index=True)
    if not period and len(valid):
        coverage(valid)
    if not period and rejected:
        excluded = report.loc[report.Action.eq("Rejected")]
        supplied = excluded.get("Payment amount",pd.Series("",index=excluded.index))
        amounts = []
        for raw in supplied:
            try:
                amount = f.paise(raw)
                if amount:
                    amounts.append(amount)
            except ValueError:
                pass
        st.caption(f"Excluded rows · {money(sum(amounts))} across {len(amounts):,} positive amounts, "
                   f"{int(supplied.eq('').sum()):,} missing and {len(supplied)-len(amounts)-int(supplied.eq('').sum()):,} invalid. "
                   "Duplicate rows may repeat a value. Excluded from attempt totals.")
    with st.expander("All uploaded rows and validation report"):
        st.dataframe(view, placeholder="—", hide_index=True)
        if data.eq("").any().any():
            st.caption("Raw population across all uploaded rows. Optional fields can be blank.")
            st.dataframe(data.rename(columns=FIELDS).ne("").mean().mul(100).round(2).rename("Populated %"))
        st.download_button("Download validation report",f.csv_bytes(report),"validation.csv",on_click="ignore")
    if period and selected is not False:
        outside=issues.Reason.str.contains("Outside selected month",regex=False).sum()
        if outside:
            st.warning(f"{outside:,} of {len(data):,} rows fall outside {date(*period,1):%B %Y}. "
                       "Choose the matching month and year above or use a schedule for the selected month.")

    if selected is False:
        return None
    if valid.empty:
        st.error("No rows passed validation. Correct the issues above before importing.")
        return None
    if rejected and not st.checkbox("I understand that rejected records will be excluded",
                                    key=f"ack_{upload.file_id}_{period}"):
        return None
    return valid,not rejected,report


def upload_key(label):
    version=S.get("schedule_picker",0) if label=="schedule" else S.get("history_picker",0)
    return f"upload_{label}_{S.get('epoch',0)}_{version}"


def choose_file(label):
    # Cap each picker without changing shared server settings for other sessions.
    limit = f.MAX_BYTES // 1024**2
    key=upload_key(label)
    draft = "pending_" + label
    if draft in S:
        st.caption("File awaiting confirmation")
        st.text(S[draft].name)
        if st.button("Replace file", key="replace_" + label):
            ui.confirm_replace("Discard this file and its validation preview?", discard_upload, label)
        return S[draft]
    upload = st.file_uploader("Choose "+label+" file", type=["csv","xlsx"], key=key, max_upload_size=limit)
    if upload is not None:
        S[draft] = upload
        st.rerun()
    return None


def discard_upload(label):
    S.pop("pending_" + label, None)
    S[label + "_picker"] = S.get(label + "_picker", 0) + 1


def reset_planner():
    if S.get("previous_plan",{}).get("imported"):
        S.pop("previous_plan",None)
    if S.get("business",{}).get("imported"):
        S.pop("business",None)
        S.pop("result",None)
        S.revision=S.get("revision",0)+1


def review(app,period=None):
    label="schedule" if period else "history"
    if period:
        with st.expander("Download blank schedule template"):
            templates(period)
    st.caption("The server processes files for this session. Use anonymous test data and omit personal banking details. Clear My Data resets this session.")
    st.caption(f"UTF-8 CSV or a single plain Excel sheet · {f.MAX_BYTES//1024**2} MiB · {f.MAX_ROWS:,} rows · {f.MAX_COLS} columns · YYYY-MM-DD or DD/MM/YYYY")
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
                actual=st.selectbox(FIELDS[k],options,index=options.index(defaults[k]),key=f"map_{label}_{k}_{upload.file_id}")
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
                        mapping[status]=st.selectbox(f"Status mapping {i+1}",f.STATUSES,filter_mode=None,index=3,key=f"status_{upload.file_id}_{i}")
                    if len(unknown)>20:
                        st.caption("Additional labels stay unknown. Standardise them in the template to map them.")
        required = f.EVENTS if period else f.REQUIRED_ATTEMPTS
        missing = [FIELDS[k] for k in required if k not in data]
        if missing:
            st.warning("Map these columns above or use the template · " + ", ".join(missing))
            return None
        valid,issues,dup=f.validate(data,period,mapping)
    except ValueError as exc:
        st.error(f"**Check the {label} file · {len(source):,} rows**  \n{exc}",icon=":material/error_outline:")
        st.caption("Review column mapping above or use the blank template for this page.")
        return None
    return preview(data,valid,issues,dup,period,upload)


def bundled_upload(upload, pattern):
    """A filename alone cannot establish whether a user supplied synthetic data."""
    return any(path.read_bytes() == upload.getvalue() for path in SAMPLES.glob(pattern))


def schedule_import(app, year, month):
    from .safety import set_schedule, has_schedule

    reviewed = review(app, (year, month))
    if reviewed is None:
        return
    if st.button("Confirm schedule", type="primary"):
        upload = S.pending_schedule
        label = ("Synthetic household upload" if bundled_upload(upload, "Household_AutoPay_Schedule.*")
                 else "Uploaded household schedule")
        rows = [dict(Day=r.date.day, Name=r.event_name, Amount=r.paise/100,
                     Type=r.event_type, Category="Other") for r in reviewed[0].itertuples()]
        if has_schedule():
            ui.confirm_replace("Replace the active events with this schedule? The opening balance is kept.",
                               set_schedule, rows, S.upload_settings, label)
        else:
            set_schedule(rows, S.upload_settings, label)
            st.rerun()


def replace_history():
    S.pop("accepted", None)
    S.pop("history_answer", None)
    S.pop("review_answer", None)
    discard_upload("history")
    reset_planner()


def load_sample(app, name):
    from .safety import set_schedule

    household = name == "Household"
    path = SAMPLES / (name + ("_AutoPay_Schedule.csv" if household else "_Payment_History.csv"))
    try:
        raw = f.read_file(path.name, path.read_bytes())
        period = (2026, 11) if household else None
        rows, issues, _ = f.validate(raw, period)
        if len(rows) != len(raw):
            raise ValueError
        if household:
            events = [dict(Day=r.date.day, Name=r.event_name, Amount=r.paise/100,
                           Type=r.event_type, Category="Other") for r in rows.itertuples()]
            set_schedule(events, (*period, 10000., False), "Synthetic household example")
            S.destination = "safety"
            st.rerun()
        if f.history_summary(rows, True)[0]["Unique obligations"] is None:
            raise ValueError
        replace_history()
        report = validation_report(rows[["row","raw_status","raw_category"]].rename(
            columns={"row":"Row","raw_status":"Payment status","raw_category":"Source category"})
            .assign(**{"Failure reason":f.failure_labels(rows)}), issues)
        S.accepted = (rows, True, "Synthetic sample · " + name, report)
        S.show_samples = False
        S.destination = "history"
        st.rerun()
    except (ValueError, OSError, KeyError):
        st.error("This example could not be validated. Restore the bundled CSV or upload a report.")


def sample_buttons(app):
    st.caption("Fictional examples for any recurring business. Coaching is small. Gym includes more retries and outcomes.")
    with st.container(horizontal=True):
        for name in ("Coaching", "Gym"):
            if st.button(EXAMPLES[name], key="sample_" + name, icon=":material/play_arrow:"):
                if "accepted" in S or "pending_history" in S:
                    ui.confirm_replace("Replace your current payment history with a fictional example?",
                                       load_sample, app, name)
                else:
                    load_sample(app, name)


ANSWERS = ["Yes, all attempts are included.", "No, some attempts are missing.", "I'm not sure."]


def confirmation(key, previous=2):
    with st.expander("What does complete payment history mean?"):
        st.write("Include every attempt for each bill, even failures before a successful retry.")
        st.table(pd.DataFrame([["MILK001",1,"₹1,800","Failed"],["MILK001",2,"₹1,800","Success"],
                               ["MILK002",1,"₹2,100","Success"]],columns=["Bill ID","Attempt","Amount","Status"]),
                 hide_index=True)
        st.write("Three attempts cover two bills. Both succeeded. MILK001 recovered ₹1,800. "
                 "Leaving out its first failure hides that recovery.")
    st.caption("Choose Yes only if you can verify the full history. You can revisit this decision.")
    return st.radio("Does your file include every payment attempt, including retries, for each bill?",
                    ANSWERS, index=previous, key=key)


def compatible_files():
    with st.expander("Which file should I upload?"):
        st.write("**Compatible** · Payment gateway exports, UPI AutoPay execution reports and recurring "
                 "collection reports work when they list each attempt with a unique reference, date and outcome.")
        st.write("**Partial** · A successful-credit-only bank statement cannot establish failures, retries "
                 "or overall approval. Obtain the provider's attempt export.")
        st.write("**Insufficient alone** · Monthly customer, daily delivery, cash collection and invoice "
                 "registers record dues or receipts. Match them to individual transaction outcomes first.")
        st.caption("Example · Anonymous bill MILK001, two attempts. Keep one amount per bill.")
        st.code("attempt_id,payment_id,attempt_date,amount,status,decline_category,attempt_number\n"
                "T1,MILK001,2026-05-01,1800,FAILED,TECHNICAL,1\nT2,MILK001,2026-05-02,1800,SUCCESS,,2",
                language=None)


def history(app):
    app.header("Payment History Analysis", "Find bills that need attention and see which retries succeeded.")
    if "accepted" in S:
        if S.get("review_answer"):
            data, _, label, report = S.accepted
            st.caption(f"{label} · {len(data):,} validated attempts retained")
            answer = confirmation("revisit", ANSWERS.index(S.history_answer))
            if st.button("Update analysis", type="primary"):
                S.history_answer = answer
                S.accepted = (data, answer == ANSWERS[0] and not report.Action.eq("Rejected").any(), label, report)
                S.review_answer = False
                st.rerun()
            if st.button("Cancel review"):
                S.review_answer = False
                st.rerun()
            return
        show_history(app, *S.accepted)
        return
    method = st.radio("How would you like to start?", ["Upload my data", "Download blank template", "Try sample data"],
                      horizontal=True, key="history_method")
    if "pending_history" in S and method != "Upload my data":
        st.caption("A file is waiting for review. Return to Upload my data to continue.")
    if method == "Download blank template":
        templates(None)
        return
    if method == "Try sample data":
        sample_buttons(app)
        return
    ui.title("Step 1 of 5 · Upload my data", "Use a collection report with one row per attempt. A bank statement may omit retries.")
    st.write("Include a transaction reference, date and status (SUCCESS, FAILED, PENDING or UNKNOWN). Add bill reference, amount and attempt number from 1 for recovery analysis.")
    compatible_files()
    reviewed = review(app)
    if reviewed is None:
        return
    data, all_rows, report = reviewed
    ui.title("Step 3 of 5 · Confirm payment history")
    answer = confirmation("complete_" + S.pending_history.file_id)
    if not all_rows:
        st.warning("Rejected rows limit this analysis to accepted attempts. Correct the file to see bill results.")
    upload = S.pending_history
    synthetic = bundled_upload(upload, "*_Payment_History.*")
    if synthetic:
        st.caption("This file matches a bundled synthetic example.")
    else:
        synthetic = st.checkbox("This file contains synthetic examples", key="synthetic_" + upload.file_id)
    if st.button("Continue analysis", type="primary"):
        label = "Synthetic upload" if synthetic else "Your uploaded payment history"
        if synthetic:
            for path in SAMPLES.glob("*_Payment_History.*"):
                if path.read_bytes() == upload.getvalue():
                    label += " · " + path.name.split("_")[0]
                    break
        S.history_answer = answer
        S.accepted = (data, all_rows and answer.startswith("Yes"), label, report)
        discard_upload("history")
        reset_planner()
        st.rerun()


def transfer(app, data, label):
    completed = data.status.isin(["SUCCESS", "FAILED"]).sum()
    successful = data.status.eq("SUCCESS").sum()
    if not completed:
        st.info("A planner rate requires at least one completed attempt.")
        return
    rate = 100 * int(successful) / int(completed)
    source = f"{label} · {successful:,} successes / {completed:,} completed attempts"
    st.caption(f"{source} · {ui.fmt(rate)}")
    if st.button("Use attempt approval in Payment Planner"):
        from .planner import request_plan
        current = S.get("business", {})
        request_plan(dict(a=rate, imported=source, method="Quick calculator",
                          category=current.get("category","Other"), period=current.get("period","Next month"),
                          n=current.get("n",int(completed))))


def failure_chart(totals):
    ui.title("Why did payment attempts fail?")
    failed = totals["Failed"]
    if not failed:
        st.write("No failed attempts were reported. A failure breakdown is unavailable.")
        return
    keys = ["Business declines", "Technical declines", "Other failures", "Unknown reasons"]
    counts = pd.Series({key: totals[key] for key in keys})
    shares = counts * 100 / failed
    labels = [f"{n:,} · {share:.2f}%" for n, share in zip(counts, shares)]
    fig = go.Figure(go.Bar(x=counts, y=["Business", "Technical", "Other", "Unknown reason"], orientation="h",
                           marker_color=[ui.BLUE, ui.WHITE, ui.AMBER, "#949498"], text=labels,
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y} · %{text}<extra></extra>"))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(range=[0, counts.max()*2.15], visible=False)
    charts.draw(fig, 215)
    st.caption(" · ".join(f"{key} {value}" for key, value in zip(keys, labels)))
    top = counts[counts.eq(counts.max())]
    st.write(f"{' and '.join(top.index)} {'each ' if len(top)>1 else ''}accounted for "
             f"{shares.max():.2f}% of {failed:,} failures. Check provider response codes before assigning a cause.")


def show_history(app, data, complete, label, report):
    from .reports import history_report
    totals, ledger = f.history_summary(data, complete)
    bills = totals["Unique obligations"]
    done = totals["Completed"]
    st.caption(f"Step 4 of 5 · Results · {label} · {data.date.min():%d %b %Y} – {data.date.max():%d %b %Y}")
    if label.startswith("Synthetic"):
        st.info("You are viewing fictional sample data.")
    if label.startswith("Synthetic sample"):
        st.caption("The bundled example includes every retry. Bill histories passed validation. All outcomes are fictional, including those beside familiar bank names.")
    if bills:
        resolved = totals["Resolved bills"]
        recovered = totals["Confirmed recoveries"]
        attention = f.attention(data, ledger)
        ui.cards([("Total bills analysed", f"{bills:,}", "Each bill counted once", "All unique bill references, including pending and unknown."),
                  ("Successfully resolved bills", f"{resolved:,}", ui.fmt(totals["Bill success rate"])+" of all bills", "Final reported successes, including recovered bills."),
                  ("Bills requiring attention", f"{len(attention):,}", "Verify with your provider", "Final failures, pending and unknown outcomes."),
                  ("Value recovered after retries", money(totals["Recovered value"]), f"{recovered:,} recovered bills", "One amount per bill that succeeded after failures.")])
        st.write(f'{resolved:,} of {bills:,} bills were resolved. {len(attention):,} need attention. '
                 f'{recovered:,} worth {money(totals["Recovered value"])} succeeded after earlier failures.')
        st.write(f'{totals["First-attempt successes"]:,} succeeded first time. Among open bills, {totals["Last outcome failed"]:,} last failed, {totals["Pending bills"]:,} are pending and {totals["Unknown bills"]:,} have unknown outcomes.')
        if len(attention):
            st.download_button("Download payments requiring attention", f.csv_bytes(attention),
                               "attention.csv", mime="text/csv", on_click="ignore", type="primary")
        st.caption("Recovered bills succeeded after earlier failures. They count once in resolved bills. Their value is already included and does not represent additional revenue.")
        st.caption("Verify outcomes with your payment provider before contacting customers. Pending means awaiting a result. Unknown means the outcome is unclear.")
    else:
        st.info("Bill results and recovery amounts are unavailable. You can still inspect accepted attempts and their outcomes.")
        if report.Action.eq("Rejected").any():
            st.warning("Some records were rejected. Correct the flagged rows and upload the full file.")
        if data.payment_id.eq("").any():
            st.warning("Missing bill references. Include a payment ID for every attempt.")
        for issue in ledger.loc[ledger.Review.ne(""),"Review"].unique():
            st.warning(issue)
        if ledger.Review.ne("").any():
            st.caption("See Data quality for bill references. Correct the source and upload it again.")
        if S.get("history_answer") != ANSWERS[0]:
            st.caption("Complete history is unconfirmed. Check your provider export before changing your answer.")
    st.caption("Each retry is an attempt. Each distinct bill counts once. Attempted value can repeat a bill. "
               "Failed value does not measure lost revenue. Verify settlement separately.")
    if "history_answer" in S:
        st.caption("History confirmation · " + S.history_answer)
        if st.button("Review my confirmation"):
            S.review_answer = True
            st.rerun()
    with st.container(horizontal=True):
        if st.button("Start with my own data" if label.startswith("Synthetic") else "Replace file"):
            ui.confirm_replace("Discard these results and open a blank payment upload?", replace_history)
        app.link("planner", "Payment Planner", "history_plan", "secondary")
    ui.title("Payment attempts", "Every retry counts separately.")
    ui.cards([("Total attempts",f"{len(data):,}",f"{done:,} completed","Success and failure are completed."),
              ("Successful attempts",f'{totals["Successful"]:,}',ui.fmt(totals["Approval rate"])+" approval","Successes divided by completed attempts."),
              ("Failed attempts",f'{totals["Failed"]:,}',ui.fmt(totals["Failure rate"])+" failure rate","Failures divided by completed attempts."),
              ("Awaiting verification",f'{len(data)-done:,}',f'{totals["Pending"]:,} pending · {totals["Unknown"]:,} unknown',"Excluded from attempt rates.")])
    if not done:
        st.info("No completed attempts. Both attempt rates are unavailable.")
    def amount(key):
        return money(totals[key]) if totals[key] is not None else "Unavailable"
    ui.title("Attempt values", "Accepted rows only · retries included")
    ui.cards([(name, amount(key), caption, hint) for name,key,caption,hint in [
        ("Attempted", "Attempted value", "All outcomes", "Every accepted attempt, including retries."),
        ("Successful", "Successful attempt value", "Verify settlement", "Approved attempts only."),
        ("Failed", "Failed attempt value", "Retries may follow", "Failed attempts, including repeated failures."),
        ("Awaiting verification", "Awaiting verification value", "Pending and unknown", "Excluded from completed attempts.")]])
    st.write(f"Pending · {amount('Pending attempt value')}  ·  Unknown · {amount('Unknown attempt value')}")
    if totals["Missing amounts"]:
        st.warning(f"{totals['Missing amounts']:,} accepted attempts lack amounts. Affected totals and the reconciliation are unavailable.")
    elif totals["Unexplained difference"]:
        st.warning("Unexplained difference · " + amount("Unexplained difference"))
    else:
        st.caption("Successful, failed, pending and unknown values add up to the attempted amount.")
    if bills:
        st.caption(f"Distinct bill value · {amount('Unique bill value')} including open bills. "
                   f"Last outcome failed · {amount('Outstanding after failure')}. Check open outcomes separately.")
    failure_chart(totals)
    coverage(data)
    transfer(app, data, label)
    banks = f.breakdown(data.assign(bank=data.bank_name.replace("", "Unspecified")), "bank")
    periods = {}
    for name, freq in [("Daily","D"), ("Weekly","W"), ("Monthly","M")]:
        groups = data.date.dt.to_period(freq).astype(str)
        periods[name] = f.breakdown(data.assign(period=groups), "period")
    with st.expander("Detailed payment analysis and retry history"):
        view = data[f.ATTEMPTS].rename(columns=FIELDS)
        view["Failure category"] = f.failure_labels(data)
        view["Source category"] = data.raw_category
        view["Source status"] = data.raw_status
        view["Payment amount"] = data.paise.map(lambda x: money(x) if pd.notna(x) else "Unavailable")
        view["Payment attempt date"] = data.date.dt.strftime("%d %b %Y")
        st.dataframe(view.map(f.safe), hide_index=True, column_config={
            "Bill reference": st.column_config.TextColumn(width=145, pinned=True),
            "Payment attempt date": st.column_config.TextColumn("Attempt date", width=150),
            "Bank name": st.column_config.TextColumn(width=200)})
        if bills:
            st.dataframe(ledger.drop(columns=["Value","Review"]),hide_index=True,placeholder="—")
    with st.expander("Bank performance"):
        st.caption("Check completed counts before comparing banks. One different outcome moves the rate by the amount shown. Small samples can swing sharply.")
        bank_view = banks.copy()
        bank_view.insert(2,"One outcome (pp)",100 / banks.Completed.where(banks.Completed.gt(0)))
        display_breakdown(bank_view)
    with st.expander("Performance over time"):
        freq = st.radio("Group dates", list(periods), index=2, horizontal=True)
        period_trend(periods[freq], freq)
        display_breakdown(periods[freq].rename(index=lambda p: period_label(pd.Period(p,freq={"Daily":"D","Weekly":"W","Monthly":"M"}[freq]))))
    with st.expander("Calculation definitions"):
        st.write("Attempt approval and failure rates divide successes and failures by completed attempts.")
        if bills:
            st.write("Bill success divides distinct final successes by all valid bills, including pending and unknown. A recovered bill succeeded after one or more failures. Its amount counts once.")
        st.write("Any missing bill ID, unconfirmed completeness, rejection, inconsistent amount, numbering gap, backwards date or earlier non-failure blocks bill totals for this file.")
    with st.expander("Data quality"):
        if not bills and not ledger.empty:
            problems = ledger[ledger.Review.ne("")]
            if len(problems):
                st.write(f"{len(problems):,} inconsistent bill histories. Check these references before relying on bill outcomes.")
                st.dataframe(problems[["Payment", "Attempts", "Review"]], hide_index=True)
        st.write(f"{len(data):,} accepted attempts · {report.loc[report.Action.eq('Review'),'Row'].nunique():,} accepted rows for review.")
        if report.Action.ne("Accepted").any():
            st.dataframe(report[report.Action.ne("Accepted")], placeholder="—", hide_index=True)
        st.download_button("Download validation report", f.csv_bytes(report), "validation.csv", on_click="ignore")
    ui.title("Step 5 of 5 · Download report")
    extra = {k: periods[k].reset_index() for k in ("Daily","Weekly")}
    extra["Validation"] = report
    attempts = data[["row", *f.ATTEMPTS]].rename(columns=FIELDS)
    attempts["Failure category"] = f.failure_labels(data)
    attempts["Source category"] = data.raw_category
    attempts["Source status"] = data.raw_status
    attempts["Payment amount"] = pd.to_numeric(data.paise)/100
    extra["Attempts"] = attempts
    if bills:
        extra["Attention"] = attention
    history_report(totals, ledger, banks, periods["Monthly"], label, complete, extra)


def display_breakdown(frame):
    view = frame.rename(columns={key:key.title() for key in f.STATUSES})
    view.index.name = view.index.name.title()
    columns = {k:st.column_config.NumberColumn(format="%.2f") for k in view if "%" in k or "pp" in k}
    index_width = 220 if view.index.name == "Bank" or view.index.astype(str).str.len().max() > 12 else 130
    columns["_index"] = st.column_config.TextColumn(view.index.name, width=index_width, pinned=True)
    view = view[["Attempts", "Completed", "Approval %", "Failure %", "Success", "Failed",
                 "Pending", "Unknown", *[k for k in view if k.endswith("declines") or k.endswith("(pp)")]]]
    st.dataframe(view, placeholder="—", column_config=columns, width="stretch")


def period_label(period):
    start, end = period.start_time, period.end_time
    if period.freqstr.startswith("W"):
        if start.month == end.month:
            return f"{start:%d}–{end:%d %b %Y}"
        return f"{start:%d %b %Y} – {end:%d %b %Y}"
    return start.strftime("%b %Y" if period.freqstr=="M" else "%d %b %Y")


def period_trend(frame, grouping):
    unit = {"Daily":"D", "Weekly":"W", "Monthly":"M"}[grouping]
    periods = pd.PeriodIndex(frame.index, freq=unit)
    st.caption(f"{grouping} approval · successful attempts divided by completed attempts.")
    if len(periods) >= 4 and periods[-2] == periods[-3] + 1 and frame.Completed.iloc[-3:-1].gt(0).all():
        previous, latest = frame.iloc[-3], frame.iloc[-2]
        change = latest["Approval %"] - previous["Approval %"]
        st.write(f"{grouping} approval changed by {ui.pp(change)} · "
                 f"{period_label(periods[-3])} at {ui.fmt(previous['Approval %'])} ({previous.Completed:,.0f} completed) "
                 f"to {period_label(periods[-2])} at {ui.fmt(latest['Approval %'])} ({latest.Completed:,.0f} completed).")
        st.caption("A few outcomes can move a small sample sharply. The comparison alone cannot explain the cause.")
    else:
        st.caption("No comparable pair of consecutive periods inside the report window.")
    st.caption(f"Boundary periods excluded from comparison · {period_label(periods[0])} and {period_label(periods[-1])} may be partial. Changes use percentage points (pp).")
    if frame["Approval %"].count() < 2:
        return
    # One null per gap breaks the line without expanding a sparse multi-year file.
    dates, values, counts = [], [], []
    for i, period in enumerate(periods):
        if i and period != periods[i-1] + 1:
            dates.append((periods[i-1] + 1).start_time)
            values.append(None)
            counts.append(["",0])
        dates.append(period.start_time)
        values.append(frame["Approval %"].iloc[i])
        counts.append([period_label(period), int(frame.Completed.iloc[i])])
    fig = go.Figure(go.Scatter(x=dates, y=values, customdata=counts, mode="lines+markers",
                               line_color=ui.BLUE, connectgaps=False, marker_size=5,
                               hovertemplate="%{customdata[0]} · %{y:.2f}% · %{customdata[1]} completed<extra></extra>"))
    fig.update_xaxes(type="date", nticks=5)
    if grouping == "Weekly":
        ticks = periods[::(len(periods)+2)//3]
        fig.update_xaxes(tickmode="array", tickvals=[p.start_time for p in ticks],
                         ticktext=[period_label(p).replace(" – ","<br>").replace(" 20","<br>20") for p in ticks])
    fig.update_yaxes(range=[-2,102], ticksuffix="%")
    charts.draw(fig, 245)

