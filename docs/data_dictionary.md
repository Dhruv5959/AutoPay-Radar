# Data dictionary

Each fact represents one reported source row. The physical key is record_id. The analytical key is bank_id plus reporting_month after verification. CSV blanks represent missing values. Use the Parquet schema for types.

| Fact field | Type | Meaning |
|---|---|---|
| record_id | string | SHA-256 of relative path, file hash, sheet and row encoded as a JSON list |
| bank_id | string | Stable internal label ID, provisional until identity_valid |
| bank_name_raw, bank_name | strings | Original name and reference display label |
| reporting_month_raw | string | Source heading text including its declared period |
| heading_month, filename_month | strings | Independently parsed YYYY-MM claims |
| reporting_month | nullable date | First day of the verified period |
| total_volume_raw, total_volume | string, nullable float64 | Stored source representation and parsed magnitude |
| volume_unit, total_attempts_est | string, nullable float64 | Evidence-backed scale or unknown, then estimated attempts only when permitted |
| approval_rate, bd_rate, td_rate | nullable float64 | Decimal fractions for approval, business decline and technical decline |
| approval_rate_raw, bd_rate_raw, td_rate_raw | strings | Source representations before scaling |
| source_path, source_file, source_sheet, source_row, source_hash | strings except int32 row | Relative path, filename, worksheet, one-based Excel row and file SHA-256 |
| structural_valid, numeric_valid, identity_valid, source_verified | booleans | Independent checks on layout and bank presence, measurements, identity and source evidence |
| validation_status | string | quarantined for blocking anomalies, provisional for pending evidence, validated for rate eligibility, excluded for documented supersession |
| rate_eligible, is_analytics_eligible | booleans | Same internal rate-only gate. Both require unique, verified bank-months without blocking issues. |
| volume_eligible, publication_ready | booleans | Additional unit gate and separate full-record reuse gate. Neither implies general redistribution rights. |
| version, superseded_by_hash | strings | original or replacement, plus replacement SHA-256 on excluded originals |
| quality_issue_codes | string | Pipe-separated issue codes, empty when none apply |

## Local DuckDB tables

| Table | Grain and use |
|---|---|
| raw_execution | One row per source record, linked by record_id. Includes serial_raw, field types, formats, original values and cells_json containing ordered value, Excel type and format triples. |
| fact_execution | All typed facts, mirrored in processed CSV and Parquet |
| provisional_execution, quarantined_records, validated_execution, excluded_execution | Disjoint status subsets. The quarantine CSV mirrors quarantined_records. Validated is scoped to rates. |
| volume_eligible_execution, publication_ready_execution | Subsets of validated facts with unit evidence and additional reuse evidence respectively |
| dim_bank, bank_mapping | One row per internal label ID and one row per original spelling respectively. Pending rows require review. |
| dim_reporting_month | One row for each expected period, with file, heading, agreement, verified and eligible counts |
| quality_issues | One code per record, file or period. For period issues filename_month holds the period being checked. |

A null estimate or rate means unavailable. Zero requires an explicit source value. The raw JSON retains the source type when textual exports look alike.

The source register displays the active file and retains the original hash and heading. Blank access dates mean there was no recorded direct observation for that selector. The month on volume_units.csv indexes the expected period. Its verified_reporting_month requires file evidence. Validity windows in the mapping are inclusive review limits. An unapproved or out-of-window label cannot authorize a row. The mapping review covers names in all preserved versions.
