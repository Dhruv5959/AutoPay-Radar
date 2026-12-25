# Phase 04 decisions

Keep the existing workspace as the root. Read raw_data/ and data/raw/ in place to preserve provenance. Treat filename coverage, workbook agreement and verified coverage separately. See [decision evidence](docs/decision_log.md) for alternatives and limitations.

## Open decisions for Dhruv

1. Obtain provenance for each monthly download, including any replacement files or corrections. Retain old bytes separately for audit. Never edit a source to force its date or figures to match.
2. Confirm volume definitions, scaling, rounding and whether all rows share the same denominator and unit. Check bank identity and effective dates against an authoritative directory or notice before approving aliases.
3. Obtain documented reuse scope for raw data, derived tables, charts and public portfolio material. No distribution has been authorized.
4. Review the exceptions in the local quality report. Retain originals in place. Save official replacements separately in data/evidence and use the hash-bound review manifest. Never patch individual statistics.

Dhruv authorized Phase 05B business analysis and BI preparation. Stop for review before Phase 06.

## Phase 05B decisions

Use read-only queries on the existing views. Compare monthly cross-sections with adjacent matches and the full five-month panel. Keep the eligibility policy and archive unchanged. Validate results against independent calculations before exporting. Separate aggregate inventory evidence from eligible performance data. Keep proposed DAX and page designs at specification level. See the [analytical contract](docs/analytical_methodology.md).

## Phase 05A decisions

Keep the original Windows MySQL service unchanged. Use a separate local project instance, with the reviewed Parquet master as the single load source. Reconcile both workbooks, the CSV and DuckDB before importing. Keep the superseded archive outside the active fact table. Preserve the source record ID, both month roles and observation-specific review flags. Require one eligible row per bank and confirmed month while retaining held conflicts.

Treat the May change as a comparability question. Compare each bank once and require evidence of compatible definitions before interpreting a change in performance. See the [local review](reports/Phase_05A_Review_Report.md).

## Phase 04J decisions

Accept only complete reviewed downloads for monthly verification. Allow internal approval, BD and TD comparisons on rate_eligible records. Require a separate volume gate and documented rights for any release. Keep legacy rural bank labels outside their supported windows pending and never combine historical entities just because the same name persists. The [local report](docs/phase_04j_completion_report.md) records the evidence still required.
