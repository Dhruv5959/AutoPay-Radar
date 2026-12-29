"""Compare two private releases using the same unweighted definitions.

Run python -m src.analysis_06e after the versioned MySQL export.
"""
import numpy as np
import pandas as pd

from .config import RATES
from .phase06e import A, OLD, R, STEM, V
from .mysql_audit import check


def summarize(base):
    folder = base / "data/processed"
    data = pd.read_parquet(folder / (STEM + ".parquet"))
    archive = pd.read_parquet(folder / "fact_execution.parquet")
    eligible = data[data.rate_eligible]
    dates = pd.period_range(data.filename_month.min(), data.filename_month.max(), freq="M")
    series = eligible.pivot(index="filename_month", columns="bank_id", values="approval_rate")
    series = series.reindex(dates.astype(str))
    monthly = series.mean(axis=1) * 100
    panel = series.dropna(how="all").dropna(axis=1)
    check(set(panel.columns) == set(eligible[eligible.in_balanced_cohort].bank_id), "Panel")
    mean = panel.mean() * 100
    risk = panel.std(ddof=0) * 100
    strong, steady = mean >= mean.mean(), risk <= risk.mean()
    latest = series.diff().iloc[-1].dropna() * 100
    original = series.loc["2025-01":"2025-05"].dropna(axis=1)
    may = original.diff().iloc[-1] * 100
    kpis = dict(active=len(data), superseded=archive.validation_status.eq("excluded").sum(),
        collected=len(dates), confirmed=eligible.reporting_month.nunique(), eligible=len(eligible),
        provisional=data.validation_status.eq("provisional").sum(),
        quarantined=data.validation_status.eq("quarantined").sum(),
        eligible_banks=series.shape[1], balanced_banks=panel.shape[1], balanced_rows=panel.size,
        coverage_pct=100*len(eligible)/len(data), volume_eligible=data.volume_eligible.sum(),
        publication_ready=data.publication_ready.sum(), approval_pct=100*eligible.approval_rate.mean(),
        business_pct=100*eligible.bd_rate.mean(), technical_pct=100*eligible.td_rate.mean(),
        pooled_sd_pp=100*eligible.approval_rate.std(ddof=0), peer_approval_pct=mean.mean(),
        mean_bank_sd_pp=risk.mean(), strong_consistent=(strong & steady).sum(),
        strong_inconsistent=(strong & ~steady).sum(), underperforming=(~strong & steady).sum(),
        weak_inconsistent=(~strong & ~steady).sum(), highest_month=monthly.idxmax(),
        highest_pct=monthly.max(), lowest_month=monthly.idxmin(), lowest_pct=monthly.min(),
        latest=monthly.index[-1], latest_pct=monthly.iloc[-1], latest_pairs=len(latest),
        latest_matched_change_pp=latest.mean(), increased=(latest>0).sum(),
        decreased=(latest<0).sum(), unchanged=(latest==0).sum(), may_pairs=len(may),
        may_improved=(may>0).sum(), may_change_pp=may.mean())
    return eligible, kpis


def compare():
    before, old = summarize(OLD)
    after, current = summarize(V)
    added = after[~after.record_id.isin(before.record_id)]
    check(set(before.record_id) <= set(after.record_id), "Lost observation")
    # Decompose the movement into added bank-months and the previous mean.
    shares = pd.DataFrame({"previous_pct": 100*before[list(RATES)].mean(),
                           "additional_pct": 100*added[list(RATES)].mean(),
                           "current_pct": 100*after[list(RATES)].mean()})
    shares["change_pp"] = shares.current_pct - shares.previous_pct
    np.testing.assert_allclose(shares.change_pp,
        (shares.additional_pct - shares.previous_pct) * len(added) / len(after))
    shares.to_csv(R / "rate_bridge.csv", index_label="outcome")
    pd.DataFrame({"06D": old, "06E": current}).to_csv(R / "before_after.csv", index_label="metric")
    stats = pd.read_csv(A / "exploratory/persistence.csv")
    np.testing.assert_allclose([stats["mean"].mean()*100,stats.sd_pp.mean()],
                               [current["peer_approval_pct"],current["mean_bank_sd_pp"]])
    print(shares.to_string())


if __name__ == "__main__":
    compare()
