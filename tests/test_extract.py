import json
from openpyxl import Workbook

from src.extract import extract


def workbook(root, month="Jan", title="January 2025", rows=None, columns=None, start=2):
    raw = root / "data/raw"
    raw.mkdir(parents=True, exist_ok=True)
    path = raw / f"AutoPay-Top-50-Remitter-Banks-2025-{month}-Mandate-Execution.xlsx"
    book = Workbook()
    book.active.title = "Notes"
    book.active.append(["Read me"])
    sheet = book.create_sheet("Payments")
    sheet.merge_cells("A1:F1")
    sheet["A1"] = "AutoPay Remitter Banks - Mandate Execution " + title
    for i, name in enumerate(columns or ["Sr. No.", "Remitter Bank", "Total Volume", "Approved %", "BD%", "TD%"], 1):
        sheet.cell(start, i, name)
    for row in rows or [[1, "Example", 5, "25%", "74%", "1%"]]:
        sheet.append(row)
    book.save(path)
    return path


def test_moved_header_and_sheet(tmp_path):
    workbook(tmp_path, start=7)
    _, profiles, raw = extract(tmp_path)
    assert profiles.header_row.tolist() == [7]
    assert raw.source_sheet.tolist() == ["Payments"] and raw.source_row.tolist() == [8]


def test_column_order(tmp_path):
    workbook(tmp_path, columns=["BD %", "TD%", "Total Volume", "Remitter\u00a0Bank", "Sr No", "Approved%"],
             rows=[["74%", "1%", 2, "Test", 1, "25%"]])
    row = extract(tmp_path)[2].iloc[0]
    assert (row.bank_name_raw, row.approval_rate_raw) == ("Test", "25%")


def test_missing_header_keeps_evidence(tmp_path):
    workbook(tmp_path, columns=["Sr No", "Remitter Bank", "Total Volume", "Approved%", "BD%"])
    _, profile, raw = extract(tmp_path)
    assert profile.iloc[0].missing_or_repeated == "td_rate"
    assert json.loads(raw.iloc[0].cells_json)[-1][0] == "1%"


def test_mismatch(tmp_path):
    workbook(tmp_path, title="March'25")
    row = extract(tmp_path)[2].iloc[0]
    assert "MONTH_MISMATCH" in row.file_codes and row.heading_month == "2025-03"


def test_lineage(tmp_path):
    file = workbook(tmp_path)
    files, _, raw = extract(tmp_path)
    row = raw.iloc[0]
    assert row.source_file == file.name and row.source_hash == files.iloc[0].source_hash
    assert row.approval_rate_type == "s" and row.total_volume_type == "n"
    assert row.record_id == extract(tmp_path)[2].iloc[0].record_id
