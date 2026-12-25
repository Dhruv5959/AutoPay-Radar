# Power BI model proposal • Phase 05B

Use local Import mode with the seven UTF-8 CSVs under reports/analytical_outputs/powerbi. This is a design for review. No PBIX, remote refresh, publishing or report deployment has been created.

## Eligible performance star

| Table | Row grain and key | Fields, types and responsibility |
| --- | --- | --- |
| FactExecution | One eligible bank-month. Unique text record_id and alternate unique bank_id plus reporting_month | Text bank_id, Date reporting_month, Decimal Number approval_rate, bd_rate and td_rate in [0,1], whole number in_balanced_cohort in {0,1}. Hide IDs and raw numeric totals. Use explicit measures. |
| DimBank | One eligible institution per text bank_id | bank_name is a display label. Use the key for drill-through. A display rename must never change history. |
| DimDate | One calendar day per Date date, a continuous full year covering eligible observations | Date month_start, text year_month in YYYY-MM order, whole year and month_number. Mark date as the date column. Use a month hierarchy and hide day drill-down. |

Active, one-to-many, single direction from DimBank.bank_id to FactExecution.bank_id and DimDate.date to FactExecution.reporting_month. The monthly fact uses the first day solely as its calendar key. DimDate.month_start repeats and cannot serve as the one-side key. Keep months without eligible facts blank and hide them on performance visuals. Disable automatic date tables. Calendar rows beyond May supply context only.

## Separate quality area

| Table | Grain and key | Purpose |
| --- | --- | --- |
| QualityCoverage | One row per unique text filename_month | Monthly snapshot from Q02. Whole counts for active, confirmed, unresolved, eligible, held, balanced, volume-eligible, source count, replacement and matching headings. usable_share is a fraction. Recompute totals from counts. |
| DimDataQuality | One text validation_status key per disposition | Three active status labels. No status dimension is needed on the eligible fact. |
| QualityCounts | One filename_month and validation_status combination | Whole number records. Disjoint active status counts. |
| QualityIssues | One validation_status and issue_code combination for the release | Whole affected_rows. Counts overlap across issues and contain no monthly breakdown. |

Single direction, one-to-many from DimDataQuality.validation_status to both QualityCounts and QualityIssues. Single direction from QualityCoverage.filename_month to QualityCounts.filename_month. QualityCoverage serves as the unique inventory month lookup with monthly summary fields. Keep it disconnected from DimDate. A filename slicer must not filter performance or the release-level issue visual. Use QualityCounts for status-sensitive counts. Use QualityCoverage for denominators independent of the status slicer. No joins between the two reporting areas. No row-level held data, private source paths or superseded versions in either export.

## Refresh controls

1. Run the [analytical pipeline](analytical_methodology.md) against the pinned local release. Confirm the reconciliation report and passing tests correspond to the current run.
2. Parameterize the local export directory. In Power Query select the seven named CSVs individually, promote headers once, preserve UTF-8 and explicitly type ISO dates, identifiers and decimal values using a dot decimal locale. Do not infer percentages, multiply fractional rates or fill blanks. Do not combine all CSVs in the folder.
3. Test dimension uniqueness, required fact keys, anti-joins, duplicate bank-months and membership. Verify status sums and all source, date and unit restrictions. Block refresh on drift. Hide identifiers from ordinary visuals and keep access local.
4. Retain SQL as the authority for eligibility, lineage, source conflicts, population construction and benchmark control totals. Use proposed DAX for filter-responsive display. Validate the unfiltered month views against Q07, Q15, Q18, Q20 and Q21. Show blanks for missing dates, zero denominators and unsupported windows. Recheck date range and cohort after any approved release change.
