# Phase 04 workflow

## Extract

Run `python -m src.pipeline` from the project directory in the environment described in README. The process discovers Excel files under raw_data/ and data/raw/ recursively, skipping temporary lock files. The inventory records SHA-256, path, scope and size. hash_history.csv retains distinct path and hash combinations across reruns. Only recognized, in-period AutoPay remitter mandate execution XLSX candidates proceed. Unsupported formats and unfamiliar names require review. Check that any newly supplied file covers the intended Top 50 series.

OpenPyXL reads bytes verified against the inventory. Metadata comes from stored workbook XML. The extractor looks for at least three recognized header names, checks the title for the intended product and prioritizes confirmed tables. It maps each required header once. Non-empty rows below the header retain worksheet numbers. Missing headers, ambiguous sheets or unexpected columns block eligibility. Formulas are retained as source values. They are never executed. Unreadable workbooks raise an error with a path. Review zero-record file issues before accepting coverage.

## Transform and review

- Rates with explicit percent signs are scaled once. Numeric Excel percentage cells retain their decimal values. Bare numbers without reliable scale evidence are ambiguous. The optional numeric scale parameter in rate() is reserved for verified numeric contexts. This run supplies no override.
- Accept finite non-negative volumes with standard decimal points. Grouping must follow a consistent pattern such as 123,456 or 1,23,456. Preserve source magnitudes. Reject malformed strings, formulas, booleans and errors.
- The bank reference is generated and extended for newly observed spellings. Review suggestions in reports/bank_mapping_review.csv. In data/reference/bank_mapping.csv retain bank_name_raw and lookup_name. Set bank_name, stable bank_id, mapping_status of verified and a specific evidence note only after confirming identity and period coverage. A pending label is a comparison aid. Hold historically ambiguous labels for a dated mapping review.
- The source review file is keyed by relative path and hash. New versions receive blank evidence fields. Fill verified_month as YYYY-MM and source_evidence with the checked source version, link or document and date. Enter unit and unit_evidence only when the published definition is known. Supported units are attempts, thousand, lakh, million and crore. Record reuse_evidence only for documented permission covering the intended use. These are human attestations. Software checks presence and consistency, and cannot authenticate a citation.
- Compare raw hashes and normalized row multisets without relying on ordering. A second comparison rounds volume to two decimals for detection only. Compare bank IDs within the filename period before assigning official dates. Both conflicting records remain visible. All dates and units require independent evidence. A review entry cannot override an unresolved conflict.

## Validate and load

Structural checks require lineage, required headers, a bank name and a recognizable table. Numeric checks require three rates in [0, 1], total within 0.0002 of one and a valid volume. A tiny floating-point guard applies at the tolerance boundary. Identity requires a verified mapping inside its date window. Source verification requires matching title, filename and evidence. An official row can still be quarantined. Internal rates require a unique verified bank-month, valid measurements and no material issue. Volume use additionally requires units. The conservative publication gate requires volume eligibility and documented reuse evidence. Review the exact rules in src/validate.py.

The program exports one fact per record and verifies that all source IDs survive. DuckDB and Parquet outputs are built in a temporary directory and checked before replacing outputs. A summary marked incomplete indicates interruption. Rerun after addressing the cause. Individual files are replaced separately, so never combine exports from a failed run.

Review the count equation physical records = quarantined + provisional + validated + excluded. Active rows exclude superseded versions. Quality issue rows may overlap and include file or period issues. Missing months never receive invented facts. Provisional reconciliation is specific to one period, independent of analytical eligibility.

## Reviewing a new official version

1. Use the official month selector and wait for the table to finish updating. Verify Top 50 Remitter Banks and Mandate Execution. Save the original XLSX under a new dated data/evidence/ folder. Preserve all earlier files and the previous manifest snapshot. Never use screenshots to reconstruct data.
2. Record the exact selection, source reference, date, original and evidence relative paths and SHA-256 hashes in data/reference/official_downloads.csv. One current decision per reviewed month. Use confirm for identical bytes, replace for an accepted distinct version or hold when unresolved. Specify the reason. A reviewed replacement must have the intended month, all six columns and 50 rows. The ETL never edits the old file or rewrites a cell.
3. Superseded rows are excluded. An exact copy under a conflicting filename stays quarantined when the separately verified file declares the correct period. Two matching active months still trigger duplicate controls. Source review and manifest evidence join by path and hash. The manifest supplies reporting evidence at runtime. Unit and reuse evidence are separate in source_review.csv.
4. Rerun the tests and pipeline, review every disposition and refresh the dated issue decisions. Reviewers must check evidence relevance and scope. The software cannot authenticate an assertion. Do not release a table based only on a flag.
