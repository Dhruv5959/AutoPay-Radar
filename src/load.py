"""Local exports with typed DuckDB tables, including typed empty results."""
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq


def subset(fact, status):
    return fact.filter(pc.equal(fact["validation_status"], status))


def database(path, tables):
    with duckdb.connect(str(path)) as connection:
        for name, table in tables.items():
            connection.register("incoming", table)
            connection.execute(f'CREATE TABLE "{name}" AS SELECT * FROM incoming')
            connection.unregister("incoming")
            if connection.execute(f'SELECT count(*) FROM "{name}"').fetchall() != [(len(table),)]:
                raise ValueError(f"Database count mismatch in {name}")
        missing = connection.execute("""
            SELECT record_id FROM raw_execution
            EXCEPT SELECT record_id FROM fact_execution
        """).fetchall()
        if missing:
            raise ValueError("Unaccounted raw records")


def export(root, source, fact, master, months, issues):
    processed = root / "data/processed"
    quarantine = root / "data/quarantine"
    interim = root / "data/interim"
    for folder in (processed, quarantine, interim):
        folder.mkdir(parents=True, exist_ok=True)
    flagged = subset(fact, "quarantined")
    with TemporaryDirectory(dir=processed) as temp:
        stage = Path(temp)
        pq.write_table(source, stage / "raw_execution.parquet")
        pq.write_table(fact, stage / "fact_execution.parquet")
        if not pq.read_table(stage / "fact_execution.parquet").equals(fact):
            raise ValueError("Fact Parquet failed readback")
        fact.to_pandas().to_csv(stage / "fact_execution.csv", index=False)
        flagged.to_pandas().to_csv(stage / "flagged_records.csv", index=False)
        dimension = master.groupby("bank_id", as_index=False).agg(
            bank_name=("bank_name", lambda names: names.iloc[0] if names.nunique() == 1 else None),
            mapping_status=("mapping_status", lambda states: "verified" if states.eq("verified").all() else "pending"))
        database(stage / "autopay.duckdb", {
            "raw_execution": source, "fact_execution": fact,
            "validated_execution": subset(fact, "validated"),
            "volume_eligible_execution": fact.filter(fact["volume_eligible"]),
            "excluded_execution": subset(fact, "excluded"),
            "provisional_execution": subset(fact, "provisional"),
            "publication_ready_execution": fact.filter(fact["publication_ready"]),
            "quarantined_records": flagged,
            "dim_bank": pa.Table.from_pandas(dimension, preserve_index=False),
            "bank_mapping": pa.Table.from_pandas(master, preserve_index=False),
            "dim_reporting_month": pa.Table.from_pandas(months, preserve_index=False),
            "quality_issues": pa.Table.from_pandas(issues.astype("string"), preserve_index=False),
        })
        for path in stage.iterdir():
            folder = {"flagged_records.csv": quarantine, "raw_execution.parquet": interim}.get(
                path.name, processed)
            path.replace(folder / path.name)
