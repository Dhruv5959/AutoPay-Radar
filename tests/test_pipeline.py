import hashlib
import shutil

import duckdb
import pandas as pd
import pyarrow.parquet as pq

from src.pipeline import run
from test_extract import workbook


def test_repeatable_and_reconciled(tmp_path):
    path = workbook(tmp_path)
    copy = path.with_name(path.name.replace("Jan", "Feb"))
    shutil.copyfile(path, copy)
    before = path.read_bytes()
    summary = run(tmp_path)
    assert summary["raw_records"] == summary["fact_records"] == 2
    assert summary["dispositions"]["quarantined"] == 2
    assert summary["issue_counts"]["DUPLICATE_FILE"] == 2
    assert len(summary["missing_filenames"]) == 20
    outputs = list(tmp_path.rglob("*.csv")) + list(tmp_path.rglob("*.parquet"))
    digests = [hashlib.sha256(p.read_bytes()).digest() for p in outputs]
    assert run(tmp_path) == summary
    assert digests == [hashlib.sha256(p.read_bytes()).digest() for p in outputs]
    assert before == path.read_bytes() == copy.read_bytes()
    folder = tmp_path / "data/processed"
    ids = pd.read_csv(folder / "fact_execution.csv").record_id
    assert ids.nunique() == 2
    assert ids.tolist() == pq.read_table(folder / "fact_execution.parquet")["record_id"].to_pylist()
    with duckdb.connect(str(folder / "autopay.duckdb"), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM validated_execution").fetchall() == [(0,)]
        assert con.execute("SELECT count(*) FROM quarantined_records").fetchall() == [(2,)]
        assert con.execute("SELECT count(*) FROM dim_reporting_month").fetchall() == [(22,)]
