# Proposed KPI and DAX inventory

Design specifications for Phase 06 review. No measures have been installed or executed in Power BI. Each item below defines the intended filter behavior, calculation and SQL acceptance reference. The proposed formulas use the [export model](proposed_data_model.md). Show percentages to two decimals unless an extra decimal is needed for a small rate. Display differences as signed percentage points.

| ID and proposed measure | DAX design | Scope and SQL control |
| --- | --- | --- |
| M01 Observations | COUNTROWS(FactExecution) | Current eligible cells, Q07 |
| M02 Banks | DISTINCTCOUNT(FactExecution[bank_id]) | Distinct reporting banks, never sum monthly counts, Q07 |
| M03 Approval | AVERAGE(FactExecution[approval_rate]) | One month or an explicitly pooled distribution, Q07 |
| M04 Median approval | MEDIAN(FactExecution[approval_rate]) | One month, Q07 |
| M05 BD | AVERAGE(FactExecution[bd_rate]) | One month, Q07 |
| M06 TD | AVERAGE(FactExecution[td_rate]) | One month, Q07 |
| M07 Panel approval | CALCULATE([Approval], FactExecution[in_balanced_cohort] = 1) | One month with the fixed panel, Q20 |
| M08 Panel change pp | Compare M07 with the exact previous month via CALCULATE, REMOVEFILTERS on DimDate and EDATE of the selected month start. Multiply the difference by 100 only if both months have the same complete panel. | One month, Q21. Return BLANK for incomplete pairs or multiple selected months. |
| M09 Peer gap pp | Remove DimBank filters, exclude the selected bank ID, recompute M03, subtract from the selected rate and scale by 100. | One bank and month with at least one other eligible bank, Q09 |
| M10 Approval rank | RANKX over all distinct eligible bank IDs within the month, descending M03 with Skip ties. Exclude blank rates. | One bank and month. Clear bank filters for the ranking universe, Q09 |
| M11 Panel mean | Average five monthly approvals for one fixed-panel bank after checking five distinct month starts. | Locked five-month window, Q15 |
| M12 Volatility pp | STDEVX.P across the five monthly rates for one panel bank, times 100. | Require M11 coverage, Q15 |
| M13 Adjusted score | M11 minus M12 divided by 100. | Sensitivity only, Q15 |
| M14 TD share | AVERAGEX(FactExecution, DIVIDE(FactExecution[td_rate], FactExecution[bd_rate] + FactExecution[td_rate])) | Filter to panel for Q18. Use the equivalent BD numerator for BD share. |
| M15 Matched change pp | Build the INTERSECT of bank keys for selected and preceding calendar months. AVERAGEX the individual differences times 100 over that set. | Q10 and Q21. For one bank, require both months. Apply the same pattern to BD and TD. |
| M16 Trailing approval | For each eligible bank, evaluate the current and prior two calendar months. Retain exactly three observations per key and average the three rates, then average eligible bank means. | Q16. Fixed panel on trend pages. Blank before three months. |
| M17 Matched banks | COUNTROWS of the M15 intersection. | Apply the panel flag for fixed comparisons, Q21 |
| M18 Higher banks | COUNTROWS of M15 keys with strictly positive approval difference. | April–May pair, Q12 |
| M19 Median change pp | MEDIANX over the same per-bank percentage-point differences as M15. | Fixed April–May pair, Q12 |
| M20 Active | SUM(QualityCoverage[active_rows]) | File inventory only, Q02 |
| M21 Usable share | DIVIDE(SUM(QualityCoverage[rate_eligible_rows]), [Active]) | Recompute across selected file months, Q01–Q02 |
| M22 Status records | SUM(QualityCounts[records]) | File and status context, Q02–Q03 |
| M23 Affected | SUM(QualityIssues[affected_rows]) | One code and status. Suppress totals across codes, Q04 |
| M24 Verified share | DIVIDE(SUM(QualityCoverage[confirmed_rows]), [Active]) | Inventory evidence only, Q02 |
| M25 Replacements | SUM(QualityCoverage[replacement_rows]) | Selected filename months, Q02 |
| M26 Monthly spread | MAX and MIN of eligible approval_rate as separate endpoints | Monthly only, Q07 |
| M27 TD rank | Dense descending RANKX using the same eligible universe as M10 and M06 | Monthly only, Q09 |

Use an explicit single-month guard for monthly cards. A month with no facts displays blank. For relative movement use DIVIDE of the paired difference by its prior bank rate, with no alternate result. For three-month BD and TD apply M16 to each rate. Use the exact fixed-panel membership at refresh, never recalculate it from a slicer. Do not create volume, customer, loss, concentration or forecasting measures for this release.
