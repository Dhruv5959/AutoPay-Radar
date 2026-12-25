import pandas as pd
import pytest

from src.anomalies import anomalies
from src.banks import map_banks
from src.extract import extract
from src.transform import numeric
from src.validate import source_review, validate
from test_extract import workbook


def sample(root):
    workbook(root, rows=[[i, f"Bank {i}", 2, "50%", "49%", "1%"] for i in range(1, 51)])
    files, profile, raw = extract(root)
    _, d = map_banks(root, numeric(raw))
    return anomalies(d, profile)[0], source_review(root, files)


def test_publication_gates(tmp_path):
    d, review = sample(tmp_path)
    base = validate(d, review)
    assert base.structural_valid.all() and base.numeric_valid.all()
    assert base.reporting_month.isna().all() and not base.is_analytics_eligible.any()
    d.identity_valid = True
    review.loc[:, ["verified_month", "source_evidence", "unit"]] = ["2025-01", "test", "million"]
    assert validate(d, review).total_attempts_est.isna().all()
    review["unit_evidence"] = "test"
    result = validate(d, review)
    assert result.is_analytics_eligible.all() and not result.publication_ready.any()
    assert result.total_attempts_est.eq(2000000).all()
    review["reuse_evidence"] = "test"
    assert validate(d, review).publication_ready.all()
    review["verified_month"] = "2025-02"
    assert validate(d, review).reporting_month.isna().all()


def test_lineage_guard(tmp_path):
    d, review = sample(tmp_path)
    d.loc[0, "source_row"] = 0
    with pytest.raises(ValueError, match="lineage"):
        validate(d, review)


def test_empty_bank(tmp_path):
    d, review = sample(tmp_path)
    d.loc[0, "bank_name_raw"] = " "
    assert validate(d, review).validation_status.iloc[0] == "quarantined"
