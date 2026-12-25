import json

import pytest
from openpyxl import load_workbook

from src.pipeline import run
from src.extract import extract
from src.inventory import inventory
from test_extract import workbook


def test_hash_history_for_new_version(tmp_path):
    path = workbook(tmp_path)
    old = inventory(tmp_path).source_hash.iloc[0]
    book = load_workbook(path)
    book["Payments"]["B3"] = "New example"
    book.save(path)
    new = inventory(tmp_path).source_hash.iloc[0]
    history = (tmp_path / "reports/hash_history.csv").read_text()
    assert new != old and old in history and new in history


def test_ineligible_sheet_not_loaded(tmp_path):
    path = workbook(tmp_path)
    book = load_workbook(path)
    book["Payments"]["A1"] = "AutoPay Mandate Registration Jan'25"
    book.save(path)
    with pytest.raises(ValueError, match="No readable"):
        run(tmp_path)
    assert json.loads((tmp_path / "reports/etl_run_summary.json").read_text())["status"] == "incomplete"


def test_extra_column(tmp_path):
    workbook(tmp_path, rows=[[1, "Test", 5, "25%", "74%", "1%", "new"]])
    _, profile, raw = extract(tmp_path)
    assert "UNEXPECTED_COLUMN" in profile.file_codes.iloc[0]
    assert "new" in raw.cells_json.iloc[0]


def test_missing_value_counts_and_quarantine(tmp_path):
    workbook(tmp_path, rows=[[1, "A", None, "50%", "49%", "1%"], [2, None, 3, None, "99%", "1%"]])
    summary = run(tmp_path)
    assert summary["issue_counts"]["INVALID_BANK_NAME"] == 1
    assert summary["issue_counts"]["MISSING_VOLUME"] == 1
    assert summary["issue_counts"]["MISSING_APPROVAL_RATE"] == 1
    assert summary["dispositions"]["quarantined"] == 2
