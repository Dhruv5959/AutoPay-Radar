from src.anomalies import anomalies
from src.banks import map_banks
from src.extract import extract
from src.transform import numeric
from test_extract import workbook


def compare(root):
    _, profile, raw = extract(root)
    _, mapped = map_banks(root, numeric(raw))
    return anomalies(mapped, profile)[0]


def test_identical_months_reordered(tmp_path):
    rows = [[1, "A", 1, "10%", "89%", "1%"], [2, "B", 3, "20%", "79%", "1%"]]
    workbook(tmp_path, rows=rows)
    workbook(tmp_path, "Feb", "Feb'25", rows[::-1])
    d = compare(tmp_path)
    assert d.duplicate_codes.str.contains("IDENTICAL_DATASET").all()
    assert not d.duplicate_codes.str.contains("DUPLICATE_FILE").any()


def test_precision_match(tmp_path):
    workbook(tmp_path)
    workbook(tmp_path, "Feb", "Feb'25", [[1, "Example", 5.001, "25%", "74%", "1%"]])
    d = compare(tmp_path)
    assert d.duplicate_codes.eq("MATCH_AT_2DP").all()


def test_exact_records(tmp_path):
    workbook(tmp_path, rows=[[1, "Example", 5, "25%", "74%", "1%"]] * 2)
    d = compare(tmp_path)
    assert d.duplicate_codes.str.contains("EXACT_RAW_ROW").all()
    assert d.record_id.nunique() == 2


def test_mapped_conflicts(tmp_path):
    workbook(tmp_path, rows=[[1, "A", 1, "10%", "89%", "1%"], [2, "a", 3, "20%", "79%", "1%"]])
    d = compare(tmp_path)
    assert d.duplicate_codes.eq("CONFLICTING_BANK_MONTH|MAPPED_DUPLICATE").all()
