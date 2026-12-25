"""Independent checks against Dhruv's provisional October spreadsheet figures."""
import numpy as np
import pandas as pd

from .banks import lookup

BENCHMARKS = [
    ("mean_approval", 20.74, "", "Equal weight per listed row"),
    ("weighted_approval", 22.42, "", "Stored volumes as weights. Assumes one positive common unit scale."),
    ("highest_approval", 45.08, "ICICI Bank", "Maximum approval and bank label"),
    ("lowest_approval", 3.17, "NSDL Payments Bank", "Minimum approval and bank label"),
    ("median_approval", 20.55, "", "Middle of sorted approval rates"),
    ("highest_td", 3.43, "Maharashtra Gramin Bank", "Maximum technical decline and bank label"),
    ("mean_td", 0.86, "", "Equal weight per listed row"),
]


def weighted(values, weights):
    if (not np.isfinite(weights).all() or not np.isfinite(values).all()
            or (weights < 0).any() or weights.sum() <= 0):
        return np.nan
    return np.dot(values, weights) / weights.sum()


def verified_weighted_approval(frame):
    """Combine only eligible, unique rows after conversion to the same attempt scale."""
    if (frame.empty or not frame.volume_eligible.all() or frame.reporting_month.isna().any()
            or frame.duplicated(["bank_id", "reporting_month"]).any()
            or frame.volume_unit.eq("unknown").any() or frame.total_attempts_est.isna().any()):
        raise ValueError("Incompatible or unverified volume inputs")
    return weighted(frame.approval_rate.to_numpy(), frame.total_attempts_est.to_numpy())


def reconcile(frame):
    oct_data = frame.loc[frame.filename_month.eq("2026-10")]
    if "validation_status" in oct_data:
        oct_data = oct_data[~oct_data.validation_status.eq("excluded")]
    usable = (len(oct_data) == 50 and oct_data.heading_month.eq("2026-10").all()
              and oct_data.structural_valid.all() and oct_data.numeric_valid.all()
              and not oct_data.bank_id.duplicated().any() and oct_data.source_path.nunique() == 1
              and not oct_data.validation_status.eq("quarantined").any())
    values, banks = {}, {}
    if usable:
        a, t = oct_data.approval_rate, oct_data.td_rate
        if oct_data.volume_eligible.all():
            approval = verified_weighted_approval(oct_data)
        elif oct_data.volume_unit.eq("unknown").all():
            approval = weighted(a.to_numpy(), oct_data.total_volume.to_numpy())
        else:
            approval = np.nan
        values = dict(mean_approval=a.mean(), median_approval=a.median(), mean_td=t.mean(),
                      highest_approval=a.max(), lowest_approval=a.min(), highest_td=t.max(),
                      weighted_approval=approval)
        for name, series in [("highest_approval", a), ("lowest_approval", a), ("highest_td", t)]:
            banks[name] = " | ".join(sorted(oct_data.loc[series.eq(values[name]), "bank_name_raw"]))
    rows = []
    for metric, expected, expected_bank, explanation in BENCHMARKS:
        actual = values.get(metric, np.nan) * 100
        diff = actual - expected
        bank = banks.get(metric, "")
        passed = abs(diff) <= .01 + 1e-12 and lookup(bank) == lookup(expected_bank)
        if not usable:
            explanation = "Requires one consistent, complete October table of 50 distinct, numeric rows"
        elif not np.isfinite(actual):
            explanation = "Cannot calculate with mixed eligibility, missing weights or zero total weight"
        elif passed:
            explanation = explanation.rstrip(".") + ". Within 0.01 percentage points."
        else:
            explanation += " Check source precision, ties and bank label."
        required = "volume_eligible" if metric == "weighted_approval" else "rate_eligible"
        scope = "verified" if usable and oct_data[required].all() else "provisional"
        rows.append(("2026-10", metric, expected, actual, round(diff, 10) or 0.0, expected_bank, bank,
                     "pass" if passed else "review", scope, explanation))
    return pd.DataFrame(rows, columns=["period", "metric", "expected_pct", "calculated_pct",
                                      "difference_pp", "expected_bank", "calculated_bank",
                                      "status", "scope", "explanation"])
