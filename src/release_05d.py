"""Load and verify the private Phase 05D release with python -m src.release_05d.

Existing unversioned objects stay on the historical release. The first insert
is atomic. Later runs check the same rows without updating any account or fact.
"""
import json
import re

import pandas as pd

from .analytical_validation import validate
from .business_analysis import catalog, normalize, reporting_tables
from .config import ROOT
from .master import read_release, STEM
from .master_checks import reconcile_exports
from .mysql_audit import check, compare_rows, read_master
from .mysql_import import populate, query, reconcile, statements
from .mysql_local import connect
from .recovery import HISTORICAL, MASTER, panel_mask, reconcile_release

SCRIPT = ROOT / "sql/AutoPay_Radar_Analysis.sql"


def install(cursor):
    """Use the existing constraint definitions with distinct object and constraint names."""
    cursor.execute("SHOW FULL TABLES")
    existing = dict(cursor.fetchall())
    for file in ("01_schema.sql", "02_views.sql", "05d_historical.sql"):
        for cmd in statements(file):
            if cmd.startswith(("USE ", "CREATE DATABASE")):
                continue
            if file != "05d_historical.sql":
                cmd = re.sub(r"\b(dim_bank|dim_date|fact_execution|v_\w+|(?:ck|fk|uq)_\w+)\b",
                             r"\1_05d", cmd)
            view = re.match(r"CREATE SQL SECURITY INVOKER VIEW (\w+)", cmd)
            if view and view[1] in existing:
                check(existing[view[1]] == "VIEW", "View name occupied")
                continue
            cursor.execute(cmd)


def consolidated(cursor):
    """Run all three read-only sections in the same transaction as the row audit."""
    script = SCRIPT.read_text(encoding="utf8")
    frames = {}
    for i, (prefix, count) in enumerate([("E", 17), ("V", 19), ("Q", 35)], 1):
        block = script.split(f"# {i} data " if i < 3 else "# 3 business ", 1)[1]
        block = block.split(f"# {i+1} ", 1)[0].split("\n", 1)[1]
        body = "\n".join(line for line in block.splitlines() if not line.strip().startswith("#"))
        commands = [cmd.strip() for cmd in body.split(";") if cmd.strip()]
        check(len(commands) == count, "Query inventory changed")
        for n, cmd in enumerate(commands, 1):
            key = f"{prefix}{n:02}"
            check(cmd.lower().startswith(("select ", "with ", "describe ", "show ")), key)
            # The historical inventory predates the additive 06D schema. Keep
            # all original objects visible and audit the new inventory in 06D.
            if cmd.lower() == "show full tables":
                cmd += " WHERE RIGHT(`Tables_in_autopay_radar`, 4) <> '_06d'"
            frames[key] = normalize(query(cursor, cmd))
    return frames


def audit(cursor, master):
    masks = {
        "master": master.record_id.notna(),
        "rate_eligible": master.is_rate_eligible,
        "balanced_cohort": master.in_balanced_cohort,
        "historical": panel_mask(master, HISTORICAL),
        "provisional": master.validation_status.eq("provisional"),
        "quarantined": master.validation_status.eq("quarantined"),
    }
    for name, mask in masks.items():
        compare_rows(master[mask], query(cursor, f"SELECT * FROM v_{name}_05d"), name)
    for table in ("dim_bank", "dim_date"):
        base = query(cursor, f"SELECT * FROM {table} ORDER BY 1")
        pd.testing.assert_frame_equal(base, query(cursor, f"SELECT * FROM {table}_05d ORDER BY 1"))
    frames = {key: normalize(query(cursor, entry["sql"])) for key, entry in catalog().items()}
    frames["eligible"] = normalize(query(cursor, """
        SELECT record_id, bank_id, bank_name, reporting_month, approval_rate, bd_rate, td_rate,
               in_balanced_cohort FROM v_rate_eligible_05d ORDER BY bank_id, reporting_month"""))
    results = validate(master, frames, expanded=True)
    extra = consolidated(cursor)
    check(extra["V18"].mismatched_banks.item() == 0, "SQL membership mismatch")
    check(extra["Q06"].rolling_approval_pct.count() == frames["Q16"].loc[
        lambda d: d.bank_id.isin(frames["Q15"].bank_id) & d.complete.eq(1),
        "reporting_month"].nunique(), "Rolling coverage")
    for key, alternate in [("Q05", "Q15"), ("Q31", "Q14"), ("Q32", "Q16")]:
        check(len(extra[key]) == len(frames[alternate]), f"Consolidated drift {key}")
    return frames, results, extra


def run(root=ROOT, load=False):
    """Compare both releases, rolling back an initial insert on any discrepancy."""
    master = reconcile_release(root)
    original, _ = read_master()
    if load:
        reconcile_exports(root / "excel" / (STEM + "_v2.xlsx"), (root / MASTER).with_suffix(""),
                          read_release(root))
    with connect() as db, db.cursor() as cursor:
        cursor.execute("USE autopay_radar")
        cursor.execute("SELECT GET_LOCK('autopay_radar_05a_import', 5)")
        check(cursor.fetchone()[0] == 1, "Import already running")
        try:
            reconcile(cursor, original)
            if load:
                install(cursor)
            db.commit()
            db.start_transaction(readonly=not load, consistent_snapshot=True)
            cursor.execute("SELECT COUNT(*) FROM fact_execution_05d")
            if not cursor.fetchone()[0] and load:
                populate(cursor, master, stage1=True)
            frames, results, extra = audit(cursor, master)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            cursor.execute("SELECT RELEASE_LOCK('autopay_radar_05a_import')")
            cursor.fetchall()
    return master, frames, results, extra


def export(root=ROOT):
    master, frames, results, extra = run(root, load=True)
    reports = root / "reports"
    out = reports / "analytical_outputs"
    bi = out / "powerbi"
    bi.mkdir(parents=True, exist_ok=True)
    (out / "consolidated").mkdir(exist_ok=True)
    for key in catalog():
        frames[key].to_csv(out / f"{key}.csv", index=False)
    for key, frame in extra.items():
        frame.to_csv(out / "consolidated" / f"{key}.csv", index=False)
    for key, frame in reporting_tables(frames).items():
        frame.to_csv(bi / f"{key}.csv", index=False, encoding="utf-8-sig")
    cohorts = frames["eligible"].copy()
    original_ids = master.loc[panel_mask(master, HISTORICAL), "record_id"]
    cohorts["in_original_five_month"] = cohorts.record_id.isin(original_ids)
    cohorts["matched_to_prior_month"] = pd.MultiIndex.from_frame(
        cohorts[["bank_id", "reporting_month"]]).isin(pd.MultiIndex.from_frame(
            frames["Q10"][["bank_id", "reporting_month"]]))
    cohorts.to_csv(out / "cohort_membership.csv", index=False)
    frames["Q02"].to_csv(reports / "mysql_monthly_coverage.csv", index=False)
    summary = dict(port=3307, schema="autopay_radar", suffix="_05d", active=len(master),
                   master_cells=master.size, verified_months=master.reporting_month.nunique(),
                   statuses=master.validation_status.value_counts().to_dict(),
                   eligible_banks=cohorts.bank_id.nunique(), original_rows=len(original_ids),
                   balanced_banks=len(frames["Q15"]), balanced_rows=int(master.in_balanced_cohort.sum()),
                   matched_pairs=len(frames["Q10"]), volume_rows=int(master.volume_eligible.sum()),
                   publication_rows=int(master.publication_ready.sum()))
    (reports / "mysql_reconciliation.json").write_text(json.dumps(summary, indent=2))
    summary.update(comparisons=results, passed=True, tolerance="absolute 1e-9, exact keys and nulls",
                   consolidated_rows={k: len(v) for k, v in extra.items()})
    (reports / "sql_python_reconciliation.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    print(f"Reconciled {len(results)} SQL/Pandas results and executed {len(extra)} statements.")


if __name__ == "__main__":
    export()
