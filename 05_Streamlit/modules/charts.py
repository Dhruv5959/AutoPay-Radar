"""Plotly primitives. Dates are always positioned on a real monthly axis."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from .ui import WHITE, BLUE, AMBER, GREEN, CORAL, CLASS, COLORS, METRICS, RATES_COLOR

GRID = "#29292B"


def emphasis(values):
    # A single blue bar marks the last available datum in display order.
    valid = [i for i,v in enumerate(values) if pd.notna(v)]
    return [BLUE if valid and i==valid[-1] else "#363638" for i in range(len(values))]


def draw(fig, height=310, *, preview=False, key=None):
    fig.update_traces(selector=dict(type="bar"),marker_line_color="#656568",marker_line_width=.7)
    fig.update_layout(barcornerradius=7)
    fig.update_layout(height=height, margin=dict(t=14,b=8,l=8,r=12,autoexpand=True),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Open Sans, sans-serif",size=12,color="#B5B5B7"),
        hoverlabel=dict(bgcolor="#1D1D1F",font_color="#F8FAFC",font_family="Open Sans",bordercolor="#555557",namelength=-1),
        legend=dict(orientation="h",y=-.27,x=0,yanchor="top",font_size=12),
        template="none",colorway=COLORS)
    fig.update_xaxes(automargin=True,showgrid=False,zeroline=False,tickfont_size=11)
    fig.update_yaxes(automargin=True,gridcolor=GRID,zerolinecolor="#525255",nticks=6)
    st.plotly_chart(fig,theme=None,width="stretch",key=key,config=dict(displaylogo=False,
        displayModeBar=False if preview else "hover",scrollZoom=False,responsive=True,
        modeBarButtonsToRemove=["lasso2d","select2d","autoScale2d"]))


def month_axis(fig, dates, preview=False):
    # A single tick per month also prevents repeated month labels on short selections.
    ticks = dates[::max(1, len(dates)//5)] if preview else dates
    if preview and ticks[-1] != dates[-1]:
        ticks = ticks.union(dates[-1:])
    fig.update_xaxes(type="date", tickmode="array", tickvals=ticks,
                     ticktext=[t.strftime("%b %y") for t in ticks],
                     tickangle=-90 if len(ticks)>12 else -50 if len(ticks)>5 else 0, hoverformat="%B %Y",
                     range=[dates[0]-pd.Timedelta(days=16), dates[-1]+pd.Timedelta(days=16)])


def series(df, unit="%", *, bars=False, colors=None, preview=False, height=310, key=None):
    fig = go.Figure()
    for i,c in enumerate(df.columns):
        color = (colors or {}).get(c,RATES_COLOR.get(c,COLORS[i%5]))
        kw = dict(x=df.index,y=df[c],name=METRICS.get(c,c),
                  hovertemplate="%{y:.2f}"+unit+"<extra></extra>")
        if bars:
            fig.add_bar(**kw,marker_color=emphasis(df[c]) if len(df.columns)==1 else color)
        else:
            present = df[c].notna()
            isolated = present & ~present.shift(fill_value=False) & ~present.shift(-1,fill_value=False)
            fig.add_scatter(**kw,mode="lines+markers",connectgaps=False,
                marker=dict(size=np.where(isolated,9,5),color=color),
                line=dict(color=color,width=2 if preview else 1.8),
                fill="tozeroy" if preview and i==0 else "none",fillcolor="rgba(255,255,255,.08)")
    if preview:
        low,high = df.min().min(), df.max().max()
        fig.update_yaxes(range=[low-3,high+3])
    month_axis(fig,df.index,preview)
    if df.isna().all().all():
        fig.update_yaxes(visible=False)
        fig.add_annotation(x=.5,y=.5,xref="paper",yref="paper",showarrow=False,
                           text="N/A · No consecutive observations" if unit==" pp" or bars else "N/A · No eligible observations")
    fig.update_yaxes(ticksuffix=unit)
    fig.update_layout(hovermode="x unified",showlegend=len(df.columns)>1 and not preview)
    draw(fig,height,preview=preview,key=key)


def ranking(stats, key="approval", n=6):
    if stats.empty:
        st.caption("No bank covers all required months in this selection.")
        return
    v = stats.nlargest(n,key).iloc[::-1]
    fig = go.Figure(go.Bar(x=v[key],y=v.index,orientation="h",marker_color=emphasis(v[key]),
        width=.49,customdata=v.months,text=[f"{a:.2f}% · {int(b)}m" for a,b in zip(v[key],v.months)],
        textposition="outside",cliponaxis=False,textfont_color="#F4F4F5",
        hovertemplate="%{y}<br>%{x:.2f}% · %{customdata} months<extra></extra>"))
    fig.update_xaxes(range=[0,max(.01,v[key].max())*2.20],visible=False)
    fig.update_yaxes(showgrid=False,tickmode="array",tickvals=v.index,
        ticktext=["<br>".join(__import__("textwrap").wrap(x,17)) for x in v.index])
    draw(fig,max(290,len(v)*52))


def donut(counts, colors, center, key=None):
    v = counts[counts.gt(0)]
    if v.empty:
        st.caption("No comparable observations.")
        return
    fig = go.Figure(go.Pie(labels=v.index,values=v,hole=.79,sort=False,textinfo="none",
        marker=dict(colors=[colors[x] for x in v.index],line=dict(width=2,color="#131315")),
        hovertemplate="%{label} · %{value} (%{percent})<extra></extra>"))
    fig.add_annotation(text=center,x=.5,y=.5,font_size=22,font_color=WHITE,showarrow=False)
    fig.update_layout(showlegend=False)
    draw(fig,185,key=key)
    st.html(''.join(f'<div class="row mini"><span><i class="dot" style="background:{colors[k]}"></i>{k}</span><b>{v}</b></div>'
                    for k,v in counts.items()))


def heat(table, *, availability=False, key=None):
    if table.empty:
        st.caption("No observations for this selection.")
        return
    if availability:
        colors = ["#242425","#626266","#CE9F45","#D5D5D6"]
        names = ["Missing","Unresolved","Held","Eligible"]
        hover = np.take(names,table.to_numpy(dtype=int))
        zmin,zmax = 0,3
        st.html(' '.join(f'<span class="mini"><i class="dot" style="background:{c}"></i>{n} </span>'
                         for c,n in zip(colors,names)))
    else:
        colors = ["#414145","#727275","#AEAEAF","#F6F6F6"]
        hover = table.map(lambda a:f"{a:.2f}%" if pd.notna(a) else "N/A").values
        zmin,zmax = 0,100
    fig = go.Figure(go.Heatmap(z=table.values,x=table.columns,y=table.index.astype(str),customdata=hover,
        zmin=zmin,zmax=zmax,colorscale=colors,xgap=3,ygap=3,showscale=False,hoverongaps=False,
        connectgaps=False,zsmooth=False,
        hovertemplate="%{y} · %{x|%b %Y}<br>%{customdata}<extra></extra>"))
    month_axis(fig,table.columns)
    fig.update_yaxes(type="category",autorange="reversed",dtick=1,showgrid=False,
                     tickmode="array",tickvals=table.index.astype(str),
                     ticktext=["<br>".join(__import__("textwrap").wrap(str(x),19)) for x in table.index])
    draw(fig,max(166,105+len(table)*49),key=key)


def scatter(stats, ref, highlight=None, groups=None, *, compare=False):
    x,y = ref
    if stats.sd.dropna().empty or pd.isna(y):
        st.info("Volatility requires at least two eligible months and a comparable peer panel.")
        return
    fig = go.Figure()
    x0,x1 = max(0,min(x,stats.approval.min())-4), min(100,max(x,stats.approval.max())+5)
    y0,y1 = max(0,min(y,stats.sd.min())-.9),max(y,stats.sd.max())+1
    for (name,color),(a,b,c,d) in zip(CLASS.items(),[(x,x1,y0,y),(x,x1,y,y1),(x0,x,y0,y),(x0,x,y,y1)]):
        fig.add_shape(type="rect",x0=a,x1=b,y0=c,y1=d,fillcolor=color,opacity=.022,line_width=0,layer="below")
    fig.add_vline(x=x,line_color="#949498",line_dash="dot",annotation_text=f"{x:.2f}%",annotation_position="top right" if x<(x0+x1)/2 else "top left")
    fig.add_hline(y=y,line_color="#949498",line_dash="dot",annotation_text=f"{y:.2f} pp",annotation_position="top left")
    for i,(bank,r) in enumerate(stats.iterrows()):
        if pd.isna(r.sd) or (groups is not None and r.group not in groups):
            continue
        chosen = bank==highlight
        fig.add_scatter(x=[r.approval],y=[r.sd],mode="markers",name=bank,showlegend=compare,
            marker=dict(size=16 if chosen else 11,color=COLORS[i] if compare else CLASS[r.group],
                        opacity=1 if chosen or not highlight else .43,
                        line=dict(width=3 if chosen else 1,color="#fff" if chosen else "#131315")),
            hovertemplate=(f"<b>{bank}</b><br>{r.group}<br>Approval {r.approval:.2f}% · SD {r.sd:.2f} pp"
                           f"<br>BD {r.business:.2f}% · TD {r.technical:.2f}%<br>{int(r.months)} months<extra></extra>"))
    fig.update_xaxes(range=[x0,x1],title="Average approval",ticksuffix="%")
    fig.update_yaxes(range=[y0,y1],title="Volatility (pp)",showgrid=False)
    draw(fig,390 if compare else 515)
