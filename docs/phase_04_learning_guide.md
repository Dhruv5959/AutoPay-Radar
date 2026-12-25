# Learn the pipeline by tracing a row

Start with the project environment active. Run `python -m src.pipeline` and then `python -m pytest -q`. Use the Python examples from the project root. Work on copies in memory and leave the workbooks untouched.

**ETL** means extract, transform and load. Here you read Excel cells with their context, convert the ones you can defend, and save both evidence and outcomes. A Pandas DataFrame is a table in memory. One row represents one source record, even when a bank appears twice.

```python
from pathlib import Path
import pandas as pd

folder = Path("data") / "processed"
facts = pd.read_parquet(folder / "fact_execution.parquet")
april = facts.loc[facts.filename_month.eq("2025-04")]
cols = ["source_sheet", "source_row", "bank_name_raw", "approval_rate_raw", "validation_status"]
print(april.loc[april.bank_name_raw.str.casefold().eq("indusind bank"), cols])
```

The two rows have different physical locations and different values. A call to drop_duplicates on bank name would destroy evidence. Their source IDs let you find each original even though the business key is unresolved.

## Follow the code

| Function and purpose | Input to output, with example | Watch for |
|---|---|---|
| inventory.periods and classify identify candidates | A name containing 2025-Jun yields 2025-06 and a scope | Multiple dates or registration files |
| inventory.inventory and missing establish coverage | Pathlib joins folders using / and loops over rglob results. Files become a DataFrame of paths and hashes. The expected set minus observed months reveals gaps. | A full list of names can still hide copies. |
| extract.clean, header and tables locate columns | Unicode spaces collapse. Approved % becomes approval_rate. A shifted header still yields its row number. | Unknown or repeated labels and extra sheets |
| extract.read_file and extract keep lineage | One workbook yields profiles and row dictionaries. pd.concat stacks the monthly frames, for example 50 + 50 gives 100 rows. | Changing a file mid-run invalidates its hash. |
| transform.parse_number and volume preserve magnitude | Text 1,23,456.70 becomes 123456.7. A blank becomes missing. | Negative volume, invalid grouping or non-finite values |
| transform.rate and numeric check meaning | Text 27.03% becomes 0.2703. A numeric 0.2703 with Excel 0.00% stays 0.2703. Three rates are summed for a tolerance check. | Text 0.24 lacks scale evidence. Use isna() to spot missing values. |
| banks.lookup, label_id and map_banks attach identities | A Bank and A BANK share a provisional key. A left merge adds reference fields to each row. | Duplicate reference names could multiply rows. validate="many_to_one" catches them. |
| anomalies.signature and anomalies compare tables | Sort bank and metric tuples before hashing. A reordered copy still matches. duplicated with keep=False flags every group member. | Display rounding hides precision. Missing values prevent a full numeric comparison. |
| validate.source_review and validate enforce evidence | A new path and hash receive blank review fields. A row with valid numbers and no evidence stays provisional if it has no blocking issue. | Wrong dates, absent evidence and repeated business keys |
| facts.table, consolidate and calendar enforce the schema | A month becomes a date only when verified. The expected calendar includes a row even for an absent file. | Type errors and lost record IDs stop the run. |
| reconcile.weighted and reconcile compare results | Rates 10% and 50% with weights 1 and 3 give (1×10 + 3×50)/4 = 40%. Their simple mean is 30%. | Zero total weight, mixed scales and rounded benchmarks |
| pipeline.issue_report and run reconcile the workflow | Two issues on one source produce two issue rows and one fact. The run returns counts and saves JSON. | Summing issue counts can double count records. |
| load.subset, export and database preserve types and separate statuses | A filtered empty table still has typed columns. Files and DuckDB tables are checked on write. | CSV loses type metadata. A file locked by a viewer can interrupt export. |

**CSV** is easy to inspect in a text editor. **Parquet** stores column types and nulls and lets you read selected columns. **DuckDB** lets you inspect multiple local tables together. A read-only QA check is below.

```python
import duckdb

with duckdb.connect(str(folder / "autopay.duckdb"), read_only=True) as db:
    counts = db.execute("SELECT validation_status, count(*) FROM fact_execution GROUP BY 1").fetchall()
assert sum(count for _, count in counts) == len(facts)
```

An assertion checks an expectation. A pytest unit test isolates one rule using a small controlled example. Production checks raise explicit exceptions so they remain active even when Python disables assertions. Try `python -m pytest tests/test_transform.py -q` to focus on parsing.

## Five exercises

1. **Coverage.** Read reports/period_coverage.csv. Filter files equal to one and agreements equal to zero. Explain why the result differs from filtering headings equal to zero.
2. **Scaling.** Import rate from src.transform. Compare calls using ("27.03%", "s", "@"), (0.2703, "n", "0.00%") and ("0.24", "s", "@"). Write a test that keeps the last value unresolved.
3. **Identity.** Load data/reference/bank_mapping.csv and join its original names to a copy of the facts with a left merge. Check that row count is unchanged. Duplicate one reference row in memory and observe the many-to-one guard.
4. **Conflicts.** Use april.duplicated(["filename_month", "bank_id"], keep=False) to select both conflicting records. Join them to data/interim/raw_execution.parquet using record_id. Identify the source rows and explain why averaging would be unsafe.
5. **Weighting.** Filter facts to filename_month equal to 2026-10. Compare approval_rate.mean() with (approval_rate * total_volume).sum() / total_volume.sum() using those columns. Multiply all weights by ten and recalculate. Explain what remains unknown even when the answer stays the same.

In an interview, start with one discrepancy you can reproduce, explain the risk of an unjustified fix, and show the test or evidence that would change your decision.
