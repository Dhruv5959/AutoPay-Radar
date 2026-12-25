from pathlib import Path

from src.inventory import classify, inventory, missing, periods


def test_months():
    assert periods("Execution (October '26)") == ["2026-10"]
    assert periods("2025-Jun") == ["2025-06"]
    assert periods("2025-13") == []


def test_exclusions():
    for suffix in ("2024-Apr-Mandate-Execution", "2025-Apr-Mandate-Registration",
                   "2025-Apr-PSP-Mandate-Execution"):
        assert classify(Path(f"AutoPay-Remitter-{suffix}.xlsx"))[1] != "candidate"
    assert classify(Path("other.xlsx"))[1] != "candidate"


def test_duplicate_files_and_missing(tmp_path):
    raw = tmp_path / "raw_data"
    raw.mkdir()
    for month in ("Apr", "May", "~$"):
        name = f"AutoPay-Remitter-2025-{month}-Mandate-Execution.xlsx"
        (raw / ("~$temp.xlsx" if month == "~$" else name)).write_bytes(b"fixture")
    files = inventory(tmp_path)
    assert len(files) == 2 and files.duplicate_hash.all()
    assert len(missing(files)) == 20
    inventory(tmp_path)
    assert len((tmp_path / "reports/hash_history.csv").read_text().splitlines()) == 3
