"""Shared display conventions, accessible symbols, and card layouts."""
from html import escape
from base64 import b64encode
from pathlib import Path
import pandas as pd
import streamlit as st

from .metrics import GROUPS, METRICS

ASSETS = Path(__file__).resolve().parents[1] / "assets"
TEAL, BLUE, AMBER, CORAL, GREEN, ORANGE, CYAN = (
    "#2DD4BF","#659DFF","#FBBF24","#FB7185","#34D399","#FB923C","#38BDF8")
COLORS = [TEAL,BLUE,AMBER,"#C59AFF",CORAL]
CLASS = dict(zip(GROUPS,[GREEN,AMBER,ORANGE,CORAL]))
RATES_COLOR = {"approval":TEAL, "business":BLUE, "technical":AMBER}
PATHS = [
    "M3 20h18M5 16V9h3v7M11 16V4h3v12M17 16v-5h3v5",
    "M3 5l7 8 4-4 7 9m0-6v6h-6",
    "M20 10a8.5 8.5 0 1 1-6-6M16 12a4 4 0 1 1-4-4m0 4 9-9",
    "M12 2 3 6v6q1 7 9 10 8-3 9-10V6ZM8 12l3 3 5-6",
    "M3 20h18M5 17V9m5 8V9m4 8V9m5 8V9M2 7l10-5 10 5Z",
    "M3 18l6-7 4 3 8-10m-6 0h6v6",
    "M3 12h5l3-9 4 18 3-9h3",
]


def svg_image(svg: str) -> str:
    data = b64encode(svg.encode()).decode("ascii")
    return f'<img alt="" src="data:image/svg+xml;base64,{data}">'


def icon(i: int, color: str) -> str:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" stroke="{color}" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="{PATHS[i]}"/></svg>'
    return f'<span class="ico" style="color:{color}">{svg_image(svg)}</span>'


def brand():
    st.html('<div class="brand">'+svg_image((ASSETS/"logo.svg").read_text())+'AutoPay<span>Radar</span></div>')


def fmt(v, unit="%", signed=False) -> str:
    if pd.isna(v):
        return "—"
    return (f"{v:+.2f}" if signed else f"{v:.2f}") + unit


def pp(v):
    return fmt(v," pp",True)


def stamp(t):
    return t.strftime("%b %y")


def period(dates):
    return stamp(dates[0]) + (" – " + stamp(dates[-1]) if len(dates)>1 else "")


def note(*lines):
    st.html('<div class="note">'+"<br>".join(escape(line) for line in lines if line)+'</div>')


def title(label, caption=""):
    st.html(f'<div class="panelhead">{escape(label)}</div><div class="mini">{escape(caption)}</div>')


def block(label, sub=""):
    box = st.container(border=True)
    with box:
        title(label,sub)
    return box


def section(name, tag=""):
    st.html(f'<div class="space sectiontag">{escape(tag)}</div><div class="sectiontitle">{escape(name)}</div>')


def cards(entries: list):
    html = f'<div class="kpis" style="--n:{len(entries)}">'
    for i,(name,value,context,helptext) in enumerate(entries):
        sym = icon([5,1,6,4,3,0][i],COLORS[i%5])
        html += (f'<div class="kpi" tabindex="0" aria-label="{escape(helptext)}">'
                 f'<div class="row">{escape(name)}{sym}</div><div class="val">{escape(str(value))}</div>'
                 f'<div class="mini">{escape(context)}</div></div>')
    st.html(html+'</div>')


def profile_cards(stats):
    html = f'<div class="banks" style="--n:{len(stats)}">'
    for i,(name,row) in enumerate(stats.iterrows()):
        group = row["group"] if pd.notna(row["group"]) else "Unavailable"
        html += (f'<div class="bank" style="--c:{COLORS[i]}"><div class="name">{escape(name)}</div>'
                 f'<div class="mini">Approval rate</div><div class="val">{fmt(row.approval)}</div>')
        for key in ("business","technical","sd","months","gap"):
            v = row[key]
            text = {"gap":pp(v),"months":str(int(v)) if pd.notna(v) else "0","sd":fmt(v," pp")}.get(key,fmt(v))
            html += f'<div class="row">{METRICS[key]}<b>{text}</b></div>'
        html += f'<div class="group" style="color:{CLASS.get(group,"#9fb4ce")}">{group}</div></div>'
    st.html(html+'</div>')


def workflow():
    steps = ["Source data","Python & Pandas","Data validation","MySQL","Exploratory analysis","Power BI","Streamlit"]
    st.html('<div class="flow">'+' → '.join(f'<b>{s}</b>' for s in steps)+'</div>')


def stack():
    tech = "Python Pandas NumPy MySQL Excel Matplotlib Seaborn Power_BI Plotly Streamlit"
    st.html('<div class="stack">'+''.join(f'<span>{t.replace("_"," ")}</span>' for t in tech.split())+'</div>')


def download(table, name):
    st.download_button("Download CSV",table.to_csv(index=True, float_format="%.4f").encode("utf-8-sig"),
                       name+".csv",mime="text/csv",icon=":material/download:",on_click="ignore")
