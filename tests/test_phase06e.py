"""Private evidence, eligibility and cross-engine checks for the November release."""
import json
import re
from zipfile import ZipFile

import duckdb
import numpy as np
import pandas as pd
import pytest

from src.phase06e import (V, OLD, D, ROOT, STEM, R, A, CALENDAR, WEB, ALT, BOOK, NOV,
                          read_json, digest, sources, verify_lock, RATES, verify_table)

pytestmark = pytest.mark.skipif(not (V / "data/evidence_lock.json").exists(), reason="Private 06E absent")


@pytest.fixture(scope="module")
def master():
    return pd.read_parquet(D / (STEM + ".parquet"))


@pytest.fixture(scope="module")
def desktop():
    return json.loads((V / "powerbi/documentation/Desktop_results.json").read_text(encoding="utf-8-sig"))


def test_backup():
    base = ROOT / "data/backups/pre_06e_phase3b"
    with ZipFile(base / "snapshot.zip") as z:
        assert z.testzip() is None
        for path, sha in read_json(base / "hashes.json").items():
            if path.startswith(("raw_data/", "data/raw/", "releases/06D/", "data/manual_source_verification/",
                                "data/evidence/", "data/reference/", "streamlit_app/phase09/public/radar/demo")):
                assert digest(ROOT / path) == sha
    with ZipFile(base / "database.zip") as z:
        assert z.testzip() is None


def test_registered_inputs(master):
    verify_lock()
    raw, _, register = sources()
    assert set(raw.record_id) == set(master.record_id)
    assert register.query("source_type == @ALT").filename_month.tolist() == list(WEB)
    assert register.source_type.eq(BOOK).sum() == 20
    assert register.loc[register.filename_month.eq(NOV), "source_file"].item().endswith("Execution_f6efaeefd3.xlsx")
    assert register.source_hash.is_unique
    for month in WEB:
        tampered = raw[raw.filename_month.eq(month)].copy()
        tampered.loc[tampered.index[-1], "total_volume_raw"] += 0.01
        with pytest.raises((AssertionError, ValueError, RuntimeError)):
            verify_table(month, tampered, ROOT / tampered.iloc[0].source_path)


def test_identity_intervals(master):
    old = pd.read_csv(ROOT / "data/reference/bank_mapping.csv", keep_default_na=False).set_index("bank_name_raw")
    new = pd.read_csv(V / "data/reference/bank_mapping.csv", keep_default_na=False).set_index("bank_name_raw")
    review = pd.read_csv(R / "november_identity.csv", keep_default_na=False)
    extended = set(review[review.extended].bank_name_raw)
    assert set(new.index[new.valid_through.ne(old.valid_through)]) == extended
    assert old.loc[list(extended)].valid_through.eq("2026-10").all()
    assert new.loc[list(extended)].valid_through.eq(NOV).all()
    assert old.mapping_status.equals(new.mapping_status) and new.bank_id.equals(old.bank_id)
    assert review.loc[review.extended, "independent_name_evidence"].ne("").all()
    nov = master[master.filename_month.eq(NOV)]
    assert set(nov[nov.identity_valid].bank_name_raw) == extended
    assert set(nov[~nov.identity_valid].bank_name_raw) == {
        "Maharashtra Gramin Bank", "Chhattisgarh Rajya Gramin Bank", "Haryana Gramin Bank"}


def test_no_unapproved_transitions(master):
    old = pd.read_parquet(OLD / "data/processed" / (STEM + ".parquet"))
    retained = old[~old.filename_month.isin(WEB)].set_index("record_id").sort_index()
    assert retained.rate_eligible.sum() == 857
    pd.testing.assert_frame_equal(retained, master.set_index("record_id").loc[retained.index], check_exact=True)
    t = pd.read_csv(R / "eligibility_transitions.csv")
    assert t.record_id.is_unique and t.transition.value_counts().to_dict() == {
        "validated -> validated": 857, "new -> validated": 188, "quarantined -> excluded": 150,
        "excluded -> excluded": 100, "provisional -> provisional": 89, "new -> provisional": 12,
        "quarantined -> quarantined": 4}
    assert set(t[t.validation_status.ne("excluded")].record_id) == set(master.record_id)
    assert set(old[old.filename_month.isin(WEB)].record_id) == set(t[t.transition.eq("quarantined -> excluded")].record_id)


def test_calendar_controls(master):
    inventory = pd.read_csv(A / "consolidated/E05.csv")
    baseline = pd.read_csv(OLD / "reports/analytical_outputs/consolidated/E05.csv")
    objects = set(inventory.iloc[:, 0])
    previous = set(baseline.iloc[:, 0])
    assert previous <= objects
    assert objects - previous == {name + "_06e" for name in (
        "dim_bank", "dim_date", "fact_execution", "source_register", "v_provenance",
        "v_master", "v_rate_eligible", "v_balanced_cohort", "v_historical", "v_monthly_coverage",
        "v_provisional", "v_quarantined", "v_panel_05d_frozen", "v_quality", "v_lineage")}
    assert master.groupby("filename_month").size().to_dict() == dict.fromkeys(CALENDAR, 50)
    assert master.source_verified.all() and master.record_id.is_unique and len(CALENDAR) == 23
    assert not master[master.rate_eligible].duplicated(["bank_id", "reporting_month"]).any()
    assert not master[["volume_eligible","publication_ready"]].any().any()
    assert master.total_attempts_est.isna().all()
    for code in ["UNKNOWN_UNIT", "REUSE_PENDING"]:
        assert master.quality_issue_codes.str.contains(code).all()
    with duckdb.connect(str(D / "autopay_radar.duckdb"), read_only=True) as db:
        rows = db.execute("SELECT COUNT(*),SUM(rate_eligible),SUM(publication_ready),SUM(volume_eligible) FROM master_data").fetchall()
        assert rows == [(len(master), master.rate_eligible.sum(), 0, 0)]
        assert db.execute("SELECT COUNT(*) FROM Superseded_Archive").fetchall() == [(250,)]


def test_model_and_expressions():
    def read(base):
        return json.loads((base / "powerbi/AutoPay_Radar.SemanticModel/model.bim").read_text(encoding="utf-8-sig"))["model"]
    def expressions(model):
        return {m["name"]:m["expression"] for t in model["tables"] for m in t.get("measures", [])}
    def norm(value):
        return "".join("".join(value).split())
    model, old = read(V), read(OLD)
    measures = expressions(model)
    assert {k:norm(v) for k,v in measures.items()} == {k:norm(v) for k,v in expressions(old).items()}
    assert "06E" in model["expressions"][0]["expression"]
    assert len(model["relationships"]) == len(old["relationships"]) == 5
    text = (ROOT / "powerbi/dax/AutoPay_Radar_Core_20_Measures_06E.dax").read_text(encoding="utf8")
    definitions = dict(re.findall(r"MEASURE 'Radar Measures'\[(.*?)\] =\n(.*?)(?=\n\n)", text, re.S))
    assert len(definitions) == 20
    for k,v in definitions.items():
        assert norm(v) == norm(measures[k]), k


def test_live_export(master, desktop):
    e = master[master.rate_eligible].set_index("record_id").sort_index()
    actual = pd.DataFrame(desktop["facts"]).set_index("ID").sort_index()
    assert actual.index.tolist() == e.index.tolist()
    np.testing.assert_allclose(actual[["Approval","BD","TD"]], e[list(RATES)], rtol=0, atol=1e-12)
    assert desktop["governance"] == desktop["governanceFiltered"]
    assert desktop["governance"]["Publishable"] == 0 and desktop["governance"]["Pending"] == len(master)
    assert desktop["governance"]["Unknown"] == len(master)


def test_learning_and_inventory(master, desktop):
    learn = desktop["learning"]
    counts = pd.read_csv(A / "core/Q1.csv").iloc[0]
    np.testing.assert_allclose([learn[k] for k in ["Active","Eligible","Provisional","Quarantined","Coverage_pct"]], counts)
    assert learn["Population"] == desktop["population"]["Label"] == "All eligible"
    e = master[master.rate_eligible]
    assert learn["Banks"] == e.bank_id.nunique()
    assert learn["Observed months"] == learn["Panel months"] == e.reporting_month.nunique()
    np.testing.assert_allclose([learn[k] for k in ["Approval_pct","Business_pct","Technical_pct"]], e[list(RATES)].mean()*100)
    q2 = pd.read_csv(A / "core/Q2.csv").set_index("filename_month").sort_index()
    inventory = pd.DataFrame(desktop["inventory"]).set_index("filename_month").sort_index()
    np.testing.assert_allclose(inventory.Eligible, q2.rate_eligible_rows)
    np.testing.assert_allclose(100 * inventory.Coverage, q2.coverage_pct)


def test_monthly_and_pairing(master, desktop):
    q3 = pd.read_csv(A / "core/Q3.csv").set_index("period_label")
    q5 = pd.read_csv(A / "core/Q5.csv")
    q6 = pd.read_csv(A / "core/Q6.csv")
    periods = pd.DataFrame(desktop["periods"]).set_index("year_month").sort_index()
    prev = pd.DataFrame(desktop["previous"]).set_index("year_month").sort_index()
    assert list(periods.index) == list(prev.index) == list(q5.filename_month) == list(CALENDAR)
    np.testing.assert_allclose(periods[["MeanRate", "BD", "TD"]]*100,
                               q3.loc[list(CALENDAR), ["approval_pct","business_pct","technical_pct"]])
    np.testing.assert_allclose(prev.Previous, periods.MeanRate.shift(), equal_nan=True)
    np.testing.assert_allclose(prev[["Change","Matched","Pairs"]],
        q5[["reporting_change_pp","matched_change_pp","matched_banks"]], equal_nan=True, atol=1e-10)
    e = master[master.rate_eligible]
    diff = e.pivot(index="filename_month", columns="bank_id", values="approval_rate").diff().iloc[1:]
    for col, flag in [("increased",diff>0),("decreased",diff<0),("unchanged",diff==0)]:
        np.testing.assert_array_equal(q6[col], flag.sum(axis=1))
    assert desktop["overall"]["up"] == q6.increased.iloc[-1]
    assert desktop["overall"]["down"] == q6.decreased.iloc[-1]


def test_ranks_risk_may(master, desktop):
    q4 = pd.read_csv(A / "core/Q4.csv").set_index("bank_id").sort_index()
    panel = pd.DataFrame(desktop["panel"]).set_index("bank_id").sort_index()
    assert panel.index.equals(q4.index)
    np.testing.assert_allclose(panel.Rate * 100, q4.approval_pct)
    np.testing.assert_allclose(panel.Position, q4.approval_rank)
    np.testing.assert_allclose(panel.N, q4.months)
    risk = master[master.in_balanced_cohort].groupby("bank_id").approval_rate.std(ddof=0)*100
    np.testing.assert_allclose(panel.Risk, risk)
    q8 = pd.read_csv(A / "core/Q8.csv")
    assert set(q8.bank_id) == set(panel[(panel.Rate >= panel.Rate.mean()) & (panel.Risk <= risk.mean())].index)
    assert desktop["learning"]["Peer approval_pct"] == pytest.approx(q8.peer_approval_pct.iloc[0])
    assert desktop["overall"]["SD"] == pytest.approx(q8.peer_volatility_pp.iloc[0])
    q7 = pd.read_csv(A / "core/Q7.csv").iloc[0]
    assert desktop["overall"]["MayPairs"] == q7.matched_banks == q7.increased == 39
    assert desktop["overall"]["MayChange"] == pytest.approx(q7.change_pp)
