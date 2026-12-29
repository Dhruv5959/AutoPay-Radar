# AutoPay Radar · 06E learning guide

**Private practice · January 2025 to November 2026.** A small business asks whether approval improved for the same banks and whether the improvement lasted. Use the [06E release](../reports/Current_Analytical_Release.md) for historical context. Assess the business’s own collections separately using its payment records.

## Start here

1. Select `autopay_radar` in MySQL Workbench. Run the [10 SQL questions](../sql/AutoPay_Radar_Core_10_Queries_06E.sql) one at a time. Q9 has two result grids. The [original eight](../sql/AutoPay_Radar_Core_8_Queries_06E.sql) are preserved.
2. Open [Phase 3C](../powerbi/Phase_3C/AutoPay_Radar_3C.pbip). Run the [20 essential measures](../powerbi/dax/AutoPay_Radar_Core_20_Measures_3C.dax) in DAX Query View without updating the model. Start with **All eligible**, all dates and all banks.
3. Check the population first. Python validated the mandate execution workbooks and produced the [06E master](../releases/06E/data/processed/AutoPay_Radar_Master_2025_2026.csv). Of 1,150 active rows, 1,045 qualify for rates (90.87%), 101 are provisional and 4 are quarantined. Each eligible bank-month has equal weight. A missing observation stays blank.

## Practise in order

| SQL | Business question | Core DAX | What to check |
|---|---|---|---|
| Q1 | Data reliability | 01–05 | Reconcile the three statuses to all active rows. |
| Q2 | Monthly data coverage | 01–05 | Keep all 23 file months. |
| Q3 | Overall and monthly payment performance | 06–11 | Overall approval 23.58%, business decline 75.60%, technical decline 0.82%. |
| Q4 | Comparable bank rankings | 12–13, 16 | Rank the 34 banks with all 23 months. |
| Q5 | Changing bank participation | 17–20 | Compare the changing list with the same banks in both months. |
| Q6 | Approval movement | 17–20 | Count increases, decreases and ties. Never skip a missing month. |
| Q7 | May 2025 improvement investigation | 06–07, 17–20 | All 39 original banks improved. Approval rose from 18.39% to 25.76%. |
| Q8 | Consistency and performance | 12–15 | Low volatility can accompany low approval. Check both. |
| Q9 | Approval deterioration analysis | 07–09, 17–20 | Use the same bank pairs for all three changes. Read negative contributions as offsets. |
| Q10 | Sustainability of improvement | 06–07, 10–11 | Follow the original IDs. Recalculate both reference means for the banks visible at each checkpoint. |

**Optional DAX practice.** The core measures supply rates, prior months and matched approval. The [two case study queries](../powerbi/dax/AutoPay_Radar_Optional_Q9_Q10_3C.dax) apply the matched bank list to business and technical declines and follow the original IDs beyond May. The **Original 39** filter alone ends in May 2025. No additional measures are required.

## Five ways to think about the data

- **Descriptive** asks what happened. Q3 summarises observed rates.
- **Diagnostic** asks what moved alongside the change. Q9 separates decline categories without claiming a cause.
- **Comparative** asks how results differ on a fair basis. Q5 compares two ways of selecting banks.
- **Cohort** analysis follows a group defined at the start. Q7 identifies banks observed throughout January–May 2025.
- **Longitudinal** analysis tracks change over time. Q10 revisits those banks at seven dates.

## Two results to explain aloud

- **Q9.** In March 2026 approval fell 1.34 percentage points (pp). Business declines rose 1.57 pp while technical declines fell 0.23 pp. Check the [monthly results](../reports/core_06e/Q9_monthly.csv) and [bank ranks](../reports/core_06e/Q9_banks.csv). Small net changes can produce huge ratios.
- **Q10.** In November 2026, 34 of 36 observable banks were above April 2025. Three original banks were unavailable. The group kept 42.67% of its original mean gain. The [checkpoint results](../reports/core_06e/Q10_checkpoints.csv) also show 43.16% for the 35 banks present on all seven dates.

Volume units and reuse rights remain unverified. Keep results local. Rates alone cannot establish customer counts, guaranteed collections or lost revenue.
