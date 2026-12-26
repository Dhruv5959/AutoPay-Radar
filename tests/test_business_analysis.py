"""Release, calendar, analytical and reporting checks for Phase 05B."""

import json

import nbformat
import numpy as np
import pandas as pd
from PIL import Image
import pytest

from src.analytical_validation import compare, ratio, validate, windows
from src.business_analysis import (
    KEY,
    MONTH,
    RATES,
    catalog,
    reporting_tables,
    snapshot,
)
from src.mysql_audit import BASE
from src.mysql_local import TOKEN, running
from src.config import BASELINE

REPORTS = BASELINE / "reports"
OUTPUT = REPORTS / "analytical_outputs"
BI = OUTPUT / "powerbi"
FIGURES = REPORTS / "figures/05b"
BOOK = BASELINE / "notebooks/05b_exploratory_analysis.ipynb"


@pytest.fixture(scope="module")
def release():
    if not (BASE.with_suffix(".parquet").is_file() and TOKEN.is_file() and running()):
        pytest.skip("Private release and project MySQL required")
    return snapshot()


def test_catalog():
    queries = catalog()
    assert len(queries) == 22
    for item in queries.values():
        assert all(
            item[x]
            for x in ("file", "question", "Input", "Stakeholder", "Eligibility", "Method", "Limit")
        )
        assert item["sql"].startswith(("WITH ", "SELECT "))
        assert "total_volume" not in item["sql"]


def test_active_statuses_and_archive(release):
    master, frames, baseline = release
    assert len(master) == 1100 and master.record_id.is_unique
    assert baseline["archive"] == 50 and baseline["cells"] == 44000
    assert master.validation_status.value_counts().to_dict() == dict(
        validated=229, provisional=517, quarantined=354
    )
    assert len(frames["eligible"]) == 229 and not frames["eligible"].duplicated(KEY).any()
    assert set(frames["eligible"].record_id) == set(
        master[master.validation_status.eq("validated")].record_id
    )


def test_coverage_and_gaps(release):
    _, f, _ = release
    assert len(f["Q02"]) == 22
    assert f["Q02"].rate_eligible_rows.tolist() == [47, 47, 46, 46, 43] + [0] * 17
    assert f["Q02"].unresolved_rows.sum() == 850
    assert len(f["Q05"]) == 240 and (f["Q05"].present == 0).sum() == 11
    complete = f["Q05"].query("eligible_months==5")
    assert len(complete) == 195 and set(complete.bank_id) == set(f["Q15"].bank_id)


def test_issue_counts_are_overlapping(release):
    issues = release[1]["Q04"].set_index(["validation_status", "issue_code"])
    assert issues.loc[("provisional", "UNVERIFIED_BANK"), "affected_rows"] == 65
    assert issues.loc[("quarantined", "MONTH_MISMATCH"), "affected_rows"] == 150
    assert issues.loc[("quarantined", "CONFLICTING_BANK_MONTH"), "affected_rows"] == 2


def test_rate_summaries(release):
    _, f, _ = release
    may = f["Q07"].iloc[-1]
    assert may.median_approval == pytest.approx(0.27)
    assert may.mean_bd == pytest.approx(0.739672, abs=1e-6)
    assert may.mean_td == pytest.approx(0.004891, abs=1e-6)
    assert f["Q08"].failures.sum() == 0
    assert f["Q08"].max_error_pp.max() == pytest.approx(0.01)
    assert np.allclose(f["Q18"].bd_share + f["Q18"].td_share, 1)


def test_ranking_direction_ties_and_peer_denominator(release):
    rows = release[1]["Q09"]
    for _, month in rows.groupby(MONTH):
        assert (
            month.loc[month.approval_rank == 1, "approval_rate"].eq(month.approval_rate.max()).all()
        )
        assert month.td_rank.max() == month.td_rate.nunique()
        assert month.iloc[0].peer_mean == pytest.approx(month.iloc[1:].approval_rate.mean())
    assert rows.duplicated([MONTH, "td_rank"]).any()


def test_calendar_gap_and_recovery():
    # A missing March invalidates both a direct April comparison and its trailing window.
    dates = pd.to_datetime(
        ["2025-01-01", "2025-02-01", "2025-04-01", "2025-05-01", "2025-06-01", "2025-07-01"]
    )
    sample = pd.DataFrame(
        dict(
            bank_id="x",
            bank_name="Example",
            reporting_month=dates,
            approval_rate=[0, 0.2, 0.3, 0.4, 0.5, 0.6],
            bd_rate=[1, 0.8, 0.7, 0.6, 0.5, 0.4],
            td_rate=0.0,
            in_balanced_cohort=False,
        )
    )
    matched, runs, rolling = windows(sample)
    assert matched[MONTH].dt.month.tolist() == [2, 5, 6, 7]
    assert pd.isna(matched.iloc[0].relative_approval) and matched.relative_td.isna().all()
    assert runs[MONTH].dt.month.tolist() == [6, 7]
    assert rolling.complete.tolist() == [False] * 4 + [True, True]
    assert rolling.approval_3m.iloc[:4].isna().all()
    assert rolling.rolling_change_pp.dropna().tolist() == pytest.approx([10.0])


def test_no_zero_denominator():
    result = ratio(pd.Series([0.0, 1.0, 3.0]), pd.Series([0.0, 0.0, 4.0]))
    assert result.isna().tolist() == [True, True, False] and result[2] == 0.75


def test_panel_volatility_and_rolling(release):
    _, f, _ = release
    assert f["Q15"].observations.eq(5).all()
    assert (f["Q15"].mean_rank != f["Q15"].adjusted_rank).sum() == 24
    assert f["Q16"].groupby(MONTH).complete.sum().tolist() == [0, 0, 45, 43, 40]
    assert f["Q16"].rolling_change_pp.count() == 82
    assert f["Q16"].query("complete==0")[["approval_3m", "bd_3m", "td_3m"]].isna().all().all()


def test_same_bank_may_results(release):
    _, f, _ = release
    may = f["Q12"].iloc[0]
    assert may.pairs == may.increases == 39
    assert [may.april_mean, may.may_mean, may.mean_pp, may.median_pp, may.sd_pp] == pytest.approx(
        [0.1839025641, 0.2576051282, 7.37025641, 7.96, 2.019024], abs=1e-6
    )
    assert len(f["Q13"]) == 38
    assert f["Q14"].matched_banks.iloc[0] == 0 and f["Q14"].above_april.isna().all()
    wider = f["Q10"].loc[lambda d: d.reporting_month.dt.month == 5]
    assert len(wider) == 42 and wider.approval_pp.gt(0).all()
    assert wider.deterioration_rank.isna().all()
    assert f["Q21"].iloc[2].matched_pp < 0 < f["Q21"].iloc[2].changing_pp


def test_volume_block(release):
    gate = release[1]["Q22"].iloc[0]
    assert (
        gate.unknown_units == 1100 and gate.estimates == gate.volume_rows == gate.cleared_rows == 0
    )


def test_sql_pandas_all_fields_and_exported_results(release):
    master, frames, _ = release
    results = validate(master, frames)
    assert len(results) == 22 and all(c["passed"] for c in results.values())
    saved = json.loads((REPORTS / "sql_python_reconciliation.json").read_text())
    for key in results:
        assert saved["comparisons"][key]["rows"] == len(frames[key])
        assert (OUTPUT / f"{key}.csv").read_text(encoding="utf-8").splitlines() == frames[
            key
        ].to_csv(index=False).splitlines()


@pytest.mark.parametrize("bad", ["missing", "duplicate", "value", "null"])
def test_compare_rejects_drift(bad):
    a = pd.DataFrame({"id": [1, 2], "x": [1.0, 2.0]})
    b = a.copy()
    if bad == "missing":
        b = b.iloc[:1]
    elif bad == "duplicate":
        b["id"] = 1
    else:
        b.loc[0, "x"] = np.nan if bad == "null" else 1.001
    with pytest.raises(ValueError):
        compare(a, b, ["id"])


def test_reporting_boundary(release):
    master, f, _ = release
    tables = reporting_tables(f)
    fact = tables["FactExecution"]
    assert set(fact) == set(KEY + RATES + ["record_id", "in_balanced_cohort"])
    assert set(fact.record_id) == set(master.query("is_rate_eligible").record_id)
    assert tables["DimBank"].bank_id.is_unique and set(fact.bank_id) == set(
        tables["DimBank"].bank_id
    )
    dates = tables["DimDate"].date
    assert len(dates) == 365 and dates.is_unique and fact[MONTH].isin(dates).all()
    assert dates.diff().dropna().eq(pd.Timedelta(days=1)).all()
    assert tables["QualityCounts"].records.sum() == 1100
    for name, table in tables.items():
        assert (BI / f"{name}.csv").read_text(encoding="utf-8-sig").splitlines() == table.to_csv(
            index=False
        ).splitlines()
        if name.startswith("Quality"):
            assert not {"record_id", "bank_id", "bank_name", *RATES}.intersection(table.columns)


@pytest.mark.skipif(not BOOK.is_file(), reason="Private notebook absent")
def test_executed_notebook_and_charts():
    nb = nbformat.read(BOOK, as_version=4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count and c.outputs for c in cells)
    assert not any(o.output_type == "error" for c in cells for o in c.outputs)
    assert sum("image/png" in o.get("data", {}) for c in cells for o in c.outputs) == 17
    images = list(FIGURES.glob("*.png"))
    assert len(images) == 17
    for path in images:
        with Image.open(path) as image:
            assert min(image.info["dpi"]) >= 200 and image.width >= 2400
            image.verify()
