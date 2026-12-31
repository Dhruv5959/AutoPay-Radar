"""Descriptive declines, matched investigations and release governance."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from . import ui, charts as ch, metrics as m
from .performance import STATUS, available


def declines(app):
    app.header("Decline Intelligence","Separate business and technical outcomes from shifts in reporting membership.","Analytics")
    dates,e,_ = app.filters(scope=True)
    if not available(e):
        ch.series(m.monthly(e,dates)[["business","technical"]])
        return
    movement = m.changes(e,dates)
    latest = movement.iloc[-1] if pd.notna(movement.Pairs.iloc[-1]) and movement.Pairs.iloc[-1] else None
    label = f"{ui.stamp(latest.name)} · {int(latest.Pairs)} pairs" if latest is not None else "No pair for final month"
    ui.cards([("Business decline",ui.fmt(e.business.mean()),"Eligible observations","Unweighted mean business decline."),
              ("Technical decline",ui.fmt(e.technical.mean()),"Eligible observations","Unweighted mean technical decline."),
              ("Matched change",ui.pp(latest["Matched banks"]) if latest is not None else "N/A",label,"Matched approval change for the last two selected calendar months."),
              *[(f"Approval {k.lower()}",int(latest[k]) if latest is not None else "N/A",label,"Banks with this direction of approval change.") for k in ["Increases","Decreases"]]])
    rates = m.monthly(e,dates)
    stats = m.profiles(m.balanced(e,app.rank_dates))
    for col,key in zip(st.columns(2),["business","technical"]):
        with col:
            with ui.block(m.METRICS[key]+" trend","Mean by observed month"):
                ch.series(rates[[key]],key="trend_"+key)
            with ui.block("Highest "+m.METRICS[key].lower(),"Banks present on every observed date"):
                ch.ranking(stats,key)
    a,b=st.columns(2)
    with a,ui.block("Approval direction","Banks matched to the previous calendar month"):
        ch.series(movement[["Increases","Decreases"]],"",bars=True,colors={"Increases":ui.GREEN,"Decreases":ui.CORAL})
    with b,ui.block("Approval change by population","Percentage points · consecutive months only"):
        ch.series(movement[["Matched banks","Changing list"]]," pp")
    with ui.block("Investigate two periods","Only banks with an eligible rate on both dates are included"):
        options = sorted(e.month.unique())
        if len(options)<2:
            st.info("Choose a wider period for a paired comparison.")
        else:
            a,b=st.columns(2)
            start = a.selectbox("Earlier month",options[:-1],filter_mode=None,format_func=ui.stamp,index=len(options)-2)
            end = b.selectbox("Later month",[k for k in options if k>start],filter_mode=None,format_func=ui.stamp)
            d = m.pair(e,start,end)
            kind = "Consecutive months" if end==start+pd.offsets.MonthBegin() else "Custom interval · not a monthly change"
            if d["count"]:
                ui.title(f'{kind} · {d["count"]} comparable banks')
                ui.note(f'Approval moved from {ui.fmt(d["previous"])} to {ui.fmt(d["current"])} ({ui.pp(d["approval"])}).',
                        f'Business decline changed by {ui.pp(d["business"])} and technical decline by {ui.pp(d["technical"])}.',
                        f'{d["up"]} banks improved in approval, {d["down"]} declined and {d["count"]-d["up"]-d["down"]} were unchanged.')
            else:
                st.info("These months have no common banks.")
    if app.extension:
        app.extension(app.e)


def quality(app):
    app.header("Data Quality","Which observations can support an execution-rate comparison?","Analytics")
    data = app.raw
    if app.demo:
        ui.note("All quality classifications and permission flags on this page are simulated.")
    st.caption("Entire release · Independent of workspace filters")
    status = data.status.value_counts().reindex(STATUS,fill_value=0)
    share = status.Eligible/len(data)*100
    ui.cards([("Active records",f"{len(data):,}","All collected rows","One active source slot per observation."),
              *[(k,int(v),ui.fmt(100*v/len(data))+" of active",{"Eligible":"Cleared for unweighted rates.","Provisional":"Pending record verification.","Quarantined":"Source or validation conflict."}[k]) for k,v in status.items()],
              ("Usable records",ui.fmt(share),"Eligible / active","Share of collected observations eligible for rates.")])
    by = data.groupby("month")
    matrix = pd.DataFrame({"Active":by.size(),"Verified":by.verified.all(),
                           "Eligible":by.status.apply(lambda x:x.eq("Eligible").sum())}).reindex(app.dates)
    matrix["Excluded"] = matrix.Active-matrix.Eligible
    matrix["Coverage"] = matrix.Eligible/matrix.Active*100
    a,b = st.columns([1,2])
    with a,ui.block("Validation status"):
        ch.donut(status,STATUS,ui.fmt(share))
    with b,ui.block("Monthly analytical coverage","Zero eligibility is a coverage result. Performance remains blank."):
        ch.series(matrix[["Coverage"]],bars=True)
    with ui.block("Eligible versus excluded","Number of active observations by file month"):
        f = go.Figure()
        for k,color in zip(["Eligible","Excluded"],["#77777C",ui.ORANGE]):
            f.add_bar(name=k,x=matrix.index,y=matrix[k],marker_color=color)
        f.update_layout(barmode="stack")
        ch.month_axis(f,matrix.index)
        ch.draw(f)
    a,b=st.columns(2)
    excluded = int(data.status.ne("Eligible").sum())
    with a,ui.block(f"Issues among {excluded:,} excluded records",
                    "Provisional records await verification. Quarantined records have conflicts. One row can have several issues.") :
        issues = data.loc[data.status.ne("Eligible"),"issues"].str.split("|",regex=False).explode().value_counts().sort_values()
        issues = issues[issues.index!=""]
        if len(issues):
            f = go.Figure(go.Bar(y=issues.index.str.replace("_"," ").str.title(),x=issues,orientation="h",
                                marker_color=ch.emphasis(issues),text=issues,textposition="auto"))
            f.update_yaxes(dtick=1,showgrid=False)
            ch.draw(f,max(270,len(issues)*32))
        else:
            st.caption("No issue codes recorded.")
    with b,ui.block(f"Governance checks across all {len(data):,} records",
                    "Includes rate-eligible records. Checks overlap. Month verification uses calendar months.") :
        counts = {"Verified months":f"{matrix.Verified.sum()} of {len(matrix)}",
                  "Rate eligible":f"{len(app.e):,} of {len(data):,}","Volume eligible":int(data.volume.sum()),
                  "Publication ready":int(data.publish.sum())}
        if not app.demo:
            counts.update({"Unknown units":int(data.issues.str.contains("UNKNOWN_UNIT").sum()),
                           "Reuse pending":int(data.issues.str.contains("REUSE_PENDING").sum())})
        for k,v in counts.items():
            st.html(f'<div class="row"><span>{k}</span><b>{v}</b></div>')
        st.caption("Source verification confirms period and provenance. Rate eligibility adds identity and numeric checks. Unweighted rates can be used even when volume units are unverified. Volume analysis requires verified units. Reuse and publication require separate authorization.")
    with ui.block("Bank-month availability","Held marks identifiable exclusions. A blank identity is never assigned to a bank."):
        chosen = st.multiselect("Filter institutions",app.names,placeholder="All eligible institutions")
        if app.demo:
            marks = data.assign(flag=data.status.eq("Eligible").astype(int)+2)
            table = marks.pivot_table(index="bank",columns="month",values="flag",aggfunc="max")
            table = table.reindex(index=chosen or app.names,columns=app.dates).fillna(0)
            table.loc[:,matrix.index[matrix.Verified.eq(False)]]=1
        else:
            table = pd.DataFrame({bank:m.availability(data,bank,app.dates).code.map(
                {"A":0,"U":1,"Q":2,"P":2,"E":3}) for bank in chosen or app.names}).T
        ch.heat(table,availability=True)
    with ui.block("Source verification matrix"):
        matrix.index = matrix.index.strftime("%Y-%m")
        matrix["Verified"]=matrix.Verified.map({True:"Confirmed",False:"Unresolved"}).fillna("Missing")
        matrix.rename(columns={"Coverage":"Coverage %"},inplace=True)
        st.dataframe(matrix, placeholder="—", width="stretch")
