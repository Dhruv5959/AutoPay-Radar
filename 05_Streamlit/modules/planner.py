"""Business workflow. Only calculated plans may be saved for comparisons."""
from copy import deepcopy
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from . import business as calc, ui, charts as ch

S = st.session_state
CATEGORIES = ["Other","Gym memberships","Tuition fees","Coaching subscriptions","SaaS subscriptions",
              "Recurring delivery services","Membership organisation","Milk delivery","Retail subscription",
              "Recurring services","Small finance business"]
EXAMPLES = dict(zip(CATEGORIES[1:6],[(1000,80),(340,84),(650,77),(2000,75),(480,82)]))
SAMPLE = [{"Bank":name,"Share %":share,"Attempts":n,"Approval %":rate}
          for name,share,n,rate in [("Bank A",50,500,80),("Bank B",30,300,70),("Bank C",20,200,90)]]
COLUMNS = ["Bank","Share %","Attempts","Approval %","Business %","Technical %"]


def prefix():
    return f"plan_{S.get('revision',0)}_"


def change(**values):
    S.pop("result",None)
    S.business = {**S.get("business",{}),**values}
    S.revision = S.get("revision",0)+1
    st.rerun()


def chart(df, x, columns, key, stacked=False):
    fig = go.Figure()
    for i,name in enumerate(columns):
        fig.add_bar(x=df[x],y=df[name],name=name,marker_color=ch.emphasis(df[name]) if len(columns)==1 else ["#98989D",ui.CORAL,ui.AMBER][i])
    fig.update_layout(barmode="stack" if stacked else "group",showlegend=len(columns)>1)
    ch.draw(fig,270,key=key)


def mix_editor(app,draft,history,n):
    manual = not history
    rows = draft.get("rows",[])
    basis = st.radio("Distribution",["Shares","Exact counts"],horizontal=True,
                     index=int(draft.get("exact",False)),key=prefix()+"basis")
    exact = basis=="Exact counts"
    draft["exact"] = exact
    if history:
        chosen = st.multiselect("Choose reporting banks",app.names,
                    default=[r["Bank"] for r in rows if r["Bank"] in app.names],key=prefix()+"names")
        existing = {r["Bank"]:r for r in rows}
        rows = [existing.get(b,{"Bank":b}) for b in chosen]
    elif st.button("Use sample distribution"):
        request_plan(dict(method="Bank distribution", rows=SAMPLE, n=1000, sample_mix=True))
    if manual and not rows:
        rows = [{"Bank":""}]
    if not rows:
        draft["rows"]=[]
        st.info("Choose banks to enter a distribution.")
        return []
    fields = ["Bank","Attempts" if exact else "Share %"]
    if manual:
        fields += COLUMNS[3:]
    frame = pd.DataFrame(rows).reindex(columns=fields)
    for k in fields[1:]:
        frame[k] = pd.to_numeric(frame[k],errors="coerce").astype(float)
    st.caption("Edit the cells below. Use the left row selector and Delete to remove a row." if manual else
               "Enter the expected mix. Rates come from the selected reporting window.")
    # Keep a stable editor input across reruns to avoid resetting the first change.
    key = prefix()+str(exact)+str(history)
    if history:
        key += str(tuple(chosen))
    if key not in S:
        S["seed"+key]=frame
    seed = S["seed"+key]
    edited = st.data_editor(seed,hide_index=True,width="stretch",key=key,
                 disabled=["Bank"] if history else [],num_rows="dynamic" if manual else "fixed",
                 column_config={k:st.column_config.NumberColumn(k,min_value=0,max_value=10**10 if exact and k=="Attempts" else 100,
                   step=1 if k=="Attempts" else .0001) for k in fields[1:]})
    rows = edited.to_dict("records")
    draft["rows"]=rows
    remaining = (n if exact else 100)-edited[fields[1]].sum()
    st.caption(f"Unallocated · {remaining:,.6g} "+("attempts" if exact else "%")+" · The total must be exact.")
    with st.container(horizontal=True):
        if manual and st.button("Add bank"):
            change(rows=rows+[{"Bank":""}])
        if manual and st.button("Remove last bank"):
            change(rows=rows[:-1])
        if st.button("Distribute equally") and rows:
            total = n if exact else 1000000
            for i,row in enumerate(rows):
                row[fields[1]]=(total//len(rows)+int(i<total%len(rows)))/(1 if exact else 10000)
            change(rows=rows)
        if st.button("Clear distribution"):
            change(rows=[])
    return rows


def replace_plan(draft):
    if S.get("business"):
        S.previous_plan = deepcopy(S.business)
    S.business = deepcopy(draft)
    S.pop("result", None)
    S.revision = S.get("revision", 0) + 1
    if "bounds" in draft:
        S.keep_period = draft["bounds"]
    S.destination = "planner"
    st.rerun()


def request_plan(draft):
    current = S.get("business", {})
    if (current.get("history") or current.get("exact") or current.get("method","Quick calculator")!="Quick calculator"
            or current.get("a") is not None or current.get("rows") or current.get("n", 1000) != 1000
            or current.get("period", "Next month") != "Next month" or current.get("category","Other") != "Other"
            or any(current.get(k) is not None for k in ("target","low","high","b","t"))):
        ui.confirm_replace("Replace the current planner inputs? Saved scenarios will stay available.", replace_plan, draft)
    else:
        replace_plan(draft)


def rate_source(draft, history, demo):
    if history:
        return "Synthetic bank reference" if demo else "Historical bank reference"
    if draft.get("method") == "Bank distribution":
        return "Hypothetical bank mix" if draft.get("sample_mix") else "User bank estimates"
    if draft.get("imported"):
        return "Synthetic sample" if draft["imported"].startswith("Synthetic") else "Uploaded payment history"
    return "Hypothetical example" if draft.get("sample") else "User estimate"


def planner(app):
    from .benchmarks import historical_inputs
    app.header("Payment Planner","Estimate approvals using an assumed rate, a bank mix or your uploaded history.","For businesses")
    draft = S.setdefault("business",{})
    key = prefix()
    with st.container(horizontal=True,key="planbar",vertical_alignment="center"):
        if st.button("Reset all inputs",icon=":material/restart_alt:"):
            request_plan({})
        example = st.selectbox("Hypothetical example", list(EXAMPLES), index=None,
                               placeholder="Choose example", filter_mode=None, label_visibility="collapsed", key=key+"ex")
        if st.button("Load hypothetical example", disabled=example is None):
            n,a = EXAMPLES[example]
            request_plan(dict(n=n,a=float(a),category=example,sample=True,example=example))
    if S.get("previous_plan") is not None and st.button("Return to previous inputs"):
        request_plan(S.previous_plan)
    inputs,summary = st.columns([1.35,1])
    with inputs:
        with ui.block("Business information","Use anonymous labels. Each attempt is one collection request."):
            a,b = st.columns(2)
            c = st
            category=a.selectbox("Business category",CATEGORIES,filter_mode=None,index=CATEGORIES.index(draft.get("category","Other")),key=key+"cat")
            period=b.text_input("Planning period",draft.get("period","Next month"),max_chars=60,key=key+"period")
            n=c.number_input("Expected payment attempts",0,10**10,draft.get("n",1000),key=key+"n",step=1)
            methods = ["Quick calculator","Bank distribution","Payment history"]
            labels = {"Payment history":"Use my payment history", "Quick calculator":"Enter my own estimate",
                      "Bank distribution":"Advanced bank distribution"}
            method = st.radio("Input method", list(labels), format_func=labels.get,
                              index=list(labels).index(draft.get("method", methods[0])), key=key+"method")
            if method=="Bank distribution":
                st.caption("Enter one row per bank. Allocate exactly 100% or the full attempt count. Rates are estimates.")
            draft.update(category=category,period=period,n=n,method=method)
            st.caption("Category labels your plan. It does not set an industry rate.")
            if "accepted" in S:
                reference = S.accepted[2]
                st.caption("Loaded history · " + reference + (". Rate applied." if draft.get("imported") and method==methods[0]
                           else ". Select Use my payment history to apply its rate."))
                if reference.startswith("Synthetic") and category != "Other":
                    sample_name = reference.split(" · ")[-1] if " · " in reference else "payment"
                    st.caption(f"This fictional {sample_name} history may not represent your {category.lower()} business.")
            if draft.get("example") and category != draft["example"]:
                st.caption(f"The example assumes {draft['example']}. Changing category keeps its assumptions until you edit them.")
        if method=="Payment history":
            S.pop("result",None)
            from .imports import transfer
            if S.get("accepted"):
                data, _, label, _ = S.accepted
                transfer(app, data, label)
            else:
                st.info("Confirm a report or load a sample to use its completed-attempt approval rate.")
            app.link("history","Open payment history","go_history","primary")
            return
        history=False
        bounds=None
        dates=None
        rows=None
        with ui.block("Payment assumptions",f"{category} · {period}"):
            if draft.get("sample") and method==methods[0]:
                st.caption("You are viewing fictional sample data. These assumptions are editable.")
            if method==methods[0]:
                approval=st.number_input("Approval assumption (%)",0.0,100.0,draft.get("a"),step=.1,format="%.4f",key=key+"rate")
                if approval != draft.get("a"):
                    for field in ("imported","sample","example"):
                        draft.pop(field,None)
                draft["a"]=approval
                if not draft.get("imported") and not draft.get("sample"):
                    st.caption("Source · User-entered approval assumption")
                if draft.get("imported"):
                    st.caption(str(draft["imported"])+" · Based on the previous import. Edits are hypothetical.")
                with st.expander("Optional decline rates and scenarios"):
                    st.caption("Supply both decline rates to chart the split. Together with approval they must total 100%.")
                    b,t=st.columns(2)
                    draft["b"]=b.number_input("Business declines (%)",0.,100.,draft.get("b"),key=key+"bd")
                    draft["t"]=t.number_input("Technical declines (%)",0.,100.,draft.get("t"),key=key+"td")
                    l,h=st.columns(2)
                    draft["low"]=l.number_input("Low approval (%)",0.,100.,draft.get("low"),key=key+"low")
                    draft["high"]=h.number_input("High approval (%)",0.,100.,draft.get("high"),key=key+"high")
                rows=[{"Bank":"All attempts","Share %":100,"Approval %":approval,
                       "Business %":draft.get("b"),"Technical %":draft.get("t")}]
            else:
                if app.names:
                    label="Synthetic bank scenarios" if app.demo else "Eligible historical scenarios"
                    history=st.radio("Rate source",["Custom rates per bank",label],horizontal=True,
                                     index=int(draft.get("history",False)),key=key+"hist")==label
                draft["history"]=history
                if history:
                    st.caption("These bank rates describe a reporting population. Use them for sensitivity checks only.")
                    dates=app.period_filter()
                    draft["bounds"]=(ui.stamp(dates[0]),ui.stamp(dates[-1]))
                if not history and draft.get("sample_mix"):
                    st.caption("This bank mix starts from a fictional example. Your edits remain hypothetical.")
                rows=mix_editor(app,draft,history,n)
                if not history:
                    l,h=st.columns(2)
                    draft["low"]=l.number_input("Optional low portfolio approval (%)",0.,100.,draft.get("low"),key=key+"lo")
                    draft["high"]=h.number_input("Optional high portfolio approval (%)",0.,100.,draft.get("high"),key=key+"hi")
            target=st.number_input("Target approval rate (%) · optional",0.,100.,draft.get("target"),key=key+"target")
            draft["target"]=target
        exact=method==methods[1] and draft.get("exact",False)
        coverage=None
        trend=pd.DataFrame()
        error=None
        if history and rows:
            try:
                rows,bounds,coverage,trend=historical_inputs(app,rows,n,exact,dates)
            except ValueError as exc:
                error=str(exc)
                st.warning(error)
        if not S.get("result") or repr(S.result["draft"])!=repr(draft):
            assumption = ui.fmt(draft.get("a")) if method == methods[0] else "From bank mix"
            ui.note(f"{category} · {period} · {n:,} attempts",
                    f"Approval assumption · {assumption} · Rate source · {rate_source(draft,history,app.demo)}")
        if S.get("result") and repr(S.result["draft"])!=repr(draft):
            S.pop("result")
            st.info("Inputs changed. Calculate outcomes again for this scenario.")
        if st.button("Calculate outcomes",type="primary",icon=":material/calculate:",width="stretch"):
            try:
                if error:
                    raise ValueError(error)
                result,table=calc.plan(n,rows,exact)
                current=result["Approval %"]
                scenarios=pd.DataFrame()
                if bounds is not None:
                    scenarios=calc.cases(n,*bounds)
                elif draft.get("low") is not None or draft.get("high") is not None:
                    scenarios=calc.cases(n,draft.get("low"),current,draft.get("high"))
                source=rate_source(draft,history,app.demo)
                result.update(Source=source,Category=category,Period=period)
                if coverage:
                    result["Matched month coverage"]=coverage
                if draft.get("imported") and method==methods[0]:
                    result["Reference"]=draft["imported"]
                goal=calc.goals(n,current,target) if target is not None else {}
                S.result=dict(summary=result,table=table,trend=trend,cases=scenarios,
                              goal=goal,draft=deepcopy(draft))
            except (ValueError,KeyError) as exc:
                st.error(str(exc))
                return
    if S.get("result"):
        results(app,S.result,summary)
    else:
        with summary,ui.block("Expected outcomes","Hypothetical attempt outcomes"):
            st.html('<div class="empty">'+ui.icon(0,ui.WHITE)+'<strong>Ready when you are</strong>'
                    '<span>Enter attempts and an approval percentage, then select Calculate outcomes. A decline split is optional.</span></div>')
            ui.title("What you’ll see")
            ui.note("Approved and declined attempts", "Breakdown by bank when supplied", "Target comparison when supplied")
    with st.expander("How to read this estimate"):
        st.write("Expected approvals are the attempt count multiplied by your assumed approval rate. The remaining attempts are projected declines. Required attempts round up to reach a target at that rate.")
        st.write("If each attempt has the same assumed amount, multiplying unrounded expected approvals by that amount estimates approved value. This planner models counts. Settlement requires separate evidence.")
        st.write("Low, base and high scenarios show sensitivity to different rates. Saved scenarios compare with the first plan. A percentage point is the difference between two rates.")
    with st.expander("Reverse planning · required attempts"):
        desired=st.number_input("Desired approved attempts",0,10**10,800,key=key+"desired")
        assumed=st.number_input("Assumed approval (%)",0.,100.,80.,key=key+"assumed")
        try:
            st.write(f"Required attempts at that rate · {calc.required(desired,assumed):,}")
        except ValueError as exc:
            st.info(str(exc))
        st.caption("Scenario arithmetic only. Follow your approved payment and retry procedures.")


def results(app,payload,summary):
    from .reports import business_report
    r=payload["summary"]
    table=payload["table"]
    scenarios=payload["cases"]
    goal=payload["goal"]
    with summary,st.container(border=True):
        ui.section("Projected outcomes","Rate source · "+r["Source"])
        if "Matched month coverage" in r:
            st.caption("Matched month coverage · " + r["Matched month coverage"])
        st.text(f'{r["Category"]} · {r["Period"]}')
        ui.cards([(k,f"{r[k]:,}", "Attempts","Whole attempts rounded together to preserve the total.")
                  for k in ["Attempts","Approved","Declined"]]+[
                  ("Approval assumption",ui.fmt(r["Approval %"]),"Combined rate","Weighted by your entered mix.")])
        lines=[f'At {r["Approval %"]:.2f}% approval, about {r["Approved"]:,} of {r["Attempts"]:,} attempts would be approved.']
        if goal:
            lines.append(f'The target changes approval by {ui.pp(goal["Change pp"])} and expected approvals by {goal["Additional"]:+,.2f}.')
        if not scenarios.empty:
            lines.append(f'Low to high spans {scenarios.Approved.iloc[-1]-scenarios.Approved.iloc[0]:,} rounded approvals.')
        if r["Technical declines"] and r["Business declines"] is not None:
            lines.append(f'Technical declines account for {100*r["Technical declines"]/(r["Business declines"]+r["Technical declines"]):.2f}% of classified declines. Review incident reports for context.')
        ui.note(*lines)
        st.caption("Hypothetical estimate. Approval does not guarantee settlement or revenue.")
        payload["observations"]=lines
    tabs=st.tabs(["Outcomes","Bank mix","Scenarios","Calculation"])
    with tabs[0]:
        split=pd.Series({k:r[k] for k in ("Business declines","Technical declines")},dtype=float)
        show_split = split.notna().all() and split.sum() > 0
        primary,secondary = st.columns(2) if show_split else (st.container(),None)
        with primary:
            ch.donut(pd.Series({k:r[k] for k in ["Approved","Declined"]}),{"Approved":ui.GREEN,"Declined":ui.CORAL},ui.fmt(r["Approval %"]))
        if show_split:
            with secondary:
                ch.donut(split,dict(zip(split.index,[ui.BLUE,ui.AMBER])),"Declines")
        else:
            for name,value in split.dropna().items():
                st.write(f"{name} · {value:,.2f}")
        if goal:
            st.write("Relative change · "+ui.fmt(goal["Relative %"],signed=True))
            chart(pd.DataFrame({"Plan":["Current","Target"],"Approvals":[goal["Current"],goal["Target"]]}),"Plan",["Approvals"],"goal")
    with tabs[1]:
        if len(table)>1:
            chart(table,"Bank",["Approved","Declined"],"bankout",True)
            chart(table,"Bank",["Share %"],"shares")
        st.dataframe(table, placeholder="—", hide_index=True,width="stretch")
        if not payload["trend"].empty:
            ui.title("Matched portfolio history","Only shared dates qualify for the monthly mix.")
            ch.series(payload["trend"])
    with tabs[2]:
        if not scenarios.empty:
            chart(scenarios,"Case",["Approved","Declined"],"ranges",True)
            st.dataframe(scenarios, placeholder="—", hide_index=True)
        else:
            st.caption("Set both optional approval bounds to compare low, base and high cases.")
        ui.title("Sensitivity to approval","Expected approvals as the rate varies from 0% to 100%")
        fig=go.Figure(go.Scatter(x=[0,100],y=[0,r["Attempts"]],mode="lines"))
        fig.add_scatter(x=[r["Approval %"]],y=[r["Expected approvals"]],mode="markers",marker_size=12)
        fig.update_layout(showlegend=False)
        fig.update_xaxes(ticksuffix="%")
        ch.draw(fig,240)
    with tabs[3]:
        st.write("Each bank contributes attempts × share × approval. The sum uses your exact mix. Displayed whole counts use largest remainders with input order breaking ties. A supplied three-rate total can differ from 100% by at most 0.02 percentage points.")
        st.write("Declined attempts can include retries. These illustrations describe attempts, not unique customers, settlement or revenue. Bank mixes are sensitivity tests.")
        st.dataframe(pd.DataFrame([r]),placeholder="—")
    name=st.text_input("Temporary plan name",f"Plan {len(S.get('plans',[]))+1}",max_chars=40)
    with st.container(horizontal=True):
        if st.button("Save scenario",disabled=len(S.get("plans",[]))>=3):
            saved=S.setdefault("plans",[])
            if not name.strip() or name.strip().casefold() in {s["name"].casefold() for s in saved}:
                st.warning("Use a distinct scenario name.")
            else:
                saved.append(dict(name=name.strip(),**deepcopy(payload)))
                st.rerun()
        if st.button("Modify assumptions"):
            S.business=deepcopy(payload["draft"])
            S.pop("result")
            change()
        app.link("plans","Compare scenarios","compareplans","secondary")
    business_report(payload,S.get("plans",[]))


def plans(app):
    app.header("Scenario Comparison","Save up to three plans. Differences use the first plan as the reference.","For businesses")
    saved=S.get("plans",[])
    if not saved:
        st.info("Calculate a plan and save it to start comparing.")
    else:
        table=calc.compare([{"Name":s["name"],**s["summary"]} for s in saved])
        chart(table,"Name",["Approved","Declined"],"saved",True)
        display=table.set_index("Name").T
        for field in display.index:
            if field.endswith("%"):
                display.loc[field]=display.loc[field].map(ui.fmt)
            elif field.endswith(" pp"):
                display.loc[field]=display.loc[field].map(ui.pp)
        st.dataframe(display.map(lambda x:"—" if pd.isna(x) else str(x)), placeholder="—", width="stretch")
        st.caption("Count changes use unrounded expectations. Alternate customer mixes describe sensitivity. Actual customers choose their banks.")
        for i,item in enumerate(saved):
            with st.container(horizontal=True):
                st.text(item["name"])
                if st.button("Duplicate and edit",key=f"duplicate{i}"):
                    request_plan(item["draft"])
                if st.button("Remove",key=f"delete{i}"):
                    S.plans=saved[:i]+saved[i+1:]
                    st.rerun()
    app.link("planner","Open Business Planner","plan_again","primary")
