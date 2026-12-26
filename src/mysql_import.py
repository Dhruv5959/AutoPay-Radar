"""Load AutoPay Radar's active master into MySQL and verify the stored rows.

Run from the repository root:
    python -m src.mysql_import
    python -m src.mysql_import --validate-only

The existing release is never truncated. A matching rerun only verifies it.
"""

import argparse
import json
import re

import mysql.connector
import pandas as pd

from .config import ROOT
from .mysql_audit import check, compare_rows, may_review, read_master
from .mysql_local import SCHEMA, connect

SQL = ROOT / "sql"
REPORTS = ROOT / "reports/replay_05a"
DERIVED = {
    "bank_name",
    "reporting_year",
    "reporting_month_number",
    "is_analytics_eligible",
    "rate_eligible",
}
VIEWS = {
    "v_rate_eligible": "is_rate_eligible",
    "v_balanced_cohort": "in_balanced_cohort",
    "v_provisional": "provisional",
    "v_quarantined": "quarantined",
}


def statements(filename: str) -> list[str]:
    """Read the simple, semicolon-terminated statements in the project's SQL files."""
    text = (SQL / filename).read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    return [sql.strip() for sql in text.split(";") if sql.strip()]


def install(cursor):
    """Create absent tables and views before starting the data transaction."""
    for sql in statements("01_schema.sql"):
        cursor.execute(sql)
    cursor.execute(
        "SELECT table_name FROM information_schema.views WHERE table_schema=%s", (SCHEMA,)
    )
    existing = {r[0] for r in cursor.fetchall()}
    for sql in statements("02_views.sql"):
        match = re.match(r"CREATE SQL SECURITY INVOKER VIEW (\w+)", sql)
        if match and match[1] in existing:
            continue
        cursor.execute(sql)


def sql_value(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def insert_rows(cursor, name: str, frame: pd.DataFrame, *, stage1=False) -> None:
    """Bound parameters preserve nulls and raw text without enabling local file import."""
    (command,) = [
        sql for sql in statements("import_rows.sql") if sql.startswith(f"INSERT INTO {name} ")
    ]
    check(set(re.findall(r"%\((\w+)\)s", command)) == set(frame), f"Unexpected {name} fields")
    if stage1:
        command = command.replace("INSERT INTO " + name + " ", "INSERT INTO " + name + "_05d ", 1)
    values = [{key: sql_value(v) for key, v in row.items()} for row in frame.to_dict("records")]
    for offset in range(0, len(values), 200):
        cursor.executemany(command, values[offset : offset + 200])


def populate(cursor, frame: pd.DataFrame, *, stage1=False) -> None:
    """Use only the reconciled master as the source of facts and both dimensions."""
    banks = frame[["bank_id", "bank_name"]].drop_duplicates()
    months = pd.DataFrame({"month_code": sorted(frame.filename_month.unique())})
    months["month_start"] = pd.to_datetime(months.month_code, format="%Y-%m").dt.date
    insert_rows(cursor, "dim_bank", banks, stage1=stage1)
    insert_rows(cursor, "dim_date", months, stage1=stage1)
    insert_rows(cursor, "fact_execution", frame.drop(columns=list(DERIVED)), stage1=stage1)


def query(cursor, sql: str) -> pd.DataFrame:
    cursor.execute(sql)
    return pd.DataFrame(cursor.fetchall(), columns=cursor.column_names)


def reconcile(cursor, frame):
    """Verify values and cohort membership independently of SQL row ordering."""
    actual = query(cursor, "SELECT * FROM v_master")
    compare_rows(frame, actual, "MySQL master")
    banks = query(cursor, "SELECT bank_id, bank_name FROM dim_bank")
    check(
        set(banks.itertuples(index=False, name=None)) == set(zip(frame.bank_id, frame.bank_name)),
        "Unexpected bank dimension",
    )
    dimensions = query(cursor, "SELECT month_code, month_start FROM dim_date")
    check(
        set(dimensions.month_code) == set(frame.filename_month)
        and all(
            d.strftime("%Y-%m-01") == str(d) and d.strftime("%Y-%m") == m
            for m, d in dimensions.itertuples(index=False, name=None)
        ),
        "Calendar mismatch",
    )
    totals = {}
    for view, key in VIEWS.items():
        mask = frame[key] if key in frame else frame.validation_status.eq(key)
        result = query(cursor, f"SELECT * FROM {view}")
        compare_rows(frame[mask], result, view)
        totals[view] = len(result)
    sql_counts = query(cursor, "SELECT * FROM v_monthly_coverage ORDER BY filename_month")
    expected = (
        frame.assign(
            provisional=frame.validation_status.eq("provisional"),
            quarantined=frame.validation_status.eq("quarantined"),
            unresolved=frame.reporting_month.isna(),
        )
        .groupby("filename_month")
        .agg(
            active_rows=("record_id", "size"),
            confirmed_rows=("source_verified", "sum"),
            rate_eligible_rows=("is_rate_eligible", "sum"),
            balanced_rows=("in_balanced_cohort", "sum"),
            provisional_rows=("provisional", "sum"),
            quarantined_rows=("quarantined", "sum"),
            volume_eligible_rows=("volume_eligible", "sum"),
            unresolved_rows=("unresolved", "sum"),
        )
    )
    pd.testing.assert_frame_equal(
        sql_counts.set_index("filename_month").astype(int), expected.astype(int), check_dtype=False
    )
    # Exercise the standalone validation script as part of every run.
    results = []
    for sql in statements("03_validate.sql"):
        cursor.execute(sql)
        if cursor.with_rows:
            results.append(cursor.fetchall())
    check(len(results) == 6 and results[-2:] == [[], []], "SQL exceptions detected")
    check(
        results[0] == [(1100, 1100, 22, 5, 850, 0)]
        and dict(results[1]) == frame.validation_status.value_counts().to_dict()
        and results[2] == [(39, 195)],
        "SQL counts changed",
    )
    review, pairs = may_review(frame)
    stored = actual.copy()
    stored["in_balanced_cohort"] = stored.in_balanced_cohort.astype(bool)
    mysql_review, db_pairs = may_review(stored)
    pd.testing.assert_frame_equal(pairs, db_pairs, check_exact=False, atol=1e-12, rtol=0)
    check(
        review["increases_by_month"] == mysql_review["increases_by_month"], "May comparison drift"
    )
    return (
        dict(
            banks=len(banks),
            months=len(dimensions),
            view_rows=totals,
            master_cells=actual.size,
            verified_months=actual.reporting_month.nunique(),
            unresolved_dates=int(actual.reporting_month.isna().sum()),
            eligible_banks=frame.loc[frame.is_rate_eligible, "bank_id"].nunique(),
            balanced_banks=review["banks"],
            may_review=review,
        ),
        pairs,
        sql_counts,
    )


def run(db, frame, validate_only=False):
    """Commit only a matching load. An existing nonmatching release is never replaced."""
    with db.cursor() as cursor:
        cursor.execute("SELECT VERSION(), @@port")
        version, port = cursor.fetchone()
        cursor.execute("SELECT GET_LOCK('autopay_radar_05a_import', 5)")
        check(cursor.fetchone()[0] == 1, "Another import is running")
        try:
            if validate_only:
                cursor.execute("USE autopay_radar")
            else:
                install(cursor)
            db.commit()
            db.start_transaction()
            cursor.execute("SELECT COUNT(*) FROM fact_execution")
            populated = cursor.fetchone()[0]
            if not populated and not validate_only:
                populate(cursor, frame)
            report, pairs, coverage = reconcile(cursor, frame)
            db.commit()
            report.update(mysql_version=version, port=port, schema=SCHEMA)
            print(
                "Verified existing data."
                if populated or validate_only
                else "Imported and committed."
            )
            return report, pairs, coverage
        except Exception:
            db.rollback()
            raise
        finally:
            cursor.execute("SELECT RELEASE_LOCK('autopay_radar_05a_import')")
            cursor.fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--local-user", help="Use another local instance with a password prompt")
    parser.add_argument("--port", type=int, default=3306, help="Port used only with --local-user")
    args = parser.parse_args()
    frame, baseline = read_master()
    if args.local_user:
        from getpass import getpass

        db = mysql.connector.connect(
            host="127.0.0.1",
            port=args.port,
            user=args.local_user,
            password=getpass("Local MySQL password: "),
            allow_local_infile=False,
        )
    else:
        db = connect()
    with db:
        report, pairs, coverage = run(db, frame, args.validate_only)
    report["baseline"] = baseline
    REPORTS.mkdir(exist_ok=True, parents=True)
    pairs.to_csv(REPORTS / "mysql_may_2025_pairs.csv", float_format="%.12g")
    coverage.to_csv(REPORTS / "mysql_monthly_coverage.csv", index=False)
    (REPORTS / "mysql_reconciliation.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"Reconciled {len(frame):,} records, {report['banks']} bank keys and {report['months']} months."
    )


if __name__ == "__main__":
    main()
