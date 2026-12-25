"""Phase 05A release checks, including rollback-only tests on the project server."""

import mysql.connector
import pandas as pd
import pytest

from src.mysql_audit import BASE, compare_rows, may_review, read_master, verify_baseline
from src.mysql_import import DERIVED, insert_rows, run
from src.mysql_local import TOKEN, connect, running


@pytest.fixture(scope="module")
def release():
    if not BASE.with_suffix(".parquet").exists():
        pytest.skip("Local release absent")
    return read_master()


@pytest.fixture
def server():
    if not TOKEN.is_file() or not running():
        pytest.skip("Isolated project MySQL is offline")
    with connect() as db:
        yield db


def test_comparison_uses_ids_and_preserves_unknown_values():
    frame = pd.DataFrame({"record_id": ["a", "b"], "rate": [None, 0.0]})
    compare_rows(frame, frame.iloc[::-1], "test")
    with pytest.raises(ValueError, match="null positions"):
        compare_rows(frame, frame.fillna(0), "test")
    with pytest.raises(ValueError, match="ID mismatch"):
        compare_rows(frame, frame.assign(record_id=["a", "c"]), "test")


def test_release_and_archive(release):
    frame, checks = release
    assert frame.shape == (1100, 40)
    assert checks["archive"] == 50
    assert checks["supplied"]["shared_cells"] == 34100
    assert checks["duckdb_shared_fields"] == 35
    assert frame.reporting_month.isna().sum() == 850
    assert frame[frame.is_rate_eligible].bank_id.nunique() == 48


@pytest.mark.parametrize(
    "field,reason",
    [
        ("volume_eligible", "volume"),
        ("is_rate_eligible", "Eligibility"),
        ("source_verified", "reporting dates"),
        ("in_balanced_cohort", "cohort"),
    ],
)
def test_import_stops_on_changed_release(release, field, reason):
    frame = release[0].copy()
    frame.loc[0, field] = not frame.loc[0, field]
    with pytest.raises(ValueError, match=reason):
        verify_baseline(frame)


def test_may_is_a_paired_unweighted_comparison(release):
    frame = release[0]
    audit, pairs = may_review(frame.drop(columns=["total_volume", "total_volume_raw"]))
    assert pairs.index.is_unique and len(pairs) == 39
    assert audit["increases_by_month"] == {
        "2025-02": 32,
        "2025-03": 27,
        "2025-04": 21,
        "2025-05": 39,
    }
    assert pairs.approval_rate_change_pp.mean() == pytest.approx(7.37025641)
    assert audit["apr_may_rates_checked"] == 234
    assert audit["above_one_point"] == 38
    assert audit["matching_raw_names"] == 39


def test_may_rejects_missing_or_rescaled_observations(release):
    frame = release[0].copy()
    row = frame.index[frame.in_balanced_cohort & frame.filename_month.eq("2025-05")][0]
    with pytest.raises(ValueError, match="Incomplete panel"):
        may_review(frame.drop(index=row))
    frame.loc[row, "approval_rate_raw"] = "100.00%"
    with pytest.raises(ValueError, match="raw percentages"):
        may_review(frame)


def test_live_readback(server, release):
    report, _, coverage = run(server, release[0], validate_only=True)
    assert report["master_cells"] == 44000
    assert report["view_rows"] == {
        "v_rate_eligible": 229,
        "v_balanced_cohort": 195,
        "v_provisional": 517,
        "v_quarantined": 354,
    }
    assert len(coverage) == 22
    assert coverage.rate_eligible_rows.tolist() == [47, 47, 46, 46, 43] + [0] * 17


@pytest.mark.parametrize(
    "changes,errno,rule",
    [
        ({"bank_id": "missing_key"}, 1216, "foreign key constraint fails"),
        (
            {
                "filename_month": "2099-01",
                "heading_month": "2099-01",
                "reporting_month": pd.Timestamp("2099-01-01").date(),
            },
            1216,
            "foreign key constraint fails",
        ),
        ({"identity_valid": False}, 3819, "ck_status"),
        ({"approval_rate": 1.01}, 3819, "ck_numeric"),
        (
            {
                "approval_rate": 1.01,
                "numeric_valid": False,
                "is_rate_eligible": False,
                "validation_status": "quarantined",
                "in_balanced_cohort": False,
            },
            3819,
            "ck_ranges",
        ),
        ({"total_attempts_est": 1.0}, 3819, "ck_volume"),
        ({"source_verified": False}, 3819, "ck_period"),
        ({}, 1062, "uq_eligible"),
        ({"original_id": True}, 1062, "PRIMARY"),
        (
            {
                "original_row": True,
                "is_rate_eligible": False,
                "validation_status": "quarantined",
                "in_balanced_cohort": False,
            },
            1062,
            "uq_lineage",
        ),
    ],
)
def test_live_rejected_inserts(server, release, changes, errno, rule):
    """Exercise real constraints. Even an unexpected successful insert is rolled back."""
    frame = release[0]
    row = frame[frame.is_rate_eligible].head(1).drop(columns=list(DERIVED)).copy()
    if "original_id" not in changes:
        row["record_id"] = "f" * 64
    if "original_row" not in changes:
        row["source_row"] += 10000
    for key, value in changes.items():
        if key in row:
            row[key] = value
    with server.cursor() as cursor:
        cursor.execute("USE autopay_radar")
        server.start_transaction()
        try:
            with pytest.raises(mysql.connector.Error) as caught:
                insert_rows(cursor, "fact_execution", row)
            # A restricted account may receive the generic FK error without the key name.
            assert caught.value.errno in ((1216, 1452) if errno == 1216 else (errno,))
            assert rule in caught.value.msg
        finally:
            server.rollback()
