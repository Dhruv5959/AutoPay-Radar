"""All rates in this interface are percentages on a 0–100 scale."""
import numpy as np
import pandas as pd

RATES = ["approval", "business", "technical"]
GROUPS = ["Strong and Consistent", "Strong but Inconsistent",
          "Consistently Underperforming", "Weak and Inconsistent"]
METRICS = dict(approval="Approval", business="Business decline", technical="Technical decline",
               sd="Volatility", months="Eligible months", gap="Peer gap")


def validate(raw: pd.DataFrame) -> pd.DataFrame:
    """Fail closed on inconsistent eligible keys, outcomes and missing release fields."""
    required = {"month","bank","status","verified","issues","volume","publish",*RATES}
    if raw.empty or not required.issubset(raw.columns):
        raise ValueError("Incomplete release")
    e = eligible(raw)
    rates = e[RATES]
    if (e.empty or raw.month.isna().any() or not raw.month.dt.is_month_start.all()
            or not raw.status.isin(["Eligible","Provisional","Quarantined"]).all()
            or not e.verified.eq(True).all() or e.bank.fillna("").str.strip().eq("").any()
            or e.duplicated(["month","bank"]).any() or rates.isna().any().any()
            or not ((rates >= 0) & (rates <= 100)).all().all()
            or (rates.sum(axis=1).sub(100).abs() > .02 + 1e-10).any()):
        raise ValueError("Release failed validation")
    return raw.sort_values(["month","bank"]).reset_index(drop=True)


def eligible(raw: pd.DataFrame) -> pd.DataFrame:
    return raw.loc[raw.status.eq("Eligible")].copy()


def calendar(raw: pd.DataFrame) -> pd.DatetimeIndex:
    return pd.date_range(raw.month.min(), raw.month.max(), freq="MS")


def balanced(e: pd.DataFrame, dates=None) -> pd.DataFrame:
    """Retain every bank that reports once on every required date."""
    dates = e.month.unique() if dates is None else pd.Index(dates).unique()
    part = e[e.month.isin(dates)]
    return part[part.groupby("bank").month.transform("nunique").eq(len(dates))]


def monthly(e: pd.DataFrame, dates) -> pd.DataFrame:
    return e.groupby("month")[RATES].mean().reindex(dates)


def availability(raw, bank, dates):
    """Classify published labels separately from date-verified analytical identities."""
    labels = raw.get("source_label", raw.bank)
    related = raw.attrs.get("unresolved_labels", {}).get(bank)
    windows = raw.attrs.get("windows", {}).get(bank, ())
    verified = raw.groupby("month").verified.all().to_dict()
    direct_rows = raw[labels.eq(bank)]
    related_dates = set(raw.loc[labels.eq(related), "month"]) if related else set()
    rows = []
    for month in dates:
        key = month.strftime("%Y-%m")
        direct = direct_rows[direct_rows.month.eq(month)]
        if (direct.bank.eq(bank) & direct.status.eq("Eligible")).any():
            result = ("E", "Eligible observation.")
        elif direct.status.eq("Quarantined").any():
            codes = "|".join(direct.issues)
            reason = next((text for code, text in [
                ("CONFLICTING_BANK_MONTH", "Two conflicting source rows. Both were excluded."),
                ("AMBIGUOUS_APPROVAL_RATE", "The approval percentage format was ambiguous."),
                ("OUT_OF_RANGE_BD_RATE", "The business decline rate was outside 0–100%.")
            ] if code in codes), "The observation was excluded during validation.")
            result = ("Q", reason)
        elif direct.status.eq("Provisional").any():
            result = ("P", "The source label was listed. Bank identity could not be verified for this month.")
        elif month in related_dates:
            result = ("U", f"Unverified label “{related}” was listed separately. No identity match assumed.")
        elif not verified.get(month,False) or "source_label" not in raw:
            result = ("U", "Reason unavailable.")
        elif not any(start <= key <= end for start, end in windows):
            result = ("U", "No matching label. The bank identity is unverified for this date.")
        else:
            result = ("A", "The bank was not listed under a verified name in the published monthly Top 50.")
        rows.append(result)
    return pd.DataFrame(rows, index=dates, columns=["code", "reason"])


def profiles(e: pd.DataFrame) -> pd.DataFrame:
    grouped = e.groupby("bank")
    data = grouped[RATES].mean()
    data["months"] = grouped.month.nunique()
    data["sd"] = grouped.approval.std(ddof=0).where(data.months >= 2)
    return data


def benchmarks(panel: pd.DataFrame, method: str = "Mean") -> tuple[float, float]:
    stats = profiles(panel)
    if len(stats) < 2:
        return np.nan, np.nan
    return tuple(stats[["approval", "sd"]].agg(method.lower()))


def classify(stats: pd.DataFrame, ref: tuple) -> pd.DataFrame:
    """High approval includes equality. Low volatility includes equality."""
    out = stats.copy()
    x,y = ref
    out["gap"] = out.approval - x
    strong, stable = out.approval >= x, out.sd <= y
    out["group"] = np.select([strong & stable, strong, stable], GROUPS[:3], default=GROUPS[3])
    out.loc[out.sd.isna() | pd.isna(x) | pd.isna(y), "group"] = "Unavailable"
    return out


def comparison(e: pd.DataFrame, banks: list, common: bool) -> tuple:
    selected = e[e.bank.isin(banks)]
    counts = selected.groupby("month").bank.nunique()
    shared = counts[counts.eq(len(banks))].index
    return (selected[selected.month.isin(shared)] if common else selected), shared


def detail(e: pd.DataFrame, bank: str, dates) -> pd.DataFrame:
    """A shift after reindexing means exactly one calendar month back."""
    one = monthly(e[e.bank.eq(bank)], dates)
    one["previous"] = one.approval.shift()
    one["change"] = one.approval.diff()
    one["peer"] = monthly(e[e.bank.ne(bank)], dates).approval
    one["gap"] = one.approval - one.peer
    return one


def pair(e: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    left, right = [e[e.month.eq(t)].set_index("bank")[RATES] for t in (start,end)]
    left, right = left.align(right, join="inner", axis=0)
    delta = right - left
    return dict(count=len(left), previous=left.approval.mean(), current=right.approval.mean(),
                **delta.mean().to_dict(), up=int((delta.approval > 1e-10).sum()),
                down=int((delta.approval < -1e-10).sum()))


def changes(e: pd.DataFrame, dates) -> pd.DataFrame:
    x = e.pivot(index="month", columns="bank", values="approval").reindex(dates)
    delta = x.diff()
    return pd.DataFrame({"Matched banks":delta.mean(axis=1), "Changing list":x.mean(axis=1).diff(),
                         "Increases":delta.gt(1e-10).sum(axis=1).where(delta.notna().any(axis=1)),
                         "Decreases":delta.lt(-1e-10).sum(axis=1).where(delta.notna().any(axis=1)),
                         "Pairs":delta.count(axis=1)})
