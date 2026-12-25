# Dashboard requirements • review specification only

All proposed performance visuals use the eligible fact. Fix the default comparison to the five-month panel. Clearly label any switch to the full changing list. Always show observation counts and calendar scope in subtitles or tooltips. See the [measure inventory](proposed_dax_measures.md) and [model](proposed_data_model.md). Each Q identifier is a control query in sql/business_analysis. No Power BI report has been built.

## 1. Executive overview

| Question and audience | Visual and fields | Source and measures | Filter and interaction | Decision and limit |
| --- | --- | --- | --- | --- |
| What are the current rates and breadth, executives? | Cards for reporting_month, bank_id, approval_rate, bd_rate, td_rate | v_rate_eligible Q07, M01–M06 | One verified month, show counts with rate tooltips | Monitor reported outcomes. Equal bank weights. |
| How does the same group move, executives? | Line and change card using year_month, in_balanced_cohort, approval_rate | v_balanced_cohort Q20–21, M07–M08, M16 | Full fixed panel, select one point for the card | Detect breaks. No interpolation or inferred future trend. |
| What portion of listed rows can we use, governance? | Coverage strip by filename_month and counts | v_monthly_coverage Q02, M20–M21 | Independent inventory context, navigate to page 5 | Assess evidence. File months can be disputed. |
| How are outcomes split, operations? | Grouped columns with outcome rates and month | v_balanced_cohort Q20, M03, M05, M06 | Fixed panel, click month for detail | Compare components. Avoid forcing totals to 100%. |

## 2. Bank benchmarking

| Question and audience | Visual and fields | Source and measures | Filter and interaction | Decision and limit |
| --- | --- | --- | --- | --- |
| Who leads and trails, relationship managers? | Ranked matrix with bank_name, approval_rate, reporting_month | v_rate_eligible Q09, M03, M09, M10, M26 | One month, preserve ties, drill through by bank_id | Select cases to review. A single rate cannot certify quality. |
| Are rankings stable, risk analysts? | Scatter of mean and SD, bank_id as detail | v_balanced_cohort Q15, M11–M13 | Lock all five dates, hover for raw and adjusted rank | Test penalty sensitivity. Five observations only. |
| How has a selected bank moved, analysts? | Detail pane with year_month, bank_name, rates and prior change | v_rate_eligible Q10, Q16, M03, M05, M06, M15, M16 | Drill through by key, retain all periods with gaps, back action | Review history. No change across a gap or peer filtering to self. |

## 3. Decline intelligence

| Question and audience | Visual and fields | Source and measures | Filter and interaction | Decision and limit |
| --- | --- | --- | --- | --- |
| How large are BD and TD, operations? | Separate zero-based lines by year_month, bd_rate, td_rate | v_balanced_cohort Q20, M05–M06 | Fixed membership, point tooltip with n | Investigate shifts. Separate scales must be labelled. |
| What share of declines is technical, monitoring? | TD share columns with BD complement tooltip | v_balanced_cohort Q18, M14 | Panel, month hover, exclude zero total declines | Compare composition. Each bank receives one vote. |
| Where is deterioration concentrated in rates, triage team? | Bank matrix with bank_name, td_rate, bd_rate, month | v_rate_eligible Q09–10, Q17, M05, M06, M15 variants, M27 | One month, sort positive TD changes, drill to bank | Review unusual movements. Suppress volume concentration and fault attribution. |

## 4. Performance investigation

| Question and audience | Visual and fields | Source and measures | Filter and interaction | Decision and limit |
| --- | --- | --- | --- | --- |
| Did each bank improve, assurance? | Scatter by bank_id with April and May approval and parity line | v_balanced_cohort Q10, Q12, M03 at two fixed dates, M17–M18 | Lock April and May, hover for both values | Inspect breadth. Rounding matters near parity. |
| How large is the shift, methods team? | Histogram of paired approval differences with median reference | v_balanced_cohort Q12–13, M15, M19 | Locked panel, disconnected one-point bins, tooltip count | Inspect clusters. Similarity cannot establish a change in policy. |
| Does selection affect the headline, executives? | Matrix of month, bank counts, changing, adjacent and fixed deltas | v_rate_eligible Q20–21, M03 difference, M08, M15, M17 | Select adjacent periods, show entries and exits in detail | Check robustness. The three populations overlap. |

## 5. Data quality and methodology

| Question and audience | Visual and fields | Source and measures | Filter and interaction | Decision and limit |
| --- | --- | --- | --- | --- |
| Which files are usable, data stewards? | Stacked columns by filename_month, validation_status, records | v_monthly_coverage Q02–03, M20–M22 | Inventory slicer, cross-filter status counts only | Prioritize recovery. Never use file dates for rates. |
| Which issues need review, engineering? | Horizontal bars by issue_code and validation_status | v_master Q04, M23 | Release-wide, filter by status only, disable month link | Review exceptions. Counts overlap. |
| What evidence supports each month, auditors? | Matrix with filename_month, active_sources, heading_matches, confirmed_rows and replacement_rows | v_master and v_monthly_coverage Q02, M24–M25 | File selection with version evidence tooltip | Identify replacements. Hash and row tracing remain in the private source register. |
| How are metrics defined, report consumers? | Methods panel with selected metric, population, unit and exclusions | v_rate_eligible and v_master controls Q08, Q22, M01, M21 with static definitions | Help action on each page, independent of bank selection | Prevent denominator mistakes. No volume or causal claims. |

Use navy headings, teal approval, amber BD and red TD with direct labels and marker differences. Preserve a zero baseline on bars. Show filters and missing values explicitly. Test keyboard navigation, focus order, contrast, exported row restrictions and empty selections before any later release.
