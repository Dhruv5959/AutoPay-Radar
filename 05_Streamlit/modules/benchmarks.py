"""Matched portfolio distributions. Only eligible dates enter percentiles."""
import numpy as np
import pandas as pd
import streamlit as st
from .business import distribution


def tier(months):
    return "Standard" if months>=12 else "Limited" if months>=6 else "Unavailable"


def benchmark(e,names,dates):
    rows=e[e.bank.isin(names)&e.month.isin(dates)]
    values=rows.pivot(index="month",columns="bank",values="approval").reindex(index=dates,columns=names)
    summary=pd.DataFrame({"Mean %":values.mean(),"Median %":values.median(),"Min %":values.min(),
        "Max %":values.max(),"Volatility pp":values.std(ddof=0).where(values.count()>1),
        "IQR pp":values.quantile(.75)-values.quantile(.25),"Eligible":values.count(),
        "Missing":values.isna().sum(),"Latest":[values[k].last_valid_index() for k in names],
        "Business %":rows.groupby("bank").business.mean().reindex(names),
        "Technical %":rows.groupby("bank").technical.mean().reindex(names)})
    summary["Scenario access"]=summary.Eligible.map(tier)
    return values,summary


def portfolio(values,weights):
    active=[i for i,w in enumerate(weights) if w]
    matched=values.iloc[:,active].dropna()
    if len(matched)<6:
        raise ValueError("Fewer than six shared months. Choose a wider period or enter custom rates.")
    series=matched.dot([float(weights[i]) for i in active])
    cutoffs=np.percentile(series,[25,50,75],method="linear")
    # Interpolate the rows bracketing the portfolio median, preserving the joint mix.
    order=series.sort_values(kind="stable").index
    mid=matched.loc[order[(len(order)-1)//2:len(order)//2+1]].mean()
    return series,cutoffs,mid


def historical_inputs(app,rows,n,exact,dates):
    names=[r["Bank"] for r in rows]
    values,info=benchmark(app.e,names,dates)
    st.dataframe(info, placeholder="—", width="stretch")
    st.caption("Volatility is the population standard deviation. IQR is the middle half of approval rates, measured in percentage points.")
    st.caption("Standard · 12+ months. Limited · 6–11. Below six · custom rates only. Volume units are unverified. No minimum-volume screen is available.")
    with st.expander("Eligible dates by bank"):
        for bank in names:
            st.text(bank+" · "+", ".join(values[bank].dropna().index.strftime("%b %Y")))
    weights=distribution(rows,n,exact)
    if not all(weights):
        raise ValueError("Remove zero-share banks from the historical mix.")
    series,bounds,mid=portfolio(values,weights)
    if len(series)<12:
        st.warning("Limited matched history. Treat these scenarios as exploratory.")
    incomplete=int(info.Missing.gt(0).sum())
    st.caption(f"{len(series)} shared months · {incomplete} banks with gaps. Percentiles use linear interpolation over the monthly portfolio. Bank contributions use the middle portfolio month or the average of its two middle months.")
    for row in rows:
        row["Approval %"]=mid[row["Bank"]]
    trend=series.reindex(dates).to_frame("Portfolio approval")
    return rows,bounds,f"{len(series)}/{len(dates)} months ({100*len(series)/len(dates):.2f}%)",trend
