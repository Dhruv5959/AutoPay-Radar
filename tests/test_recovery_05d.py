"""Local release checks. Preserve the original tests separately against the frozen release."""
import base64
from hashlib import sha256
from io import StringIO

import nbformat
import pandas as pd
import pytest
from PIL import Image

from src.business_analysis import reporting_tables
from src.config import ROOT
from src.master import read_release, STEM
from src.master_checks import reconcile_exports
from src.mysql_local import running, TOKEN
from src.recovery import (BEFORE, EVIDENCE, HISTORICAL, MANIFEST, MASTER, PANEL, SCOPE,
                          displayed, inspect_downloads, original_checks, panel_mask, reconcile_release)
from src.release_05d import run

OUT = ROOT / "reports/analytical_outputs"


@pytest.fixture(scope="module")
def master():
    if not (ROOT / MASTER).exists():
        pytest.skip("Private data absent")
    return reconcile_release()


@pytest.fixture(scope="module")
def sql(master):
    assert TOKEN.exists() and running()
    return run()


def test_reject_incomplete_or_duplicate_ranks():
    row = ["1", "Example", "1", "10%", "80%", "10%"]
    with pytest.raises(ValueError, match="Rank"):
        displayed([row, row])
    with pytest.raises(ValueError, match="Incomplete"):
        displayed([row])


def test_original_workbooks_and_manifest(master):
    original_checks()
    old = pd.read_csv(BEFORE / MANIFEST)
    current = pd.read_csv(ROOT / MANIFEST)
    pd.testing.assert_frame_equal(old, current.iloc[:len(old)])
    assert len(list(BEFORE.rglob("*.xlsx"))) == 41
    assert len(list((ROOT / EVIDENCE).glob("*.xlsx"))) == 10
    new = inspect_downloads()
    assert new.period.tolist() == list(SCOPE)
    assert new.original_hash.equals(new.evidence_hash)
    assert new.evidence_hash.nunique() == 10 and new.decision.eq("confirm").all()
    register = pd.read_csv(ROOT / "reports/source_verification_register.csv")
    assert set(register.verified_reporting_month.dropna()) == set(PANEL)


def test_active_workbook_and_archive(master):
    frames = read_release(ROOT)
    reconcile_exports(ROOT / "excel" / (STEM + "_v2.xlsx"), (ROOT / MASTER).with_suffix(""), frames)
    assert len(frames["Superseded_Archive"]) == 50
    assert len(master) == 1100 and master.record_id.is_unique
    assert master.reporting_month.isna().sum() == 350


def test_only_reviewed_records_recovered(master):
    old = pd.read_parquet(BEFORE / MASTER).set_index("record_id")
    active = master.set_index("record_id").loc[old.index]
    new = active[active.filename_month.isin(SCOPE)]
    assert old.loc[new.index].validation_status.eq("provisional").all()
    assert new.source_verified.all() and new.identity_valid.equals(new.is_rate_eligible)
    assert new.groupby("filename_month").is_rate_eligible.sum().tolist() == [
        43, 41, 46, 42, 45, 47, 46, 48, 47, 47
    ]
    assert active.is_rate_eligible.sum() - old.is_rate_eligible.sum() == 452
    assert active.validation_status.value_counts().to_dict() == dict(
        validated=681, provisional=65, quarantined=354)
    assert len(new[~new.identity_valid]) == 48
    assert new.loc[~new.identity_valid].validation_status.eq("provisional").all()
    held = old.validation_status.eq("quarantined")
    pd.testing.assert_frame_equal(active[held], old[held], check_exact=True)
    assert not active.loc[~active.identity_valid | held, "is_rate_eligible"].any()


def test_panel_membership_and_pairs(master, sql):
    _, frames, _, extra = sql
    a = master[panel_mask(master, HISTORICAL)]
    b = master[panel_mask(master, PANEL)]
    assert (len(a), a.bank_id.nunique()) == (195, 39)
    assert (len(b), b.bank_id.nunique()) == (510, 34)
    assert b.groupby("bank_id").filename_month.apply(set).map(lambda s: s == set(PANEL)).all()
    assert set(b.bank_id) < set(a.bank_id)
    assert set(frames["Q15"].bank_id) == set(b.bank_id)
    assert frames["Q12"].increases.item() == 39
    assert extra["Q03"].improving_banks.tolist() == [42, 39, 34]
    member = pd.read_csv(OUT / "cohort_membership.csv")
    assert set(member.query("in_original_five_month").record_id) == set(a.record_id)
    assert set(member[member.in_balanced_cohort.eq(1)].record_id) == set(b.record_id)
    assert member.matched_to_prior_month.sum() == 438


def test_calendar_breaks(sql):
    _, frames, _, extra = sql
    pairs = frames["Q10"]
    assert len(pairs) == 438 and pairs.reporting_month.nunique() == 10
    assert pairs.reporting_month.eq(pairs.prior_month + pd.offsets.MonthBegin()).all()
    assert frames["Q06"].prior_date.isna().sum() == 5
    windows = frames["Q16"]
    assert windows.complete.sum() == 299 and windows.rolling_change_pp.count() == 164
    assert windows.loc[windows.complete.eq(0), ["approval_3m", "bd_3m", "td_3m"]].isna().all().all()
    period = extra["Q06"].dropna(subset=["rolling_approval_pct"])
    assert period.reporting_month.dt.strftime("%Y-%m").tolist() == [
        "2025-03", "2025-04", "2025-05", "2025-10", "2025-11", "2025-12", "2026-10"]
    assert extra["Q32"].approval_3m_pct.count() == 299
    assert frames["Q18"].td_mix_change_pp.count() == 10
    assert len(extra["Q31"]) == 10 and extra["Q31"].above_may.iloc[-1] == 2


def test_quadrant_and_followup_sql_vs_pandas(sql):
    _, frames, _, extra = sql
    stats = frames["Q15"].set_index("bank_id")
    high = stats.mean_approval.ge(stats.mean_approval.median())
    low = stats.sd_approval.le(stats.sd_approval.median())
    actual = extra["Q17"].set_index("bank_id").performance_quadrant
    assert actual.eq("Insufficient Data").sum() == 22
    for bank in stats.index:
        label = ("High" if high[bank] else "Low") + " Approval and "
        assert actual[bank] == label + ("Low" if low[bank] else "High") + " Variability"
    f = frames["eligible"].pivot(index="bank_id", columns="reporting_month", values="approval_rate")
    a = f.dropna(subset=list(pd.to_datetime(list(HISTORICAL))))
    for row in extra["Q31"].itertuples():
        assert row.matched_banks == a[row.follow_up].count()
        assert row.above_may == (a[row.follow_up] > a[pd.Timestamp("2025-05-01")]).sum()
        assert row.above_april == (a[row.follow_up] > a[pd.Timestamp("2025-04-01")]).sum()


def test_sql_python_and_exports(sql):
    master, frames, checks, extra = sql
    assert len(checks) == 22 and len(extra) == 71
    assert all(x["passed"] and x["max_error"] <= 1e-9 for x in checks.values())
    for key in checks:
        # Independent MySQL executions can sum DOUBLEs in different orders.
        # Test CSV round trips by field with exact strings, integer keys and null positions.
        saved = pd.read_csv(OUT / f"{key}.csv", float_precision="round_trip")
        live = pd.read_csv(StringIO(frames[key].to_csv(index=False)), float_precision="round_trip")
        pd.testing.assert_frame_equal(saved, live, rtol=0, atol=1e-12)
    for key, frame in extra.items():
        saved = pd.read_csv(OUT / "consolidated" / f"{key}.csv")
        assert list(saved) == list(frame) and len(saved) == len(frame)
    tables = reporting_tables(frames)
    assert set(tables["FactExecution"].record_id) == set(master[master.is_rate_eligible].record_id)
    assert len(tables["DimBank"]) == 56 and len(tables["DimDate"]) == 730
    for name, frame in tables.items():
        assert (OUT / "powerbi" / f"{name}.csv").read_text(encoding="utf-8-sig").splitlines() == frame.to_csv(index=False).splitlines()


def test_volume_and_publication(master, sql):
    assert not master[["publication_ready", "volume_eligible"]].any().any()
    assert master.volume_unit.eq("unknown").all() and master.total_attempts_est.isna().all()
    assert sql[1]["Q22"][["volume_rows", "cleared_rows", "estimates"]].eq(0).all().all()
    diag = pd.read_csv(ROOT / "reports/reconciliation_report.csv").set_index("metric")
    assert pd.isna(diag.loc["weighted_approval", "calculated_pct"])


def test_notebook_and_pngs(master):
    book = nbformat.read(ROOT / "notebooks/05d_exploratory_analysis.ipynb", as_version=4)
    nbformat.validate(book)
    cells = [c for c in book.cells if c.cell_type == "code"]
    assert [c.execution_count for c in cells] == list(range(1, 26))
    assert all(c.outputs for c in cells)
    outputs = [item for c in cells for item in c.outputs]
    assert not any(x.output_type == "error" or x.get("name") == "stderr" for x in outputs)
    hashes = {sha256(base64.b64decode(x.data["image/png"])).hexdigest()
              for x in outputs if "image/png" in x.get("data", {})}
    charts = list((ROOT / "reports/figures/05d").glob("*.png"))
    assert len(hashes) == len(charts) == 17
    for p in charts:
        assert sha256(p.read_bytes()).hexdigest() in hashes
        with Image.open(p) as im:
            assert min(im.info["dpi"]) >= 200 and im.width >= 2400
            im.verify()
