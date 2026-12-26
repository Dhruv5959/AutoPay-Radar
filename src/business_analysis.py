"""Run the local, read-only Phase 05B analysis.

    python -m src.business_analysis

The input release must still pass Phase 05A. Export only after reconciliation.
"""

from datetime import date
from decimal import Decimal
import json
import re

import pandas as pd

from .config import ROOT, BASELINE
from .mysql_audit import check, read_master
from .mysql_import import query, reconcile
from .mysql_local import connect

SQL = ROOT / "sql/business_analysis"
REPORTS = ROOT / "reports/replay_05b"
OUTPUT = REPORTS / "analytical_outputs"
BI = OUTPUT / "powerbi"
FIGURES = REPORTS / "figures/05b"
MONTH = "reporting_month"
KEY = ["bank_id", MONTH]
RATES = ["approval_rate", "bd_rate", "td_rate"]


def catalog(directory=SQL) -> dict:
    """Each annotated query runs independently with autopay_radar selected."""
    items = {}
    for path in sorted(directory.glob("*.sql")):
        for block in path.read_text(encoding="utf-8").split(";"):
            if not block.strip():
                continue
            lines = block.strip().splitlines()
            meta = dict(line[3:].split(" | ", 1) for line in lines[:6])
            key = next(iter(meta))
            sql = "\n".join(lines[6:])
            check(key not in items and re.fullmatch(r"Q\d{2}", key), "Invalid query ID")
            check(sql.startswith(("SELECT ", "WITH ")), "Expected read-only analysis")
            items[key] = dict(file=path.name, question=meta.pop(key), sql=sql, **meta)
    check(list(items) == [f"Q{i:02}" for i in range(1, 23)], "Incomplete query inventory")
    return items


def normalize(frame: pd.DataFrame) -> pd.DataFrame:
    for field in frame:
        sample = frame[field].dropna()
        if not sample.empty:
            if isinstance(sample.iloc[0], date):
                frame[field] = pd.to_datetime(frame[field])
            elif isinstance(sample.iloc[0], Decimal):
                frame[field] = frame[field].astype(float)
    return frame


def snapshot() -> tuple:
    """Use one transaction for baseline verification, notebook inputs and all queries."""
    master, baseline = read_master()
    with connect() as db, db.cursor() as cursor:
        cursor.execute("USE autopay_radar")
        db.start_transaction(readonly=True, consistent_snapshot=True)
        try:
            server = query(
                cursor, "SELECT VERSION() AS version, DATABASE() AS db_name, @@port AS port"
            )
            objects = query(cursor, "SHOW FULL TABLES")
            report, _, _ = reconcile(cursor, master)
            check(len(objects) >= 9, "Missing database objects")
            baseline.update(
                server=server.to_dict("records")[0],
                objects=dict(objects.itertuples(index=False, name=None)),
                cells=report["master_cells"],
                eligible_banks=report["eligible_banks"],
            )
            frames = {
                key: normalize(query(cursor, entry["sql"])) for key, entry in catalog(BASELINE / "sql/business_analysis").items()
            }
            frames["eligible"] = normalize(
                query(
                    cursor,
                    """
                SELECT record_id, bank_id, bank_name, reporting_month, approval_rate, bd_rate, td_rate,
                       in_balanced_cohort
                FROM v_rate_eligible ORDER BY bank_id, reporting_month""",
                )
            )
        finally:
            db.rollback()
    return master, frames, baseline


def reporting_tables(frames: dict) -> dict:
    """Keep the eligible star separate from the aggregate quality model."""
    fact = frames["eligible"].copy()
    banks = fact[["bank_id", "bank_name"]].drop_duplicates().sort_values("bank_id")
    calendar = pd.DataFrame(
        {
            "date": pd.date_range(
                fact[MONTH].min().replace(month=1, day=1),
                fact[MONTH].max().replace(month=12, day=31),
            )
        }
    )
    calendar["month_start"] = calendar.date.dt.to_period("M").dt.to_timestamp()
    calendar["year_month"] = calendar.date.dt.strftime("%Y-%m")
    calendar["year"] = calendar.date.dt.year
    calendar["month_number"] = calendar.date.dt.month
    quality = frames["Q02"].copy()
    statuses = {
        "validated": "rate_eligible_rows",
        "provisional": "provisional_rows",
        "quarantined": "quarantined_rows",
    }
    counts = quality.rename(columns={v: k for k, v in statuses.items()}).melt(
        id_vars="filename_month",
        value_vars=list(statuses),
        var_name="validation_status",
        value_name="records",
    )
    return {
        "FactExecution": fact.drop(columns="bank_name"),
        "DimBank": banks,
        "DimDate": calendar,
        "DimDataQuality": pd.DataFrame({"validation_status": list(statuses)}),
        "QualityCounts": counts,
        "QualityCoverage": quality,
        "QualityIssues": frames["Q04"],
    }


def main() -> None:
    from .analytical_validation import validate

    master, frames, baseline = snapshot()
    results = validate(master, frames)
    BI.mkdir(exist_ok=True, parents=True)
    for key in catalog():
        frames[key].to_csv(OUTPUT / f"{key}.csv", index=False)
    for name, table in reporting_tables(frames).items():
        table.to_csv(BI / f"{name}.csv", index=False, encoding="utf-8-sig")
    report = dict(
        baseline=baseline,
        comparisons=results,
        passed=True,
        tolerance="absolute 1e-9, exact keys, strings and null masks",
        volume_analysis="blocked by unknown units and unverified denominators",
    )
    (REPORTS / "sql_python_reconciliation.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (REPORTS / "Phase_05B_SQL_Reference.sql").write_text(
        "-- Run with autopay_radar selected. Read-only queries in ID order.\n\n"
        + "\n\n".join(p.read_text(encoding="utf-8").strip() for p in sorted((BASELINE / "sql/business_analysis").glob("*.sql")))
        + "\n",
        encoding="utf-8",
    )
    print(f"Reconciled {len(results)} SQL results. Local exports ready.")


if __name__ == "__main__":
    main()
