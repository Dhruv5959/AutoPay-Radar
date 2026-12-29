"""Household planning views, including an independent due-day sweep."""
import calendar
from datetime import date
import plotly.graph_objects as go
import streamlit as st
import pandas as pd
from . import ui,charts as ch,consumer as c
from .consumer import money

S=st.session_state
FIELDS=["Day","Name","Type","Category","Amount"]
EXAMPLE=[[3,"EMI","AUTOPAY","EMI",12000],[7,"Rent","AUTOPAY","Rent",5000],
         [10,"Salary","INCOME","Other",30000],[15,"Insurance","AUTOPAY","Insurance",2000]]
COLORS={"Paid":ui.GREEN,"Income":ui.BLUE,"Simulated bounce":ui.CORAL,
        "Expense paid":ui.AMBER,"Planned expense shortfall":ui.ORANGE}


def update(rows):
    S.events=rows
    for key in list(S):
        if key.startswith("schedule_seed"):
            S.pop(key,None)
    S.event_version=S.get("event_version",0)+1
    S.pop("simulation",None)
    S.pop("fee_result",None)
    S.pop("trial",None)


def schedule_form(app):
    from .imports import schedule_import
    today=date.today()
    version=S.get("event_version",0)
    year,month,opening,first=S.get("settings",(today.year,today.month,0.,False))
    setup,events=st.columns([1,1.65])
    with setup,ui.block("Month and balance","Choose a month and enter the cash available at its start."):
        a,b=st.columns(2)
        d=st
        month=a.selectbox("Month",range(1,13),month-1,format_func=lambda x:calendar.month_name[x],key=f"month{version}")
        year=b.number_input("Year",1900,2200,year,key=f"year{version}")
        opening=d.number_input("Opening balance (₹)",0.,1e12,float(opening),key=f"opening{version}")
        first=st.toggle("Process same-day credits before debits",first,key=f"first{version}")
        st.caption("Income → automatic payments → expenses" if first else "Automatic payments → expenses → income. Rows of the same type keep their input order.")
        S.settings=year,month,opening,first
        with st.container(horizontal=True):
            if st.button("Load ₹10,000 example"):
                S.settings=year,month,10000.,first
                S.schedule_picker=S.get("schedule_picker",0)+1
                S.pop("imported_month",None)
                S.pop("schedule_selection",None)
                S.schedule_label="Synthetic simulation"
                update(pd.DataFrame(EXAMPLE,columns=FIELDS).to_dict("records"))
                st.rerun()
            if st.button("Clear schedule"):
                S.schedule_picker=S.get("schedule_picker",0)+1
                S.pop("imported_month",None)
                S.pop("schedule_label",None)
                S.pop("schedule_selection",None)
                update([])
                st.rerun()
    setup.caption("Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials.")
    with st.expander("Import a schedule · CSV or Excel"):
        pending=schedule_import(app,year,month,update)
    current=S.get("events",[])
    with events,ui.block("Review your schedule","Import a file or add events here. Edit the table to make changes. Days beyond month end move to the last day."):
        if f"events{version}" not in S:
            S[f"schedule_seed{version}"]=pd.DataFrame(current,columns=FIELDS)
        seed=S[f"schedule_seed{version}"]
        rows=st.data_editor(seed,key=f"events{version}",num_rows="dynamic",hide_index=True,width="stretch",
            column_config={"Type":st.column_config.SelectboxColumn(options=c.TYPES),
                "Category":st.column_config.SelectboxColumn(options=c.CATEGORIES),
                "Amount":st.column_config.NumberColumn("Amount ₹",min_value=0.,step=.01),
                "Day":st.column_config.NumberColumn(min_value=1,max_value=31,step=1)}).to_dict("records")
        S.events=rows
        with st.form(f"add_event{version}",clear_on_submit=True):
            a,b,d=st.columns([1,1,1])
            kind=a.selectbox("Event type",c.TYPES)
            name=b.text_input("Event name",max_chars=50)
            category=d.selectbox("Payment category",c.CATEGORIES,index=len(c.CATEGORIES)-1)
            a,b=st.columns(2)
            day=a.number_input("Day of month",1,31,1)
            amount=b.number_input("Event amount (₹)",0.,1e12,0.)
            if st.form_submit_button("Add event"):
                if name.strip() and amount:
                    update(rows+[dict(zip(FIELDS,[day,name,kind,category,amount]))])
                    st.rerun()
                else:
                    st.error("Enter an event name and a positive amount.")
    return rows,pending


def safety(app):
    app.header("AutoPay Safety Check","Choose a month, set your balance and add events to simulate which payments are covered.","For individuals")
    results=st.container(key="safety_results")
    rows,pending=schedule_form(app)
    year,month,opening,first=S.settings
    sim=S.get("simulation")
    changed=sim and (sim["settings"]!=S.settings or sim["rows"]!=rows)
    if pending or not rows or changed or S.get("imported_month",(year,month))!=(year,month):
        for key in ("simulation","trial","fee_result"):
            S.pop(key,None)
        if pending:
            st.info("Review and confirm the uploaded schedule, or remove the file to use manual entries.")
            return
        if not rows:
            st.info("Add an event or import a schedule to run a simulation. A zero opening balance is valid.")
            return
        if S.get("imported_month",(year,month))!=(year,month):
            st.warning("This schedule belongs to a different month. Restore its original month or replace the schedule.")
            return
        st.info("Schedule edited. Run the safety check again.")
    st.caption(S.get("schedule_label","Manual simulation")+" · "+date(year,month,1).strftime("%B %Y"))
    if st.button("Run safety check",type="primary"):
        try:
            events=c.prepare(rows,year,month)
            result=c.simulate(c.paise(opening),events,first)
        except ValueError as exc:
            st.error(str(exc))
            return
        S.simulation=dict(result=result,events=events,settings=S.settings,rows=rows)
        ui.reveal_results()
        S.pop("fee_result",None)
        S.pop("trial",None)
    sim=S.get("simulation")
    if sim:
        with results:
            show(app,sim)


def ledger_table(sim):
    year,month,_,_=sim["settings"]
    frame=pd.DataFrame(sim["result"]["ledger"])
    if len(frame):
        frame.insert(0,"Date",[date(year,month,int(d)) for d in frame.pop("Day")])
        for key in ["Amount","Before","After","Shortfall","Outstanding","Fully funded path","AutoPay path"]:
            frame[key]=frame[key].map(money)
    return frame


def show(app,sim):
    from .reports import personal_report
    r=sim["result"]
    ui.section("Your simulated month","Payment readiness")
    st.caption(S.get("schedule_label","Manual simulation")+" · "+date(*sim["settings"][:2],1).strftime("%B %Y")+
               (" · Income first" if sim["settings"][3] else " · Debits first"))
    for e in sim["events"]:
        if e["day"]!=e["original"]:
            st.text(f'{e["name"]} · day {e["original"]} moved to month end on day {e["day"]}.')
    ui.cards([(label,str(r[k]) if k=="bounces" else money(r[k]),context,helptext)
        for label,k,context,helptext in [
        ("Closing cash","closing","After funded events","Skipped payments do not reduce cash."),
        ("Outstanding","outstanding","Unpaid automatic payments","Full value of bounced payments."),

        ("Bounces","bounces","Simulated","Unaffordable automatic payments."),
        ("Extra opening funds","buffer","All obligations","Minimum top-up to cover every debit.")]])
    ui.cards([("Payment readiness",ui.fmt(r["readiness"]),f'{r["paid"]} of {r["payments"]} paid',"Share of automatic payments covered at due time."),
              ("Scheduled AutoPay",money(r["scheduled"]),"All automatic payments","Includes bounced payments."),
              ("Unfunded expenses",money(r["unfunded"]),"Planned spending","Skipped planned expenses, separate from automatic payments."),
              ("Total income",money(r["income"]),"Opening cash "+money(r["opening"]),"Income excludes cash already available.")])
    if r["outstanding"] or r["unfunded"]:
        st.warning("Cash can remain positive because unpaid debits were skipped. No retry or second deduction is assumed.")
    st.caption("Extra opening funds cover the largest temporary deficit if every automatic payment and planned expense is paid on time. Fees are separate.")
    st.caption(f'AutoPay-only extra opening funds · {money(r["auto_buffer"])}  |  Lowest cash · {money(r["minimum"])}  |  Planned expenses · {money(r["expenses"])}')
    if r["difficulties"]:
        problem=next(x for x in r["ledger"] if x["Shortfall"])
        st.text(f'First difficulty · day {problem["Day"]} · {problem["Event"]} · {problem["Explanation"]}')
    with st.container(horizontal=True):
        app.link("dates","Try a different due day","trydate","primary")
        app.link("fees","Estimate fees","tryfees","secondary")
    if r["ledger"]:
        with ui.block("Balance after each event","Unpaid items leave cash available. They remain outstanding without a retry."):
            fig=go.Figure()
            points=r["ledger"]
            fig.add_scatter(x=[0]+[row["Day"] for row in points],y=[r["opening"]/100]+[row["After"]/100 for row in points],
                            line_shape="hv",mode="lines",name="Balance",showlegend=False)
            for status,color in COLORS.items():
                group=[row for row in points if row["Status"]==status]
                if group:
                    fig.add_scatter(x=[row["Day"] for row in group],y=[row["After"]/100 for row in group],
                        mode="markers",name=status,marker=dict(size=11,color=color),
                        customdata=[[money(row["After"]),money(row["Outstanding"])] for row in group],
                        hovertemplate="Day %{x} · %{customdata[0]}<br>Outstanding %{customdata[1]}")
            fig.add_hline(y=0,line_dash="dot")
            fig.update_xaxes(title="Day of month",tickformat="d")
            fig.update_yaxes(tickprefix="₹")
            ch.draw(fig,370)
            ui.table(ledger_table(sim),hide_index=True)
    personal_report(sim,ledger_table(sim))


def dates(app):
    from .reports import personal_report
    app.header("Due-Date Simulator","Move one automatic payment and rerun every event in order.","For individuals")
    sim=S.get("simulation")
    if not sim or not sim["result"]["payments"]:
        st.info("Run a safety check with at least one automatic payment first.")
        app.link("safety","Enter schedule","new_schedule","primary")
        return
    choices={e["id"]:e for e in sim["events"] if e["kind"]=="AUTOPAY"}
    controls,plot=st.columns([1,1.55])
    with controls,ui.block("Payment assumptions"):
        chosen=st.selectbox("Payment",list(choices),format_func=lambda k:f'{k+1} · {choices[k]["name"]} · day {choices[k]["day"]}')
        current=choices[chosen]["day"]
        r=sim["result"]
        sweep=c.sweep(r["opening"],sim["events"],sim["settings"][3],chosen)
        day=st.slider("Hypothetical due day",1,28,min(28,current))
        trial=sweep.iloc[day-1]
        best=sweep.Buffer.min()
        ties=sweep.loc[sweep.Buffer.eq(best),"Day"].tolist()
        ui.note(f'Day {current} → {day} · buffer {money(r["buffer"])} → {money(trial.Buffer)} · change {money(trial.Buffer-r["buffer"])}.',
                f'Bounce count change {trial.Bounces-r["bounces"]:+d}. New difficulties · {trial.New}.',
                f'Lowest buffer {money(best)} on days '+", ".join(map(str,ties))+".")
        year,month=sim["settings"][:2]
        cells = "".join(f'<span class="{"chosen" if d==day else ""}">{d or ""}</span>'
                        for week in calendar.monthcalendar(year,month) for d in week)
        st.html(f'<div class="month">{calendar.month_name[month]} {year}</div>'
                '<div class="calendar">'+''.join(f'<b>{v}</b>' for v in "MTWTFSS")+cells+'</div>')
    fig=go.Figure()
    fig.add_scatter(x=sweep.Day,y=sweep.Buffer/100,name="Required buffer",mode="lines")
    for mask,label,color,symbol in [(sweep.Buffer.eq(best),"Lowest",ui.GREEN,"circle"),
            ((sweep.Bounces>0)|(sweep.Unfunded>0),"Difficulty",ui.CORAL,"x")]:
        part=sweep[mask]
        fig.add_scatter(x=part.Day,y=part.Buffer/100,name=label,mode="markers",marker=dict(size=10,color=color,symbol=symbol))
    fig.add_vline(x=current,line_dash="dot",annotation_text="Current",annotation_position="top left" if current>14 else "top right",
                  annotation_bgcolor="#29292B",annotation_yshift=-20)
    fig.update_xaxes(title="Hypothetical day",range=[0,max(current,28)+1])
    if sweep.Buffer.nunique()==1:
        # A flat buffer should not suggest sub-rupee swings from Plotly's auto range.
        fig.update_yaxes(range=[0,max(1,1.15*best/100)])
    fig.update_yaxes(tickprefix="₹")
    fig.add_vline(x=day,line_color=ui.BLUE,line_width=1.5)
    with plot,ui.block("Required opening buffer",f"Selected day · {day}"):
        ui.cards([("Buffer",money(trial.Buffer),"All obligations","Minimum extra opening balance."),
                  ("Closing cash",money(trial.Closing),"After events","Balance on the simulated path."),
                  ("Outstanding",money(trial.Outstanding),"Unpaid automatic payments","Skipped payments remain due.")])
        ch.draw(fig,350)
    display=sweep.copy()
    for col in ["Buffer","Closing","Outstanding","Unfunded"]:
        display[col]=display[col].map(money)
    ui.table(display,hide_index=True)
    st.caption("Changing an actual payment due date may require approval from your lender, bank or service provider.")
    S.trial=display.assign(Selected=display.Day.eq(day),Original=current,Payment=choices[chosen]["name"])
    personal_report(sim,ledger_table(sim))


def fees(app):
    from .reports import personal_report
    app.header("Bounce Fee Calculator","Estimate possible charges using the amounts in your agreements.","For individuals")
    sim=S.get("simulation")
    token=S.get("epoch",0)
    inputs,summary=st.columns([1.25,1])
    with inputs,ui.block("Charges per bounce","Use the amounts in your agreements."):
        n=sim["result"]["bounces"] if sim else st.number_input("Simulated bounce count",0,1000000,0,key=f"bounces{token}")
        st.write(f"Simulated bounces · {n}")
        override=st.number_input("Manual count",0,1000000,0,key=f"count{token}") if st.checkbox("Override count",key=f"override{token}") else None
        amounts=[col.number_input(k+" per occurrence (₹)",0.,1e12,0.,step=1.,key=f"{k}{token}") for col,k in
                 zip([st]*3,["Bank fee","Lender fee","Other charges"])]
        costs=c.fees(n,*amounts,override)
    occurrences=str(costs["Count"])+(" occurrence" if costs["Count"]==1 else " occurrences")
    with summary,ui.block("Total potential fee",occurrences):
        st.html(f'<div class="total">{money(costs["Total"])}</div>')
        ui.cards([(k,money(v),occurrences,"Count multiplied by your entered fee.") for k,v in list(costs.items())[1:-1]])
    st.caption("Enter zero for any fee that does not apply. Actual charges depend on agreements, waivers and institution policies.")
    S.fee_result=pd.DataFrame([{"Occurrences":costs["Count"],"Manual override":override is not None,
        **{k:money(v) for k,v in list(costs.items())[1:]},**dict(zip(["Bank ₹","Lender ₹","Other ₹"],amounts))}])
    if sim:
        personal_report(sim,ledger_table(sim))
