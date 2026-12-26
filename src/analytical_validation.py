"""Independent Pandas calculations on the Parquet release, keyed to SQL outputs."""

import numpy as np
import pandas as pd

from .business_analysis import KEY, MONTH, RATES, catalog
from .mysql_audit import check

BANK = "bank_id"
STATUS = "validation_status"
FLAG = "in_balanced_cohort"


def ratio(numerator, denominator):
    return numerator / denominator.replace(0, np.nan)


def windows(eligible: pd.DataFrame) -> tuple:
    """Expand each bank to calendar months first. Never shift across missing months."""
    frames, pairs, runs = [], [], []
    for bank, part in eligible.groupby(BANK):
        dates = pd.date_range(part[MONTH].min(), part[MONTH].max(), freq="MS", name=MONTH)
        d = part.set_index(MONTH).reindex(dates)
        valid = d[BANK].notna()
        rates = d[RATES]
        means = rates.rolling(3, min_periods=3).mean()
        means.columns = ["approval_3m", "bd_3m", "td_3m"]
        means["complete"] = means.approval_3m.notna()
        means["rolling_change_pp"] = means.approval_3m.diff() * 100
        means[BANK] = bank
        means["bank_name"] = d.bank_name
        frames.append(means[valid].reset_index())
        prev = rates.shift()
        diff = rates.diff()
        pair = d[[BANK, "bank_name", *RATES, FLAG]].copy()
        pair["prior_month"] = dates - pd.offsets.MonthBegin()
        for field, name in zip(RATES, ["approval", "bd", "td"]):
            pair["prior_" + name] = prev[field]
            pair[name + "_pp"] = (diff[field] * 100).round(10)
            pair["relative_" + name] = ratio(diff[field], prev[field])
        pairs.append(pair[pair.approval_pp.notna()].reset_index())
        triple = d[[BANK, "bank_name", "approval_rate"]].copy()
        triple["first_month"] = dates - pd.offsets.MonthBegin(2)
        triple["first_rate"] = rates.approval_rate.shift(2)
        triple["middle_rate"] = rates.approval_rate.shift()
        change = diff.approval_rate
        triple["direction"] = np.select(
            [(change > 0) & (change.shift() > 0), (change < 0) & (change.shift() < 0)],
            ["up", "down"],
            default="mixed_or_flat",
        )
        runs.append(triple[means.complete].reset_index())
    matched = pd.concat(pairs, ignore_index=True)
    by_month = matched.groupby(MONTH).approval_pp
    matched["matched_banks"] = by_month.transform("size")
    matched["improvement_rank"] = by_month.rank(method="min", ascending=False).where(
        matched.approval_pp > 0
    )
    matched["deterioration_rank"] = by_month.rank(method="min").where(matched.approval_pp < 0)
    return matched, pd.concat(runs, ignore_index=True), pd.concat(frames, ignore_index=True)


def compare(left: pd.DataFrame, right: pd.DataFrame, keys: list) -> dict:
    """Verify full output keys, values and null positions at original precision."""
    check(set(left) == set(right), f"Column mismatch {set(left)^set(right)}")
    if keys:
        left = left.set_index(keys, verify_integrity=True).sort_index()
        right = right.set_index(keys, verify_integrity=True).sort_index()
    check(left.index.equals(right.index), "Key mismatch")
    worst = 0.0
    for field in left:
        a, b = left[field], right[field]
        check(a.isna().equals(b.isna()), f"Unknown values differ in {field}")
        a, b = a.dropna(), b.dropna()
        if a.empty:
            continue
        if a.dtype.kind in "buif":
            err = float(np.max(np.abs(a.to_numpy(float) - b.to_numpy(float))))
            check(err <= 1e-9, f"{field} absolute error {err}")
            worst = max(err, worst)
        else:
            check(a.tolist() == b.tolist(), f"{field} mismatch")
    return dict(rows=len(left), fields=len(left.columns) + len(keys), max_error=worst, passed=True)


def validate(master: pd.DataFrame, results: dict, *, expanded=False) -> dict:
    """Compute expected values without reading any SQL aggregates."""
    summary = {}

    def verify(key, expected, keys=()):
        try:
            summary[key] = compare(expected, results[key], list(keys))
        except Exception as exc:
            raise ValueError(f"{key} reconciliation failed: {exc}") from exc

    m = master.copy()
    m[MONTH] = pd.to_datetime(m[MONTH])
    e = m[m.validation_status.eq("validated")].copy()
    check(not e.duplicated(KEY).any() and set(e.record_id) == set(m.loc[m.is_rate_eligible, "record_id"]),
          "Duplicate or missing eligible rows")
    if not expanded:
        check(len(e) == 229, "Historical eligible rows changed")
    check(
        not m.validation_status.eq("excluded").any() and m.record_id.is_unique, "Active ID failure"
    )
    n = e.groupby(BANK)[MONTH].nunique()
    panel = e[e[BANK].isin(n[n == e[MONTH].nunique()].index)]
    check(set(panel.record_id) == set(m[m[FLAG]].record_id), "Panel mismatch")
    original = e[e[MONTH].between("2025-01-01", "2025-05-01")]
    historical = original[original.groupby(BANK)[MONTH].transform("nunique").eq(5)]
    check(len(historical) == 195, "Historical panel mismatch")
    all_months = e.groupby(MONTH)
    fixed = panel.groupby(MONTH)
    verify(
        "Q01",
        pd.DataFrame(
            [
                dict(
                    active_rows=len(m),
                    bank_keys=m.bank_id.nunique(),
                    file_months=m.filename_month.nunique(),
                    confirmed_months=m.reporting_month.nunique(),
                    eligible_banks=len(n),
                    eligible_rows=len(e),
                    usable_share=len(e) / len(m),
                    unresolved_rows=m.reporting_month.isna().sum(),
                )
            ]
        ),
    )
    coverage = (
        m.assign(prov=m[STATUS].eq("provisional"), held=m[STATUS].eq("quarantined"))
        .groupby("filename_month")
        .agg(
            active_rows=(BANK, "size"),
            confirmed_rows=(MONTH, "count"),
            rate_eligible_rows=("is_rate_eligible", "sum"),
            balanced_rows=(FLAG, "sum"),
            provisional_rows=("prov", "sum"),
            quarantined_rows=("held", "sum"),
            volume_eligible_rows=("volume_eligible", "sum"),
        )
    )
    coverage["unresolved_rows"] = coverage.active_rows - coverage.confirmed_rows
    files = m.groupby("filename_month")
    coverage["active_sources"] = files.source_hash.nunique()
    coverage["replacement_rows"] = m.version.eq("replacement").groupby(m.filename_month).sum()
    coverage["heading_matches"] = m.heading_month.eq(m.filename_month).groupby(m.filename_month).sum()
    coverage["usable_share"] = coverage.rate_eligible_rows / coverage.active_rows
    verify("Q02", coverage.reset_index(), ["filename_month"])
    counts = m.groupby(STATUS).agg(records=(BANK, "size"), confirmed_rows=(MONTH, "count"))
    counts["record_share"] = counts.records / len(m)
    verify("Q03", counts.reset_index(), [STATUS])
    issues = m.loc[~m.is_rate_eligible, [STATUS, "quality_issue_codes"]].copy()
    issues["issue_code"] = issues.quality_issue_codes.str.split("|", regex=False)
    verify(
        "Q04",
        issues.explode("issue_code")
        .groupby([STATUS, "issue_code"])
        .size()
        .reset_index(name="affected_rows"),
        [STATUS, "issue_code"],
    )
    grid = e[[BANK, "bank_name"]].drop_duplicates().merge(e[[MONTH]].drop_duplicates(), how="cross")
    grid["present"] = pd.MultiIndex.from_frame(grid[KEY]).isin(pd.MultiIndex.from_frame(e[KEY]))
    grid["eligible_months"] = grid.bank_id.map(n)
    verify("Q05", grid, KEY)
    periods = pd.DataFrame({"banks": all_months.size(), "cohort_banks": fixed.size()}).reset_index()
    periods["prior_date"] = periods[MONTH].shift()
    periods["next_date"] = periods[MONTH].shift(-1)
    periods["has_prior_month"] = periods[MONTH].eq(periods.prior_date + pd.offsets.MonthBegin())
    periods["prior_date"] = periods.prior_date.where(periods.has_prior_month)
    periods["next_date"] = periods.next_date.where(periods.next_date.eq(periods[MONTH] + pd.offsets.MonthBegin()))
    verify("Q06", periods, [MONTH])
    kpi = all_months.agg(
        banks=(BANK, "size"),
        mean_approval=("approval_rate", "mean"),
        median_approval=("approval_rate", "median"),
        min_approval=("approval_rate", "min"),
        max_approval=("approval_rate", "max"),
        mean_bd=("bd_rate", "mean"),
        mean_td=("td_rate", "mean"),
    )
    verify("Q07", kpi.reset_index(), [MONTH])
    error = e[RATES].sum(axis=1).sub(1).abs() * 100
    verify(
        "Q08",
        error.groupby(e[MONTH])
        .agg(observations="size", max_error_pp="max", failures=lambda s: s.gt(0.0200000001).sum())
        .reset_index(),
        [MONTH],
    )
    ranks = e[[*KEY, "bank_name", *RATES]].copy()
    ranks["banks"] = all_months.bank_id.transform("size")
    ranks["peer_mean"] = ratio(
        all_months.approval_rate.transform("sum") - e.approval_rate, ranks.banks - 1
    )
    ranks["balanced_mean"] = e[MONTH].map(fixed.approval_rate.mean())
    ranks["peer_gap_pp"] = 100 * (e.approval_rate - ranks.peer_mean)
    ranks["cohort_gap_pp"] = 100 * (e.approval_rate - ranks.balanced_mean)
    ranks["approval_rank"] = all_months.approval_rate.rank(ascending=False, method="min")
    ranks["low_approval_rank"] = all_months.approval_rate.rank(method="min")
    for name in ["td", "bd"]:
        ranks[name + "_rank"] = all_months[name + "_rate"].rank(ascending=False, method="dense")
    verify("Q09", ranks, KEY)
    matched, runs, rolling = windows(e)
    verify("Q10", matched, KEY)
    verify("Q11", runs, KEY)
    may = matched[matched.bank_id.isin(historical.bank_id) & matched[MONTH].eq("2025-05-01")]
    delta = may.approval_pp
    verify(
        "Q12",
        pd.DataFrame(
            [
                dict(
                    pairs=len(delta),
                    april_mean=may.prior_approval.mean(),
                    may_mean=may.approval_rate.mean(),
                    mean_pp=delta.mean(),
                    min_pp=delta.min(),
                    max_pp=delta.max(),
                    sd_pp=delta.std(ddof=0),
                    increases=delta.gt(0).sum(),
                    median_pp=delta.median(),
                    mean_bd_pp=may.bd_pp.mean(),
                    mean_td_pp=may.td_pp.mean(),
                    bd_down=may.bd_pp.lt(0).sum(),
                    td_down=may.td_pp.lt(0).sum(),
                )
            ]
        ),
    )
    dist = delta.round(2).value_counts().rename_axis("change_pp").reset_index(name="banks")
    dist["pair_share"] = dist.banks / len(delta)
    verify("Q13", dist, ["change_pp"])
    if expanded:
        later = e[e[MONTH].gt("2025-05-01") & e.bank_id.isin(may.bank_id)].copy()
        later["above"] = later.approval_rate.gt(later.bank_id.map(may.set_index(BANK).prior_approval))
        follow = later.groupby(MONTH).agg(matched_banks=(BANK, "size"), above_april=("above", "sum"))
        verify("Q14", follow.rename_axis("follow_up").reset_index(), ["follow_up"])
    else:
        check(e[MONTH].max() == pd.Timestamp("2025-05-01"), "Reassess follow-up evidence")
        verify("Q14", pd.DataFrame([dict(follow_up=None, matched_banks=0, above_april=None)]))
    stats = (
        panel.groupby([BANK, "bank_name"])
        .agg(
            start_month=(MONTH, "min"),
            end_month=(MONTH, "max"),
            observations=(MONTH, "size"),
            mean_approval=("approval_rate", "mean"),
            sd_approval=("approval_rate", lambda x: x.std(ddof=0)),
            approval_range=("approval_rate", lambda x: x.max() - x.min()),
        )
        .reset_index()
    )
    stats["adjusted_score"] = stats.mean_approval - stats.sd_approval
    stats["stability_rank"] = stats.sd_approval.rank(method="min")
    stats["mean_rank"] = stats.mean_approval.rank(method="min", ascending=False)
    stats["adjusted_rank"] = stats.adjusted_score.rank(method="min", ascending=False)
    verify("Q15", stats, [BANK])
    verify("Q16", rolling, KEY)
    composition = e[[*KEY, "bank_name", "bd_rate", "td_rate"]].copy()
    for field in ["bd", "td"]:
        composition[field + "_share"] = ratio(e[field + "_rate"], e.bd_rate + e.td_rate)
    composition["banks"] = ranks.banks
    composition["mean_td"] = all_months.td_rate.transform("mean")
    composition["above_mean_td"] = e.td_rate > composition.mean_td
    verify("Q17", composition, KEY)
    mix = (
        composition[e[FLAG]]
        .groupby(MONTH)
        .agg(
            contributing=("td_share", "count"),
            bd_share=("bd_share", "mean"),
            td_share=("td_share", "mean"),
        )
    )
    mix["td_mix_change_pp"] = mix.td_share.diff().where(periods.set_index(MONTH).has_prior_month) * 100
    verify("Q18", mix.reset_index(), [MONTH])
    corr = pd.DataFrame({"banks": fixed.size()})
    for field in ["bd", "td"]:
        corr["corr_" + field] = fixed.apply(
            lambda x: x.approval_rate.corr(x[field + "_rate"]), include_groups=False
        )
    verify("Q19", corr.reset_index(), [MONTH])
    cohort = pd.DataFrame(
        dict(
            banks=all_months.size(),
            cohort_banks=fixed.size(),
            all_mean=kpi.mean_approval,
            cohort_mean=fixed.approval_rate.mean(),
            cohort_bd=fixed.bd_rate.mean(),
            cohort_td=fixed.td_rate.mean(),
        )
    )
    cohort["gap_pp"] = (cohort.all_mean - cohort.cohort_mean) * 100
    verify("Q20", cohort.reset_index(), [MONTH])
    movement = matched.groupby(MONTH).agg(
        matched_banks=(BANK, "size"),
        prior_matched=("prior_approval", "mean"),
        current_matched=("approval_rate", "mean"),
        matched_pp=("approval_pp", "mean"),
    )
    # Reindex to the full calendar before any group-level shift.
    cohort = cohort.reindex(pd.date_range(cohort.index.min(), cohort.index.max(), freq="MS"))
    movement["balanced_pp"] = cohort.cohort_mean.diff() * 100
    movement["exits"] = cohort.banks.shift() - movement.matched_banks
    movement["entries"] = cohort.banks - movement.matched_banks
    movement["changing_pp"] = cohort.all_mean.diff() * 100
    movement["selection_gap_pp"] = movement.changing_pp - movement.matched_pp
    verify("Q21", movement.reset_index(), [MONTH])
    verify(
        "Q22",
        pd.DataFrame(
            [
                dict(
                    active_rows=len(m),
                    volume_rows=m.volume_eligible.sum(),
                    unknown_units=m.volume_unit.eq("unknown").sum(),
                    estimates=m.total_attempts_est.count(),
                    cleared_rows=m.publication_ready.sum(),
                )
            ]
        ),
    )
    check(list(summary) == list(catalog()), "Incomplete cross-check")
    compare(e[[*KEY, "record_id", "bank_name", *RATES, FLAG]], results["eligible"], KEY)
    return summary
