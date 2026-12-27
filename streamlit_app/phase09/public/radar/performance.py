"""Executive, bank, comparison and peer workspaces."""
from html import escape
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from . import charts as ch, metrics as m, ui

STATUS = {"Eligible":ui.GREEN,"Provisional":ui.AMBER,"Quarantined":ui.CORAL}


def rate_cards(e):
    return [("Avg. approval rate" if k=="approval" else m.METRICS[k],ui.fmt(e[k].mean()),f"{len(e):,} observations",
             "Unweighted mean of eligible bank-month rates in this selection.") for k in m.RATES]


def available(e):
    if e.empty:
        st.info("No eligible observations in this selection. Widen the period or reset the filters.")
        return False
    return True


def overview(app):
    app.header("Business Dashboard","Execution performance across reporting banks and periods.")
    primary,context = st.columns([1.95,1])
    with context:
        dates,e,panel = app.filters(scope=True,compact=True)
        active = app.raw[app.raw.month.isin(dates)]
        share = active.status.eq("Eligible").mean()*100
        ui.cards([("Eligible banks",e.bank.nunique(),f"{e.month.nunique()} observed months","Distinct eligible institutions after filters."),
                  ("Coverage",ui.fmt(share),"All banks in period","Eligible rows divided by all active rows for the selected file dates. Independent of bank and cohort.")])
    if e.empty:
        with primary:
            available(e)
        return
    monthly = m.monthly(e,dates)
    ref = m.benchmarks(panel)
    stats = m.profiles(m.balanced(e,app.rank_dates))
    best = monthly.approval.idxmax()
    moves = m.changes(e,dates)["Matched banks"].dropna()
    with primary, ui.block("Monthly performance","Unweighted outcomes · Blank months have no eligible observations"):
        ui.cards(rate_cards(e))
        ch.series(monthly,height=290)
        if len(moves):
            ui.badges([(f"{ui.pp(moves.iloc[-1])} matched approval · {ui.stamp(moves.index[-1])}",ui.BLUE)])
        else:
            st.caption("No consecutive matched periods.")
    a,b,c = st.columns([1,1,1.18])
    with a,ui.block("Selection insights","Approval distribution · Eligible bank-months"):
        ui.note(f"Approval peaked at {ui.fmt(monthly.loc[best,'approval'])} in {ui.stamp(best)}.",
                f"{len(stats)} banks appear in all {e.month.nunique()} observed months of this selection.")
        f = go.Figure(go.Histogram(x=e.approval,marker_color="#404043",marker_line_color="#666669",marker_line_width=1,nbinsx=16))
        f.update_xaxes(ticksuffix="%")
        f.update_layout(bargap=.15)
        ch.draw(f,210)
    with b,ui.block("Performance groups","Current balanced banks in selection"):
        groups = m.classify(m.profiles(panel[panel.bank.isin(e.bank.unique())]),ref)
        counts = groups.group.value_counts().reindex(m.GROUPS,fill_value=0)
        ch.donut(counts,ui.CLASS,str(counts.sum()))
    with c,ui.block("Top approval rates","Present in every observed selection month · m = months"):
        ch.ranking(stats)
    with ui.block("Analytical coverage","All banks in period"):
        ch.donut(active.status.value_counts().reindex(STATUS,fill_value=0),STATUS,ui.fmt(share))


def explorer(app):
    app.header("Bank Explorer","Investigate one institution against its reporting peers.")
    dates,e,panel = app.filters()
    bank = app.select("explore","Search banks",app.names,app.defaults[0])
    one = e[e.bank.eq(bank)]
    if not available(one):
        return
    stats = m.classify(m.profiles(one),m.benchmarks(panel)).iloc[0]
    caption = "Complete panel" if bank in set(panel.bank) else "Partial history · indicative classification"
    ui.title(bank,f"{ui.period(sorted(one.month))} · {stats.group} · {caption}")
    st.caption("Bank context describes aggregate outcomes. Personal readiness uses only your own events.")
    ui.cards(rate_cards(one)+[
        ("Volatility",ui.fmt(stats.sd," pp"),"Population SD","Requires two observed months."),
        ("Peer gap",ui.pp(stats.gap),"Balanced reference","Bank mean less period benchmark in percentage points."),
        ("Eligible months",int(stats.months),f"of {len(dates)} calendar months","Observed months with eligible rates.")])
    table = m.detail(e,bank,dates)
    a,b = st.columns(2)
    with a,ui.block("Approval history"):
        ch.series(table[["approval"]])
    with b,ui.block("Monthly peer comparison","Peers exclude this bank"):
        ch.series(table[["approval","peer"]].rename(columns={"peer":"Other reporters"}))
    a,b = st.columns(2)
    with a,ui.block("Decline trends"):
        ch.series(table[["business","technical"]])
    with b,ui.block("Monthly approval change","Only consecutive months"):
        ch.series(table[["change"]].rename(columns={"change":"Change"})," pp",bars=True)
    with ui.block("Approval heatmap","Lighter gray indicates higher approval · Blank cells are unavailable"):
        ch.heat(table[["approval"]].T.rename(index={"approval":"Approval"}))
    moves = table.change.dropna()
    insights = [f"Highest approval was {ui.fmt(table.approval.max())} in {ui.stamp(table.approval.idxmax())}. Lowest was {ui.fmt(table.approval.min())} in {ui.stamp(table.approval.idxmin())}."]
    for label,direction in [("increase",1),("decrease",-1)]:
        if (moves*direction).gt(0).any():
            t = (moves*direction).idxmax()
            insights.append(f"Largest monthly {label} was {ui.pp(moves[t])} in {ui.stamp(t)}.")
    insights.append(f"Mean gap to other reporters on observed dates was {ui.pp(table.gap.mean())}.")
    ui.note(*insights)
    labels = ["Approval %","Business %","Technical %","Prior %","Change pp","Other banks %","Gap pp"]
    table.columns = labels
    table.index = table.index.strftime("%Y-%m")
    table.index.name = "Month"
    st.dataframe(table.style.format("{:.2f}",na_rep="—").map(
        lambda x:"color:#34D399" if x>0 else "color:#FB7185" if x<0 else "",subset=labels[-3::2]),width="stretch")
    if app.demo:
        ui.download(table,"bank_history")


def compare(app):
    app.header("Compare Banks","Compare two to five institutions over equivalent reporting histories.")
    with st.container(border=True):
        banks = app.select("compare","Select banks",app.names,app.defaults,multi=True,max_selections=5)
        a,b,c = st.columns([1.5,1,.8],vertical_alignment="center")
        with a:
            dates = app.period_filter()
        with b:
            mode = app.select("mode","Comparison basis",["Common months","Individual histories"],"Common months")
        c.button("Reset comparison",on_click=app.reset,args=("compare","mode","period"),icon=":material/restart_alt:")
    if len(banks)<2:
        st.info("Select at least two banks to compare their performance.")
        return
    e = app.e[app.e.month.isin(dates)]
    common = mode=="Common months"
    data,shared = m.comparison(e,banks,common)
    st.caption(f"{len(shared)} matched months · {len(dates)} calendar months · " +
               ("All banks use the same dates." if common else "Each average uses its own available dates. Histories may differ."))
    if data.empty:
        st.info("No comparable observations. Widen the period, change banks or use individual histories.")
        return
    if len(shared)<2:
        st.warning("Fewer than two shared months. A matched volatility comparison is unavailable.")
    ref = m.benchmarks(app.panel[app.panel.month.isin(data.month.unique())])
    stats = m.classify(m.profiles(data),ref).reindex(banks)
    ui.profile_cards(stats)
    st.caption("Peer gaps use the complete balanced reference over included dates. Partial histories are indicative. SD measures consistency only.")
    if len(shared):
        like = m.profiles(data[data.month.isin(shared)]).loc[banks]
        x,y = like.approval.idxmax(),like.approval.idxmin()
        diff = like.approval.max()-like.approval.min()
        ui.note(f"Across {len(shared)} matched months, {x} averaged {diff:.2f} percentage points above {y} in approval." if diff>1e-10 else "Mean approval was equal across common months.")
    wide = data.pivot(index="month",columns="bank",values="approval").reindex(index=dates,columns=banks)
    with ui.block("Approval trend","Gaps preserve the calendar distance between observations"):
        ch.series(wide,height=355)
    a,b = st.columns(2)
    with a,ui.block("Outcome comparison","Unweighted mean percentages"):
        f = go.Figure()
        for i,(name,row) in enumerate(stats.iterrows()):
            f.add_bar(name=name,x=["Approval","Business","Technical"],y=row[m.RATES].tolist(),
                      marker_color=ui.COLORS[i],hovertemplate="%{y:.2f}%")
        f.update_yaxes(ticksuffix="%",rangemode="tozero")
        ch.draw(f,390)
    with b,ui.block("Approval and consistency","Reference lines use balanced peers"):
        ch.scatter(stats,ref,compare=True)
    with ui.block("Approval by month","0–100% · Higher approval appears brighter"):
        ch.heat(wide.T)
    with ui.block("Business versus technical declines","Each point represents one selected institution"):
        f = go.Figure()
        for i,(name,row) in enumerate(stats.iterrows()):
            f.add_scatter(name=name,x=[row.business],y=[row.technical],mode="markers",
                          marker=dict(size=11,color=ui.COLORS[i]),hovertemplate="BD %{x:.2f}%<br>TD %{y:.2f}%")
        f.update_xaxes(title="Business decline",ticksuffix="%")
        f.update_yaxes(title="Technical decline",ticksuffix="%")
        ch.draw(f,350)
    ui.title("Comparison matrix","Highlighted cells show higher approval, lower technical decline and lower volatility on shared dates.")
    matrix = stats[list(m.METRICS)].T
    matrix.index = ["Approval %","Business %","Technical %","Volatility pp","Eligible months","Peer gap pp"]
    def best(row):
        target = row.max() if row.name=="Approval %" else row.min()
        mark = common and row.name in ("Approval %","Technical %","Volatility pp")
        return ["background-color:#363638;color:#FFFFFF" if mark and x==target else "" for x in row]
    st.dataframe(matrix.style.apply(best,axis=1).format("{:.2f}",na_rep="—"),width="stretch")
    if app.demo:
        ui.download(matrix,"bank_comparison")
    with st.container(horizontal=True,vertical_alignment="bottom"):
        focus = st.selectbox("Open bank profile",banks)
        if st.button("Explore individual bank",type="primary"):
            st.session_state.keep_explore=focus
            app.go("explorer")


def radar(app):
    app.header("Performance Radar","Where do comparable banks sit on approval and consistency?","Analytics")
    dates,_,panel = app.filters()
    if not available(panel):
        return
    a,b,c = st.columns([1,1.7,1])
    focus = a.selectbox("Highlight bank",["All banks"]+sorted(panel.bank.unique()),key=app.key("highlight"))
    groups = b.multiselect("Performance groups",m.GROUPS,placeholder="All groups",key=app.key("groups")) or m.GROUPS
    method = c.radio("Peer thresholds",["Mean","Median"],horizontal=True,key=app.key("threshold"))
    ref = m.benchmarks(panel,method)
    stats = m.classify(m.profiles(panel),ref)
    if pd.isna(ref[1]):
        st.info("Select at least two confirmed months to estimate volatility and assign quadrants.")
        return
    counts = stats.group.value_counts()
    st.html('<div class="tiles">'+''.join(f'<div class="kpi"><div class="mini" style="color:{ui.CLASS[g]}">{g}</div><div class="val">{counts.get(g,0)}</div></div>' for g in m.GROUPS)+'</div>')
    with ui.block("Bank performance vs volatility",f"{method} thresholds · {ui.fmt(ref[0])} approval · {ui.fmt(ref[1],' pp')} SD · {len(stats)} banks · {panel.month.nunique()} observed months"):
        if focus!="All banks":
            r = stats.loc[focus]
            st.caption(f"{focus} · {r.group} · {ui.pp(r.gap)} to benchmark" + (" · Hidden by group filter" if r.group not in groups else ""))
        ch.scatter(stats,ref,None if focus=="All banks" else focus,groups)
        st.caption("Counts and thresholds use all comparable peers. Display filters only change the points shown. These exploratory groups are not formal financial risk assessments.")
    with st.expander("Mean versus median sensitivity"):
        check = pd.DataFrame({k:m.classify(stats,m.benchmarks(panel,k)).group for k in ("Mean","Median")})
        changed = check[check.Mean.ne(check.Median)]
        st.write(f"{len(changed)} banks change groups under the alternative thresholds.")
        st.dataframe(changed,width="stretch")
