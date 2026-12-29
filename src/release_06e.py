"""Load isolated 06E objects, execute the learning queries and reconcile the exports."""
import json
import re

import pandas as pd

from .analysis_06d import analyze
from .analytical_validation import validate
from .business_analysis import catalog, normalize, reporting_tables
from .mysql_audit import check, compare_rows
from .mysql_import import populate, query
from .mysql_local import connect
from .phase06e import A, D, V, ROOT, OLD, STEM, R, verify_lock
from .recovery import HISTORICAL, panel_mask, MASTER
from .release_06d import consolidated

SQL = V / "sql"


class Insert:
    def __init__(self, cursor):
        self.cursor = cursor

    def executemany(self, sql, params):
        check(sql.startswith("INSERT INTO ") and "_05d " in sql, "Wrong target")
        self.cursor.executemany(sql.replace("_05d ", "_06e ", 1), params)


def run():
    verify_lock()
    master = pd.read_parquet(D / (STEM + ".parquet"))
    register = pd.read_csv(R / "source_verification_register.csv", keep_default_na=False)
    fields = ["source_hash", "filename_month", "source_type", "source_evidence", "evidence_hash"]
    with connect() as db, db.cursor() as c:
        c.execute("USE autopay_radar")
        c.execute("SELECT GET_LOCK('autopay_radar_05a_import',5)")
        check(c.fetchone()[0] == 1, "Busy")
        c.execute("SHOW FULL TABLES")
        known = dict(c.fetchall())
        for cmd in (SQL / "Schema_06E.sql").read_text().split(";"):
            cmd = cmd.strip()
            if not cmd or cmd == "USE autopay_radar":
                continue
            obj = re.match(r"CREATE (TABLE IF NOT EXISTS|SQL SECURITY INVOKER VIEW) (\w+_06e)\b", cmd)
            check(obj is not None, cmd[:100])
            if obj[2] not in known:
                c.execute(cmd)
        db.commit()
        db.start_transaction(consistent_snapshot=True)
        if not query(c, "SELECT COUNT(*) n FROM fact_execution_06e").n.item():
            populate(Insert(c), master, stage1=True)
            c.executemany("INSERT INTO source_register_06e VALUES (%s,%s,%s,%s,%s)",
                          list(register[fields].itertuples(index=False, name=None)))
        pd.testing.assert_frame_equal(query(c, "SELECT * FROM source_register_06e ORDER BY filename_month"),
                                      register[fields])
        compare_rows(pd.read_parquet(OLD / MASTER), query(c, "SELECT * FROM v_master_06d"), "06D")
        for name, mask in dict(master=master.record_id.notna(), rate_eligible=master.rate_eligible,
              historical=panel_mask(master, HISTORICAL), balanced_cohort=master.in_balanced_cohort,
              provisional=master.validation_status.eq("provisional"),
              quarantined=master.validation_status.eq("quarantined")).items():
            compare_rows(master[mask], query(c, "SELECT * FROM v_" + name + "_06e"), name)
        for view in ["lineage", "provenance"]:
            check(query(c, f"SELECT COUNT(DISTINCT record_id) n FROM v_{view}_06e").n.item() == len(master), view)
        frames = {k: normalize(query(c, v["sql"])) for k, v in catalog(SQL / "business_analysis").items()}
        frames["eligible"] = normalize(query(c, """SELECT record_id,bank_id,bank_name,reporting_month,
            approval_rate,bd_rate,td_rate,in_balanced_cohort FROM v_rate_eligible_06e ORDER BY bank_id,reporting_month"""))
        results = validate(master, frames, expanded=True)
        extra = consolidated(c, SQL / "AutoPay_Radar_Analysis.sql")
        check(extra["V18"].mismatched_banks.item() == 0, "Cohort mismatch")
        script = (ROOT / "sql/AutoPay_Radar_Core_8_Queries_06E.sql").read_text(encoding="utf8")
        statements = re.sub(r"(?m)^--.*$", "", script).split(";")
        core = {}
        for cmd in statements:
            if cmd.strip():
                check(cmd.strip().upper().startswith(("SELECT ", "WITH ")), cmd[:60])
                core[f"Q{len(core)+1}"] = normalize(query(c, cmd))
        check(len(core) == 8, "Core query count")
        db.commit()
    for sub, data in [("core", core), ("consolidated", extra), ("powerbi", reporting_tables(frames)), ("", frames)]:
        (A / sub).mkdir(parents=True, exist_ok=True)
        for k, df in data.items():
            df.to_csv(A / sub / (k + ".csv"), index=False, encoding="utf-8-sig")
    ledger = frames["eligible"].copy()
    original = pd.read_parquet(ROOT / MASTER)
    ledger["in_original_five_month"] = ledger.record_id.isin(master.loc[panel_mask(master,HISTORICAL),"record_id"])
    ledger["in_phase05d"] = ledger.record_id.isin(original.loc[original.in_balanced_cohort, "record_id"])
    keys = ["bank_id", "reporting_month"]
    ledger["matched_to_prior_month"] = pd.MultiIndex.from_frame(ledger[keys]).isin(pd.MultiIndex.from_frame(frames["Q10"][keys]))
    ledger.to_csv(A / "cohort_membership.csv", index=False)
    summary = dict(active=len(master), cells=master.size, comparisons=results,
                   consolidated_rows={k:len(v) for k,v in extra.items()}, core_rows={k:len(v) for k,v in core.items()})
    (R / "sql_python_reconciliation.json").write_text(json.dumps(summary, indent=2))
    print("MySQL", master.size, len(results), len(extra), summary["core_rows"])
    analyze(V)


if __name__ == "__main__":
    run()
