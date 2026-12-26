"""Check one AutoPay master release against the supplied Excel files and DuckDB.

The Parquet master is the only import source. Other files provide independent
checks and never contribute rows or replace values in the load.
"""

from datetime import date, datetime
from hashlib import sha256
import math

import duckdb
import numpy as np
import openpyxl
import pandas as pd

from .config import PERIODS, RATES, BASELINE as ROOT
from .facts import FACT_SCHEMA
from .master import DEFINITIONS, STEM

BASE = ROOT / "data/processed" / STEM
BOOK = ROOT / "excel" / (STEM + ".xlsx")
SUPPLIED = ROOT / "excel/Master Dataset 25-26.xlsx"
DUCKDB = ROOT / "data/processed/autopay.duckdb"
OMITTED = {
    "record_id",
    "reporting_month",
    "source_file",
    "source_hash",
    "source_path",
    "source_row",
    "source_sheet",
    "superseded_by_hash",
    "total_attempts_est",
}


def check(valid, message):
    if not valid:
        raise ValueError(message)


def compare_rows(expected, actual, label):
    """Compare by stable ID with exact null positions and tightly bounded float error."""
    check(
        actual.columns.is_unique and set(expected.columns) == set(actual.columns),
        f"{label} field mismatch",
    )
    left = expected.set_index("record_id", verify_integrity=True).sort_index()
    right = actual.set_index("record_id", verify_integrity=True).sort_index()
    check(left.index.equals(right.index), f"{label} ID mismatch")
    for col in left:
        a, b = left[col], right[col]
        check(a.isna().equals(b.isna()), f"{label} null positions differ in {col}")
        keep = a.notna()
        if a.dtype.kind == "f":
            ok = np.allclose(a[keep].astype(float), b[keep].astype(float), rtol=0, atol=1e-12)
        elif col == "reporting_month":
            ok = pd.to_datetime(a).equals(pd.to_datetime(b))
        else:
            ok = a[keep].tolist() == b[keep].tolist()
        check(ok, f"{label} values differ in {col}")


def verify_supplied(master, path=SUPPLIED):
    """Check the narrower workbook in source order because it lacks record IDs."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        rows = book.active.values
        headers = next(rows)
        check(
            len(set(headers)) == len(headers) and set(headers) == set(master) - OMITTED,
            "Unexpected fields in the supplied workbook",
        )
        expected = master[list(headers)].itertuples(index=False, name=None)
        populated = (row for row in rows if any(x is not None for x in row))
        count = 0
        for count, (row, source) in enumerate(zip(populated, expected, strict=True), 1):
            for field, actual, value in zip(headers, row, source, strict=True):
                if isinstance(actual, (date, datetime)) and field in {
                    "filename_month",
                    "heading_month",
                }:
                    actual = actual.strftime("%Y-%m")
                # Excel stores the supplied raw percentages as numbers. Interpret the
                # display scale only for comparison. Never change the ETL raw strings.
                if field in ("approval_rate_raw", "bd_rate_raw", "td_rate_raw", "total_volume_raw"):
                    value = float(value[:-1]) / 100 if value.endswith("%") else float(value)
                if pd.isna(value):
                    match = actual is None
                elif isinstance(value, float):
                    match = isinstance(actual, (float, int)) and math.isclose(
                        actual, value, rel_tol=0, abs_tol=1e-12
                    )
                else:
                    match = actual == value
                check(match, f"Supplied workbook differs at data row {count}, field {field}")
        return {"rows": count, "columns": len(headers), "shared_cells": count * len(headers)}
    finally:
        book.close()


def verify_baseline(frame):
    """Fail before writing if the release or eligibility assumptions have changed."""
    check(
        list(frame.columns) == list(DEFINITIONS) and frame.shape == (1100, 40),
        "Unexpected master layout",
    )
    check(
        frame.record_id.notna().all() and frame.record_id.is_unique, "Missing or repeated record ID"
    )
    check(
        frame.groupby("filename_month").size().to_dict() == dict.fromkeys(PERIODS, 50),
        "Unexpected filename coverage",
    )
    counts = frame.validation_status.value_counts().to_dict()
    check(
        counts == {"validated": 229, "provisional": 517, "quarantined": 354},
        "Status counts changed",
    )
    for field in ("is_rate_eligible", "is_analytics_eligible", "rate_eligible"):
        check(frame[field].equals(frame.validation_status.eq("validated")), "Eligibility mismatch")
    dates = pd.to_datetime(frame.reporting_month)
    check(
        dates.notna().equals(frame.source_verified) and dates.notna().sum() == 250,
        "Invalid reporting dates",
    )
    verified = frame.source_verified
    check(
        frame.date_status.eq("confirmed").equals(verified)
        and dates[verified].dt.strftime("%Y-%m").equals(frame.loc[verified, "filename_month"])
        and frame.loc[verified, "heading_month"].equals(frame.loc[verified, "filename_month"]),
        "Verified dates disagree with the source",
    )
    check(
        dates.dt.year.astype("Int64").equals(frame.reporting_year)
        and dates.dt.month.astype("Int64").equals(frame.reporting_month_number),
        "Derived calendar fields disagree",
    )
    check(
        frame.volume_unit.eq("unknown").all()
        and frame.total_attempts_est.isna().all()
        and not frame.volume_eligible.any()
        and not frame.publication_ready.any(),
        "Review changed volume or reuse assumptions",
    )
    check(
        frame.bank_id.nunique() == 68 and frame.groupby("bank_id").bank_name.nunique().eq(1).all(),
        "Unexpected bank keys or conflicting dimension names",
    )
    eligible = frame[frame.is_rate_eligible]
    check(
        not eligible.duplicated(["bank_id", "reporting_month"]).any()
        and eligible[["numeric_valid", "identity_valid", "source_verified", "structural_valid"]]
        .all()
        .all(),
        "Unverified or duplicated eligible record",
    )
    check(
        sorted(eligible.reporting_month.unique()) == [date(2025, m, 1) for m in range(1, 6)],
        "Unexpected verified periods",
    )
    by_bank = eligible.groupby("bank_id").reporting_month.nunique()
    cohort = by_bank[by_bank.eq(5)].index
    check(
        len(cohort) == 39
        and (frame.is_rate_eligible & frame.bank_id.isin(cohort)).equals(frame.in_balanced_cohort),
        "Balanced cohort mismatch",
    )
    return counts


def read_master():
    """Verify Excel, CSV and DuckDB independently before allowing a database write."""
    master = pd.read_parquet(BASE.with_suffix(".parquet"))
    counts = verify_baseline(master)
    supplied = verify_supplied(master)
    csv = pd.read_csv(BASE.with_suffix(".csv"), dtype=str, keep_default_na=False)
    check(csv.equals(master.astype("string").fillna("").astype(str)), "CSV does not match master")
    book = openpyxl.load_workbook(BOOK, read_only=True, data_only=True)
    try:

        def sheet(name):
            rows = book[name].values
            return pd.DataFrame(rows, columns=next(rows))

        active, archive = sheet("Master_Data"), sheet("Superseded_Archive")
        active["superseded_by_hash"] = active.superseded_by_hash.fillna("")
        compare_rows(master, active, "Excel master")
        check(
            len(archive) == 50
            and archive.validation_status.eq("excluded").all()
            and archive.record_id.is_unique
            and not set(master.record_id).intersection(archive.record_id),
            "Archive overlaps active records",
        )
    finally:
        book.close()
    with duckdb.connect(str(DUCKDB), read_only=True) as duck:
        result = duck.execute("SELECT * FROM fact_execution WHERE validation_status <> 'excluded'")
        shared = [c[0] for c in result.description]
        check(set(shared) == set(FACT_SCHEMA.names), "DuckDB fact fields changed")
        reference = pd.DataFrame(result.fetchall(), columns=shared)
        compare_rows(master[shared], reference, "DuckDB active")
        retired = duck.execute("SELECT record_id FROM excluded_execution").fetchall()
        check(
            len(retired) == len(archive) and {r[0] for r in retired} == set(archive.record_id),
            "DuckDB archive mismatch",
        )
        confirmed = duck.execute("SELECT record_id FROM validated_execution").fetchall()
        check(
            {r[0] for r in confirmed} == set(master.loc[master.is_rate_eligible, "record_id"]),
            "DuckDB eligible ID mismatch",
        )
    checks = dict(
        active=len(master),
        fields=len(master.columns),
        status=counts,
        archive=len(archive),
        supplied=supplied,
        duckdb_shared_fields=len(shared),
        input_hashes={
            p.name: sha256(p.read_bytes()).hexdigest()
            for p in (SUPPLIED, BOOK, BASE.with_suffix(".parquet"), BASE.with_suffix(".csv"))
        },
    )
    return master, checks


def may_review(frame):
    """Compare paired bank observations across adjacent months, in percentage points."""
    panel = frame[frame.in_balanced_cohort].copy()
    check(len(panel) == 195 and panel.is_rate_eligible.all(), "Incomplete panel")
    panel["period"] = pd.to_datetime(panel.reporting_month).dt.strftime("%Y-%m")
    april = panel[panel.period.eq("2025-04")].set_index("bank_id")
    may = panel[panel.period.eq("2025-05")].set_index("bank_id")
    check(
        april.index.is_unique
        and may.index.is_unique
        and set(april.index) == set(may.index)
        and len(april) == 39,
        "Unpaired banks",
    )
    matrix = panel.pivot(index="bank_id", columns="period", values="approval_rate")
    check(
        matrix.shape == (39, 5)
        and matrix.notna().all().all()
        and list(matrix.columns) == list(PERIODS[:5]),
        "Incomplete five-month comparison",
    )
    # Independently check percent scaling for the two months under review.
    records = panel[panel.period.isin(["2025-04", "2025-05"])]
    for rate in RATES:
        raw = records[rate + "_raw"]
        check(
            raw.str.fullmatch(r"[0-9]+[.][0-9]{2}%").all()
            and np.allclose(raw.str[:-1].astype(float) / 100, records[rate], atol=1e-12, rtol=0),
            f"Check April and May raw percentages for {rate}",
        )
    changes = matrix.diff(axis=1).iloc[:, 1:] * 100
    delta = changes["2025-05"]
    paired = april[["bank_name", "record_id", "approval_rate", "bd_rate", "td_rate"]].add_prefix(
        "apr_"
    )
    paired = paired.join(
        may[["record_id", "approval_rate", "bd_rate", "td_rate"]].add_prefix("may_"),
        validate="one_to_one",
    )
    for field in RATES:
        paired[field + "_change_pp"] = 100 * (paired["may_" + field] - paired["apr_" + field])
    audit = dict(
        banks=len(paired),
        increases_by_month=changes.gt(0).sum().to_dict(),
        mean_change_pp=changes.mean().round(8).to_dict(),
        april_mean_pct=float(matrix["2025-04"].mean() * 100),
        may_mean_pct=float(matrix["2025-05"].mean() * 100),
        median_change_pp=float(delta.median()),
        min_change_pp=float(delta.min()),
        max_change_pp=float(delta.max()),
        above_one_point=int(delta.gt(1).sum()),
        matching_raw_names=int(
            april.bank_name_raw.eq(may.bank_name_raw.reindex(april.index)).sum()
        ),
        apr_may_rates_checked=len(records) * len(RATES),
        max_sum_error_pp=float((records[list(RATES)].sum(axis=1) - 1).abs().max() * 100),
        mean_bd_change_pp=float(paired.bd_rate_change_pp.mean()),
        mean_td_change_pp=float(paired.td_rate_change_pp.mean()),
    )
    return audit, paired.sort_index()
