"""Synthetic evidence fixtures. No network or production files."""
from hashlib import sha256
import shutil

import pandas as pd
import pytest

from src.banks import map_banks
from src.extract import extract
from src.official import MANIFEST
from src.pipeline import run
from src.reconcile import verified_weighted_approval
from src.validate import validate
from test_extract import workbook
from test_validate import sample


def make_review(root, heading="January 2025"):
    path = workbook(root, title="March 2025")
    version = workbook(root / "data/evidence/session", title=heading, rows=[
        [i, f"Bank {i}", 1, "30%", "69%", "1%"] for i in range(1, 51)])
    ref = root / "data/reference"
    ref.mkdir(parents=True, exist_ok=True)
    entry = ["2025-01", path.relative_to(root).as_posix(), sha256(path.read_bytes()).hexdigest(),
             version.relative_to(root).as_posix(), sha256(version.read_bytes()).hexdigest(),
             "fixture reference", "2025-02-02", "replace", "Synthetic replacement"]
    pd.DataFrame([entry], columns=MANIFEST).to_csv(ref / "official_downloads.csv", index=False)
    return path, version


def test_review_keeps_original_and_reconciles(tmp_path):
    original, version = make_review(tmp_path)
    before = original.read_bytes()
    report = run(tmp_path)
    facts = pd.read_parquet(tmp_path / "data/processed/fact_execution.parquet")
    assert report["original_records"] == 1 and report["replacement_records"] == 50
    assert report["dispositions"]["excluded"] == 1
    assert report["coverage"]["verified_months"] == 1
    assert facts.source_verified.sum() == 50 and not facts.rate_eligible.any()
    old = facts[facts.version.eq("original")].iloc[0]
    assert old.superseded_by_hash == sha256(version.read_bytes()).hexdigest()
    assert old.source_hash == sha256(before).hexdigest() and old.heading_month == "2025-03"
    assert not old.source_verified
    assert facts.record_id.nunique() == sum(report["dispositions"].values()) == 51
    assert run(tmp_path) == report and original.read_bytes() == before
    assert len(pd.read_csv(tmp_path / "reports/source_verification_register.csv")) == 22


@pytest.mark.parametrize("index", [0, 1])
def test_changed_version_fails_closed(tmp_path, index):
    path = make_review(tmp_path)[index]
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="changed|hash mismatch"):
        run(tmp_path)


def test_replacement_with_wrong_month(tmp_path):
    make_review(tmp_path, heading="February 2025")
    with pytest.raises(ValueError, match="matching heading"):
        run(tmp_path)


def test_misfiled_copy_cannot_displace_confirmed_month(tmp_path):
    _, version = make_review(tmp_path)
    copy = workbook(tmp_path, "Feb", "January 2025")
    shutil.copyfile(version, copy)
    report = run(tmp_path)
    assert report["issue_counts"]["MISFILED_COPY"] == 50
    assert report["dispositions"] == dict(quarantined=50, provisional=50, validated=0, excluded=1)


def test_sources_are_distinct_from_row_validity(tmp_path):
    d, review = sample(tmp_path)
    review.loc[:, ["verified_month", "source_evidence"]] = ["2025-01", "fixture"]
    d.identity_valid = True
    d.loc[0, "duplicate_codes"] = "DUPLICATE_FILE"
    result = validate(d, review)
    assert result.source_verified.all() and not result.rate_eligible[0]
    assert result.rate_eligible.sum() == 49 and result.total_attempts_est.isna().all()
    assert not result.publication_ready.any()
    with pytest.raises(ValueError, match="unverified"):
        verified_weighted_approval(result)


@pytest.mark.parametrize("unit,scale", [("attempts", 1), ("thousand", 1000), ("lakh", 100000),
                                       ("million", 1000000), ("crore", 10000000)])
def test_unit_controls(tmp_path, unit, scale):
    d, review = sample(tmp_path)
    d.identity_valid = True
    review.loc[:, ["verified_month", "source_evidence", "unit", "unit_evidence"]] = [
        "2025-01", "fixture", unit, "fixture unit key"]
    result = validate(d, review)
    assert result.total_attempts_est.eq(2 * scale).all()
    assert verified_weighted_approval(result) == pytest.approx(.5)
    assert result.volume_eligible.all() and not result.publication_ready.any()


def test_mixed_scales_use_normalized_weights():
    data = pd.DataFrame(dict(volume_eligible=[True, True], reporting_month=["2025-01", "2025-02"],
                             bank_id=["A", "A"], volume_unit=["lakh", "million"],
                             total_attempts_est=[100000, 1000000], approval_rate=[.5, .2]))
    assert verified_weighted_approval(data) == pytest.approx(2.5 / 11)
    with pytest.raises(ValueError):
        verified_weighted_approval(pd.concat([data, data]))


def test_historical_boundary(tmp_path):
    workbook(tmp_path)
    workbook(tmp_path, "Feb", "February 2025")
    raw = extract(tmp_path)[2]
    master, _ = map_banks(tmp_path, raw)
    master.loc[:, ["mapping_status", "evidence", "valid_through"]] = ["verified", "fixture", "2025-01"]
    master.to_csv(tmp_path / "data/reference/bank_mapping.csv", index=False)
    mapped = map_banks(tmp_path, raw)[1].set_index("filename_month")
    assert mapped.identity_valid["2025-01"] and not mapped.identity_valid["2025-02"]


def test_source_text_regression(tmp_path):
    workbook(tmp_path, rows=[[1, "Example A", 3, "0.24", "75.52%", "0.97%"],
                             [2, "Example B", 4, "20.39%", "360.99%", "0.63%"]])
    counts = run(tmp_path)["issue_counts"]
    assert counts["AMBIGUOUS_APPROVAL_RATE"] == counts["OUT_OF_RANGE_BD_RATE"] == 1
    rows = pd.read_csv(tmp_path / "data/quarantine/flagged_records.csv")
    assert rows.approval_rate.isna()[0] and rows.bd_rate.isna()[1]
    assert rows.bd_rate_raw[1] == "360.99%"
