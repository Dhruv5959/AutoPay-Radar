"""In-memory report builders."""
from datetime import date
import pandas as pd
import streamlit as st
from . import files,business
from .consumer import money


def exports(label,tables):
    with st.container(horizontal=True):
        st.download_button("Excel report",files.workbook(tables),label+".xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",on_click="ignore")
        st.download_button("Summary CSV",files.csv_bytes(tables["Summary"]),label+".csv",on_click="ignore")


def summary(values):
    values={"Generated":date.today().isoformat(),"Mode":"Hypothetical illustration",**values}
    return pd.DataFrame(list(values.items()),columns=["Field","Value"])


def business_report(payload,plans):
    values={**payload["summary"],**payload["goal"],
        "Method":"Expected approvals = attempts × sum of bank share × approval rate.",
        "Limitations":"No guarantee, settlement or unique customer loss can be inferred.",
        "Insights":" ".join(payload["observations"])}
    tables={"Summary":summary(values),"Distribution":payload["table"]}
    for k,label in [("cases","Scenarios"),("trend","Matched monthly mix")]:
        if not payload[k].empty:
            tables[label]=payload[k].reset_index()
    if plans:
        tables["Saved plans"]=business.compare([{"Name":p["name"],**p["summary"]} for p in plans])
    exports("collections",tables)


def personal_report(sim,ledger):
    year,month,_,first=sim["settings"]
    r=sim["result"]
    values={"Source":sim.get("source","Payment simulation"),"Month":f"{year}-{month:02}","Ordering":"Income first" if first else "Automatic payments first",
        "Rule":"Skip unaffordable debits. The buffer funds every debit in sequence.",
        "Readiness %":r["readiness"] if r["payments"] else "Not applicable",
        "Paid":r["paid"],"Scheduled count":r["payments"],"Bounces":r["bounces"]}
    for k in ("opening","closing","minimum","income","scheduled","expenses","buffer","auto_buffer","outstanding","unfunded"):
        values[k.replace("_"," ").title()]=money(r[k])
    tables={"Summary":summary(values)}
    if not ledger.empty:
        tables["Events"]=ledger
    for key,name in [("trial","Due day comparison"),("fee_result","Fee exposure")]:
        if key in st.session_state:
            tables[name]=st.session_state[key]
    st.caption("Excel includes the latest due-day and fee calculations run for this schedule.")
    exports("readiness",tables)


def history_report(totals,ledger,banks,monthly,label,complete,extra=None):
    values={"Mode":label,"Unit":"INR for values, percent for rates. Blank means unavailable.",
            "Rule":"Only success and failure are completed. Pending and unknown outcomes remain open.",
            "Bill success denominator":"All distinct bills in verified histories, including pending and unknown. Inconsistent or incomplete histories suppress bill results.",
            "Recovery":"One final success after failures, counted once per bill. Amounts on successful obligations and outstanding after failure are INR.",
            "Limits":"Failed attempts can repeat. Successful attempts do not guarantee settlement."}
    if totals["Unique obligations"] is None:
        values.pop("Recovery")
        values["Bill results"] = "Unavailable. Review validation and history confirmation."
    amounts={"Pending attempt value","Unknown attempt value","Awaiting verification value",
             "Unexplained difference","Unique bill value","Attempted value","Successful attempt value","Failed attempt value",
             "Successful obligations","Recovered value","Outstanding after failure"}
    values.update({k:(v/100 if k in amounts and v is not None else v) for k,v in totals.items()})
    tables={"Summary":summary(values),"Banks":banks.reset_index(),"Monthly":monthly.reset_index()}
    if extra:
        tables.update(extra)
    if len(ledger):
        detail=ledger.copy()
        detail["Final amount INR"]=pd.to_numeric(detail.pop("Value"))/100
        if totals["Unique obligations"] is None:
            detail=detail.drop(columns=["Recovered", "Final amount INR"]).rename(columns={"Latest":"Last recorded status (unverified)"})
        tables["Obligations"]=detail
    exports("payment_history",tables)
