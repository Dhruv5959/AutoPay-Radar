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


def has_schedule():
    return bool(S.get("events") or S.get("settings", (0, 0, 0))[2]
                or S.get("schedule_label") or S.get("event_draft"))


def set_schedule(rows, settings, label):
    S.settings = settings
    from .imports import discard_upload
    discard_upload("schedule")
    S.pop("upload_settings", None)
    S.pop("event_draft", None)
    S.schedule_mode = "edit"
    if label:
        S.schedule_label = label
        S.imported_month = settings[:2]
    else:
        S.pop("schedule_label", None)
        S.pop("imported_month", None)
    update(rows)


def request_example(app):
    from .imports import load_sample
    if has_schedule() or "pending_schedule" in S:
        ui.confirm_replace("Replace the schedule and opening balance with the November household example?",
                           load_sample, app, "Household")
    else:
        load_sample(app, "Household")


def short_example():
    year, month, _, first = S.get("settings", (date.today().year, date.today().month, 0., False))
    rows = pd.DataFrame(EXAMPLE, columns=FIELDS).to_dict("records")
    set_schedule(rows, (year, month, 10000., first), "Synthetic short example")


def schedule_form(app):
    from .imports import schedule_import
    today = date.today()
    version = S.get("event_version", 0)
    year, month, opening, first = S.get("settings", (today.year, today.month, 0., False))
    mode = S.get("schedule_mode", "edit")
    source = S.get("schedule_label", "Manually entered schedule")
    st.caption("Active source · " + source)
    if source.startswith("Synthetic"):
        st.info("You are viewing fictional sample data.")
    with st.container(horizontal=True):
        own_label = "Start with my own data" if source.startswith("Synthetic") else "Create my own schedule"
        if st.button(own_label, type="primary" if mode=="edit" else "secondary"):
            if has_schedule() or "pending_schedule" in S:
                ui.confirm_replace("Discard this schedule and balance to start with an empty month?",
                                   set_schedule, [], (today.year, today.month, 0., False), None)
            else:
                S.schedule_mode = "edit"
                st.rerun()
        if st.button("Upload my schedule", type="primary" if mode=="upload" else "secondary"):
            S.schedule_mode = "upload"
            st.rerun()
        if st.button("Try household example", type="primary" if mode=="example" else "secondary"):
            S.schedule_mode = "example"
            st.rerun()
    if mode != "edit":
        if st.button("Back to current schedule"):
            S.schedule_mode = "edit"
            st.rerun()
        if mode == "example":
            st.caption("Both examples use fictional events and ₹10,000 opening cash.")
            if st.button("November 2026 · Full household", type="primary"):
                request_example(app)
            if st.button("Load ₹10,000 example", help="Four events in your selected month"):
                if has_schedule() or "pending_schedule" in S:
                    ui.confirm_replace("Replace the current schedule with the four-event example?", short_example)
                else:
                    short_example()
                    st.rerun()
            return None
    if mode == "upload":
        version = f"upload_{version}"
        initial = (today.year, today.month, 0., False) if source.startswith("Synthetic") else (year, month, opening, first)
        year, month, opening, first = S.get("upload_settings", initial)
    setup, events = st.columns([1, 1.65])
    with setup, ui.block("Month and balance", "Enter the cash available at the start of the month."):
        a,b=st.columns(2)
        month=a.selectbox("Month",range(1,13),month-1,format_func=lambda x:calendar.month_name[x],
                          filter_mode=None,key=f"month{version}")
        year=b.number_input("Year",1900,2200,year,key=f"year{version}")
        opening=st.number_input("Opening balance (₹)",0.,1e12,float(opening),key=f"opening{version}")
        first=st.toggle("Receive income before paying expenses",first,key=f"first{version}")
        st.caption("On the same day, " + ("income arrives before AutoPay and expenses." if first else
                   "AutoPay and expenses come before income.") + " AutoPay runs before planned expenses. Ties follow row order.")
        S["upload_settings" if mode == "upload" else "settings"] = year, month, opening, first
        if mode == "edit" and has_schedule() and st.button("Clear schedule"):
            ui.confirm_replace("Clear the current events and reset your balance?",
                               set_schedule, [], (today.year, today.month, 0., False), None)
    if mode == "upload":
        with events:
            schedule_import(app, year, month)
        return None
    current=S.get("events",[])
    with events,ui.block("Review your schedule", "Days beyond month end move to the last day."):
        if source.startswith("Synthetic"):
            st.caption("Edits here change only the fictional example. Use Start with my own data for a separate schedule.")
        if f"events{version}" not in S:
            S[f"schedule_seed{version}"]=pd.DataFrame(current,columns=FIELDS)
        seed=S[f"schedule_seed{version}"]
        rows=st.data_editor(seed,key=f"events{version}",num_rows="dynamic",hide_index=True,width="stretch",
            column_config={"Type":st.column_config.SelectboxColumn(options=c.TYPES),
                "Category":st.column_config.SelectboxColumn(options=c.CATEGORIES),
                "Amount":st.column_config.NumberColumn("Amount ₹",min_value=0.,step=.01),
                "Day":st.column_config.NumberColumn(min_value=1,max_value=31,step=1)}).to_dict("records")
        if rows != current and "schedule_label" in S and "edited" not in source:
            S.schedule_label = source + " · edited"
        S.events=rows
        if source.startswith("Synthetic"):
            return rows
        draft = S.get("event_draft", {})
        with st.container(border=True):
            a,b,d=st.columns([1,1,1])
            kind = a.selectbox("Event type", c.TYPES, index=c.TYPES.index(draft.get("Type", c.TYPES[0])),
                               filter_mode=None, key=f"kind{version}")
            name = b.text_input("Event name", draft.get("Name", ""), max_chars=50, key=f"name{version}")
            category = d.selectbox("Payment category", c.CATEGORIES, filter_mode=None,
                                   index=c.CATEGORIES.index(draft.get("Category", "Other")), key=f"category{version}")
            a,b=st.columns(2)
            day = a.number_input("Day of month", 1, 31, draft.get("Day", 1), key=f"day{version}")
            amount = b.number_input("Event amount (₹)", 0., 1e12, draft.get("Amount", 0.), key=f"amount{version}")
            if name.strip() or amount or day != 1 or kind != c.TYPES[0] or category != "Other":
                S.event_draft = dict(zip(FIELDS, [day, name, kind, category, amount]))
            else:
                S.pop("event_draft", None)
            if st.button("Add event"):
                duplicate = any(row["Day"] == day and row["Type"] == kind and
                                str(row["Name"]).strip().casefold() == name.strip().casefold() and
                                row["Amount"] == amount for row in rows)
                if duplicate:
                    st.warning("This event is already listed. Give distinct events different names.")
                elif name.strip() and amount:
                    if "schedule_label" in S and "edited" not in source:
                        S.schedule_label = source + " · edited"
                    update(rows + [S.pop("event_draft")])
                    st.rerun()
                else:
                    st.error("Enter an event name and a positive amount.")
    return rows


def safety(app):
    app.header("AutoPay Safety Check","Choose a month, set your balance and add events to simulate which payments are covered.","For individuals")
    results=st.container(key="safety_results")
    rows=schedule_form(app)
    year,month,opening,first=S.get("settings", (date.today().year, date.today().month, 0., False))
    sim=S.get("simulation")
    changed=sim and (sim["settings"]!=S.settings or sim["rows"]!=rows)
    if S.get("event_draft") and rows is not None:
        for key in ("simulation","trial","fee_result"):
            S.pop(key, None)
        st.info("Add the event or discard the draft before running the check.")
        if st.button("Discard draft"):
            S.pop("event_draft")
            update(rows)
            st.rerun()
        return
    if not rows or changed or S.get("imported_month",(year,month))!=(year,month):
        for key in ("simulation","trial","fee_result"):
            S.pop(key,None)
        if rows is None:
            return
        if not rows:
            st.info("Add an event or import a schedule to run a simulation. A zero opening balance is valid.")
            return
        if S.get("imported_month",(year,month))!=(year,month):
            st.warning("This schedule belongs to a different month. Restore its original month or replace the schedule.")
            target = S.imported_month
            from .imports import switch_period
            st.button("Restore "+date(*target,1).strftime("%B %Y"),on_click=switch_period,args=(target,))
            return
        st.info("Schedule edited. Run the safety check again.")
    st.caption(S.get("schedule_label","Manual simulation")+" · "+date(year,month,1).strftime("%B %Y"))
    if st.button("Run safety check",type="primary"):
        identities = [(row["Day"], row["Type"], str(row["Name"]).strip().casefold(), row["Amount"]) for row in rows]
        if len(set(identities)) < len(rows):
            st.warning("Duplicate schedule entries. Remove the extra row or give distinct events different names.")
            return
        try:
            events=c.prepare(rows,year,month)
            result=c.simulate(c.paise(opening),events,first)
        except ValueError as exc:
            st.error(str(exc))
            return
        S.simulation=dict(result=result,events=events,settings=S.settings,rows=rows,source=S.get("schedule_label","Manually entered schedule"))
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
    ui.cards([("Payments covered", f'{r["paid"]} of {r["payments"]}', ui.fmt(r["readiness"])+" readiness", "Automatic payments funded at due time."),
              ("Payments at risk", str(r["bounces"]), "Simulated bounces", "Unfunded automatic payments."),
              ("Additional funds required", money(r["buffer"]), "At the start of the month", "Covers all scheduled payments and expenses."),
              ("Closing cash", money(r["closing"]), "After funded events", "Skipped debits leave cash available.")])
    ui.cards([("Scheduled AutoPay",money(r["scheduled"]),"All automatic payments","Includes simulated bounces."),
              ("Outstanding payments",money(r["outstanding"]),"Skipped AutoPay","Full amount of skipped automatic payments."),
              ("Unfunded expenses",money(r["unfunded"]),"Skipped spending","Planned expenses the balance could not cover."),
              ("Total income",money(r["income"]),"Opening cash "+money(r["opening"]),"Income excludes opening cash.")])
    if r["outstanding"] or r["unfunded"]:
        st.warning(f'Closing cash is {money(r["closing"])} because skipped debits left cash available. '
                   f'{money(r["outstanding"])} in payments and {money(r["unfunded"])} in expenses remain uncovered.')
    if r["difficulties"]:
        problem = next(x for x in r["ledger"] if x["Shortfall"])
        risks = [row for row in r["ledger"] if row["Status"] == "Simulated bounce"]
        first = risks[0] if risks else problem
        title = "First payment at risk" if risks else "First planned expense at risk"
        with ui.block(title, "First shortfall for this event type · simulated order"):
            st.text(f'Day {first["Day"]} — {first["Event"]}')
            st.write(f'Required · {money(first["Amount"])}   ·   Available just before · {money(first["Before"])}')
            st.write(f'**Immediate shortfall · {money(first["Shortfall"])}**')
            st.caption(f'Covering every event requires {money(r["buffer"])} extra at the start of the month.')
            if first is not problem:
                st.text(f'Earlier expense shortfall · day {problem["Day"]} · {problem["Event"]} · {money(problem["Shortfall"])}')
        for row in risks[1:3]:
            st.text(f'Also at risk · day {row["Day"]} · {row["Event"]} · {money(row["Amount"])}')
        if len(risks) > 3:
            with st.expander(f"All {len(risks):,} payments at risk"):
                st.dataframe(pd.DataFrame(risks)[["Day","Event","Amount"]].assign(
                    Amount=[money(row["Amount"]) for row in risks]), hide_index=True)
    elif r["payments"]:
        st.write("Opening cash and scheduled income cover every listed debit in this order.")
    else:
        st.info("No automatic payments scheduled. Readiness is unavailable.")
    other = c.simulate(r["opening"],sim["events"],not sim["settings"][3])
    order = "debits first" if sim["settings"][3] else "income first"
    st.write(f'With {order}, {other["paid"]} of {other["payments"]} payments would be covered. '
             f'Outstanding payments would be {money(other["outstanding"])} and unfunded expenses {money(other["unfunded"])}.')
    st.caption("This simulation uses your chosen order. Providers determine actual timing and fees.")
    st.caption("Extra opening funds cover the largest temporary deficit if every automatic payment and planned expense is paid on time. Fees are separate.")
    st.caption(f'AutoPay-only extra opening funds · {money(r["auto_buffer"])}  |  Lowest cash · {money(r["minimum"])}  |  Planned expenses · {money(r["expenses"])}')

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
            with st.expander("Detailed event ledger"):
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
