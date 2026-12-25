# Phase 05A • Local MySQL guide

Use the [review report](../reports/Phase_05A_Review_Report.md) for the release counts, test evidence and May comparison. All source data, results, local credentials and database files stay on this computer. Phase 05A stops at setup and verification. The business queries are yours to practise.

## Open the project database

Run these commands in PowerShell from the project root. The first command is safe when the project server is already running.

```powershell
.\.venv\Scripts\python.exe -m src.mysql_local start
.\.venv\Scripts\python.exe -m src.mysql_import --validate-only
.\.venv\Scripts\python.exe -m src.mysql_local console
```

The console opens the **autopay_radar** database on **127.0.0.1 port 3307**. At the MySQL prompt, try the following inspection commands. The last command runs only the supplied validation checks.

```sql
SHOW TABLES;
DESCRIBE fact_execution;
SHOW CREATE TABLE dim_date;
SOURCE sql/03_validate.sql
```

Check that both exception lists are empty. Type `exit` to leave the console. To stop just the project server, use `.\.venv\Scripts\python.exe -m src.mysql_local stop`. After a reboot run the start command again. The data persists across stops.

## What the model means

Think of a row in a monthly workbook. It reports rates for a bank and carries evidence about the source. That single observation is the **grain**, or meaning of one fact row. Two disputed rows with the same bank and month both belong in the audit.

| Object | What one row means | How it connects |
| --- | --- | --- |
| `fact_execution` | One active source observation, including held rows | `record_id` identifies the original observation. The bank and month keys lead to the dimensions. |
| `dim_bank` | One existing bank key and its standard label | `bank_id` comes from the reviewed master. The raw spelling and identity decision stay on each fact because decisions can vary by month. |
| `dim_date` | One month in the file inventory | `month_start` is the first day of the calendar month. `month_code` is its unique YYYY-MM label. |

A **fact table** stores observations and measurements. A **dimension table** stores shared descriptions. Here the two dimensions surround a central fact table, a common design called a star schema.

A **primary key** names exactly one row and cannot be missing or repeated. Reusing the master record ID makes a second import recognizable even if rows are reordered. A **foreign key** requires a matching row in a related table. For example, MySQL rejects a fact whose bank ID is missing from the bank dimension.

Two links use the calendar. The filename month is required for coverage. The reporting month is optional and must be supported by verified evidence. A missing reporting date stays SQL `NULL`, meaning unknown. A left join in `v_master` preserves those rows with blank calendar fields. A calendar key represents a month, never an inferred transaction date.

MySQL also checks source locations, key formats, quality flags, date agreement, valid rate ranges and the sum of valid rates. A unique source path, sheet and row prevents repeated imports of one location. A generated `eligible_month` is populated only for eligible observations. Its unique combination with bank ID allows one eligible result per bank and month while retaining conflicting held rows. Original text, normalized values, file hashes, source references, version and issue codes remain available for tracing.

## Choose a view

A **view** is a named query that reads the underlying tables. It gives you a consistent starting point without keeping another copy of the records. Views here use the caller's permissions and are intended for local use.

| View | Use it for |
| --- | --- |
| `v_master` | Reconstruct the 40 master fields. The bank label and two calendar fields come from dimensions. Two compatibility flags reuse the rate eligibility decision. |
| `v_rate_eligible` | Verified observations that pass structural, numeric and identity checks. Rates are fractions. Multiply by 100 to display a percent. |
| `v_balanced_cohort` | The same bank IDs with an eligible observation in every verified month. The loader independently derives membership and checks the supplied flag. |
| `v_provisional` | Review records still awaiting evidence. |
| `v_quarantined` | Investigate conflicts or defects using the issue codes and source fields. |
| `v_monthly_coverage` | Count active, verified, unresolved, eligible, cohort, held and volume-eligible records by filename month. |

The cohort is a subset of eligible rows. Confirmed dates can also have provisional or quarantined observations. Never add these overlapping counts. Unknown volume units prevent transaction estimates and weighted rates. Eligibility for internal comparisons grants no publication rights.

## Set up or repeat a load

1. Use Python 3.13 and the repository virtual environment. For a new environment run `python -m venv .venv` then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. The project uses MySQL Connector/Python. Windows also uses pywin32 for local credential storage.
2. The Windows helper expects MySQL Server 8.0 binaries in `C:\Program Files\MySQL\MySQL Server 8.0\bin`. Both `mysqld.exe` and `mysql.exe` are needed. If installed elsewhere, set `$env:AUTOPAY_MYSQL_BIN` to that bin directory. This setup was exercised with 8.0.46. The schema requires enforced checks.
3. Run `.\.venv\Scripts\python.exe -m src.mysql_local start`. The helper creates a separate loopback-only instance in `data/mysql_05a/server` on the first run. It leaves the Windows service on port 3306 alone. It disables local file imports and the X Protocol. No Windows service is added.
4. Keep both named workbooks in `excel/`, the synchronized master CSV and Parquet in `data/processed/` and the reviewed `autopay.duckdb` there. Close applications holding exclusive locks. Run `.\.venv\Scripts\python.exe -m src.mysql_import`. Use the command without `--validate-only` for the first load.
5. Recheck with `--validate-only` and run `.\.venv\Scripts\python.exe -m pytest -q`. Live tests require the project instance running with this release loaded. In a checkout without the private inputs or instance, dependent tests skip.

The helper generates a local account called `radar_local` with read, insert and object creation permissions for this schema plus shutdown permission on the isolated instance. It has no update, delete or drop grant. Its credential is protected by Windows DPAPI in `data/mysql_05a/local.dpapi` for the current user. The helper uses short-lived configuration files for initialization and the console. Keep the entire directory private. The generated initial administrator password is discarded. This is a rebuildable practice instance. Keep the reviewed inputs separately backed up.

If port 3307 is occupied by another server, the helper stops with an error. Verify the project directory and Windows account before retrying. Never remove a database directory to resolve a credential error. For startup failures inspect `data/mysql_05a/server.err` locally. An explicitly chosen separate local MySQL installation can use `python -m src.mysql_import --local-user USERNAME --port 3306` from the activated environment. This prompts locally and requires a dedicated schema with the necessary privileges. It will create missing objects on that instance. The project helper and live tests always target the isolated server.

## How to audit the load

- [Preflight](../src/mysql_audit.py) checks the supplied workbook, the full master workbook, CSV, Parquet and DuckDB. The Parquet master alone supplies insert values. The checks are pinned to this release. A different release needs review.
- [Schema](../sql/01_schema.sql) and [view definitions](../sql/02_views.sql) create missing objects. MySQL commits schema changes separately, so empty objects can remain after an interrupted load. Existing definitions are preserved.
- [Importer](../src/mysql_import.py) binds values into [SQL insert templates](../sql/import_rows.sql). Run the Python module to supply parameters. A database lock serializes loaders. Both dimensions and all facts share a transaction. A mismatch triggers rollback. A populated database is checked in place and never truncated or merged.
- [Validation SQL](../sql/03_validate.sql) checks totals, uniqueness, monthly coverage and exceptions. The Python verifier also checks all values, membership and paired changes. Validation-only mode writes local reports and leaves database records unchanged.

If verification fails, keep the conflicting inputs, review the specific field or release mismatch and preserve the existing database. Do not force a reload or substitute a file from another release.
