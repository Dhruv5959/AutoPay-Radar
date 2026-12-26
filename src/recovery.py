"""Replay reviewed Phase 05D evidence locally with python -m src.recovery."""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path

import duckdb
import openpyxl
import pandas as pd

from .config import ROOT, MONTHS, PERIODS, BASELINE
from .master import STEM
from .mysql_audit import check, compare_rows

BEFORE = BASELINE
EVIDENCE = Path("data/evidence/2026-12-25")
SOURCE = "https://www.npci.org.in/product/ecosystem-statistics/autopay"
SCOPE = ("2025-08", "2025-09", "2025-10", "2025-11", "2025-12",
         "2026-03", "2026-06", "2026-08", "2026-09", "2026-10")
HISTORICAL = PERIODS[:5]
PANEL = HISTORICAL + SCOPE
MASTER = Path("data/processed") / (STEM + ".parquet")
MANIFEST = Path("data/reference/official_downloads.csv")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def original_checks():
    for name, expected in json.loads((BEFORE / "SHA256.json").read_text()).items():
        check(digest(BEFORE / name) == expected, f"Backup changed at {name}")
        if name.endswith((".xlsx", "bank_mapping.csv", "source_review.csv")):
            check(digest(ROOT / name) == expected, f"Historical input changed at {name}")
    hashes = pd.read_csv(BEFORE / "reports/04K_original_workbook_hashes.csv")
    for r in hashes.itertuples():
        check(digest(ROOT / r.relative_path).upper() == r.before_sha256 == r.after_sha256,
              f"Original changed at {r.relative_path}")


def displayed(rows):
    def number(value):
        return Decimal(str(value).strip().rstrip("%")).quantize(Decimal(".01"), ROUND_HALF_UP)

    result = {}
    for row in rows:
        if not any(x is not None for x in row):
            continue
        rank, label, vol, approved, bd, td, *tail = row
        check(int(rank) not in result and all(x is None for x in tail), "Rank or column error")
        check(all(str(v).strip().endswith("%") for v in (approved, bd, td)), "Unexpected scale")
        result[int(rank)] = (" ".join(label.split()).casefold(), number(vol),
                             number(approved), number(bd), number(td))
    check(sorted(result) == list(range(1, 51)), "Incomplete rank set")
    return result


def inspect_downloads(folder=ROOT / EVIDENCE):
    """Require three identical fingerprints and agreement with the public table by rank."""
    original_checks()
    audit = (BEFORE / "reports/Phase_05C_Source_Verification_Audit.md").read_text(encoding="utf8")
    old = pd.read_parquet(BEFORE / MASTER)
    records = []
    for period in SCOPE:
        capture = json.loads((folder / f"{period}.json").read_text(encoding="utf8"))
        year, m = period.split("-")
        month = MONTHS[int(m)-1].title()
        sel = f"Mandate Execution\n{month[:3]}\n{year}\nDownload"
        check(capture["url"] == SOURCE and "Top 50 Remitter Banks" in capture["header"]
              and sel in capture["header"], f"Wrong selector {period}")
        rows = old[old.filename_month == period]
        check(len(rows) == 50 and rows.bank_id.is_unique and rows.source_hash.nunique() == 1
              and rows.validation_status.eq("provisional").all()
              and rows.structural_valid.all() and rows.numeric_valid.all()
              and rows.heading_month.eq(period).all(), f"Baseline issue at {period}")
        name = rows.source_file.unique().item()
        path = rows.source_path.unique().item()
        check(name == capture["download"] and "Mandate-Execution" in name, "Wrong download")
        file = folder / name
        fingerprint = digest(file)
        check(fingerprint == digest(ROOT / path) == rows.source_hash.iloc[0]
              and any(line.startswith(f"| {period} |") and fingerprint in line and "Identical" in line
                      for line in audit.splitlines()), f"Fingerprint mismatch {period}")
        book = openpyxl.load_workbook(file, read_only=True, data_only=False)
        try:
            check(len(book.sheetnames) == 1, "Extra sheet")
            book.active.reset_dimensions()
            values = book.active.values
            title = next(values)[0]
            check(title.replace(" ", "") == f"AutoPayRemitterBanks-MandateExecution({month}'{year[2:]})",
                  f"Unexpected title {title}")
            check(next(values)[:6] == ("Sr. No.", "Remitter Bank", "Total Volume", "Approved%", "BD%", "TD%"),
                  "Wrong headers")
            check(displayed(values) == displayed(capture["rows"]), f"Selector mismatch {period}")
        finally:
            book.close()
        records.append(dict(period=period, original_path=path, original_hash=fingerprint,
                            evidence_path=(EVIDENCE / name).as_posix(), evidence_hash=fingerprint,
                            reference=SOURCE, access_date=capture["utc"][:10],
                            decision="confirm", reason=f"Top 50 Remitter Banks. {title}. "
                            "Exact XLSX match and 50 displayed ranks agree. Identity holds retained."))
    return pd.DataFrame(records)


def panel_mask(master, months):
    rows = master[master.is_rate_eligible & master.filename_month.isin(months)]
    check(not rows.duplicated(["bank_id", "reporting_month"]).any(), "Repeated eligible key")
    counts = rows.groupby("bank_id").reporting_month.nunique()
    return master.record_id.isin(rows.loc[rows.bank_id.isin(counts[counts == len(months)].index), "record_id"])


def reconcile_release(root=ROOT):
    """Compare the exact permitted transitions, including every held and archived row."""
    current = pd.read_parquet(root / MASTER)
    old = pd.read_parquet(BEFORE / MASTER)
    decisions = pd.concat([pd.read_csv(BEFORE / MANIFEST), inspect_downloads(root / EVIDENCE)],
                          ignore_index=True)
    pd.testing.assert_frame_equal(pd.read_csv(root / MANIFEST), decisions)
    check(current.record_id.is_unique and set(current.record_id) == set(old.record_id), "ID drift")
    prior = old.set_index("record_id").loc[current.record_id].reset_index()
    scope = prior.filename_month.isin(SCOPE)
    changes = ["reporting_month", "date_status", "reporting_year", "reporting_month_number",
               "source_verified", "quality_issue_codes", "rate_eligible", "is_rate_eligible",
               "is_analytics_eligible", "validation_status"]
    for mask, fields in [(~scope, []), (scope, changes)]:
        keep = current.columns.difference(fields + ["in_balanced_cohort"])
        pd.testing.assert_frame_equal(prior.loc[mask, keep], current.loc[mask, keep], check_exact=True)
    dates = pd.to_datetime(current.reporting_month)
    check(set(current.loc[current.source_verified, "filename_month"]) == set(PANEL)
          and dates.notna().equals(current.source_verified)
          and dates.dt.strftime("%Y-%m").where(dates.notna(), "").eq(
              current.filename_month.where(current.source_verified, "")).all()
          and current.source_verified[scope].all() and current.date_status.eq("confirmed").equals(dates.notna())
          and dates.dt.year.astype("Int64").equals(current.reporting_year)
          and dates.dt.month.astype("Int64").equals(current.reporting_month_number), "Date drift")
    codes = prior.loc[scope, "quality_issue_codes"].map(
        lambda x: "|".join(s for s in x.split("|") if s != "UNVERIFIED_SOURCE"))
    check(codes.equals(current.loc[scope, "quality_issue_codes"]), "Unexpected issue change")
    eligible = prior.is_rate_eligible | (scope & prior.identity_valid)
    check(all(current[x].equals(eligible) for x in ["is_rate_eligible", "rate_eligible", "is_analytics_eligible"])
          and current.validation_status.eq("validated").equals(eligible)
          and current.validation_status[scope & ~eligible].eq("provisional").all()
          and current.loc[eligible, ["structural_valid","numeric_valid","source_verified","identity_valid"]].all().all()
          and not current[["publication_ready","volume_eligible"]].any().any()
          and current.total_attempts_est.isna().all(), "Unexpected eligibility transition")
    check(panel_mask(current, HISTORICAL).equals(prior.in_balanced_cohort)
          and panel_mask(current, PANEL).equals(current.in_balanced_cohort), "Cohort drift")
    physical = pd.read_parquet(root / "data/processed/fact_execution.parquet")
    retired = physical.query("validation_status == 'excluded'")
    pd.testing.assert_frame_equal(retired, pd.read_parquet(BEFORE / "data/processed/fact_execution.parquet")
                                  .query("validation_status == 'excluded'"), check_exact=True)
    with duckdb.connect(str(root / "data/processed/autopay.duckdb"), read_only=True) as db:
        for view, expected in [("fact_execution", physical), ("excluded_execution", retired),
                               ("validated_execution", current[eligible])]:
            result = db.execute("SELECT * FROM " + view)
            cols = [c[0] for c in result.description]
            compare_rows(expected[cols], pd.DataFrame(result.fetchall(), columns=cols), view)
        compare_rows(current[list(physical)], physical[physical.validation_status != "excluded"], "active")
    return current


if __name__ == "__main__":
    print(reconcile_release().validation_status.value_counts())
