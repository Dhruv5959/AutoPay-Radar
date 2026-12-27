# AutoPay Radar · 06D learning guide

**Private practice · January 2025 to October 2026.** A small business wants to know whether reported AutoPay approval improved for the same banks. These historical figures give context. A merchant needs its own attempt history to assess its collections.

## Follow one observation

NPCI Top 50 Remitter Banks **Mandate Execution** workbooks → Python validation → [v3 master](../excel/AutoPay_Radar_Master_2025_2026_v3.xlsx) and matching CSV/Parquet → MySQL views and Power BI reporting exports. The [06D Power BI project](../releases/06D/powerbi/AutoPay_Radar_06D.pbip) reads local exports and release files. The private Streamlit app reads the verified snapshot separately. Its demo uses fictional data.

Each active row is a source slot. A usable row represents **one bank in one confirmed month**. Python checks the workbook period, duplicate evidence, bank identity and rates. It preserves conflicting records. Of 1,100 slots, 857 qualify for rates (77.91%), 89 are provisional and 154 are quarantined. February, May and July 2026 have zero coverage and blank performance. Never bridge these gaps for monthly changes.

## Practise in this order

Select `autopay_radar` in MySQL Workbench. Run one [core SQL question](../sql/AutoPay_Radar_Core_8_Queries_06D.sql) at a time. Run the [20-measure query](../powerbi/dax/AutoPay_Radar_Core_20_Measures_06D.dax) in 06D DAX Query View without updating the model. Use all dates and clear bank filters for the baseline.

| SQL questions | Measures to use | Check |
|---|---|---|
| Q1–2 · Eligible share and weakest months | 1–5 · inventory and coverage | Keep all 22 file months. |
| Q3 · Overall and monthly outcomes | 6–11 · population, rates and counts | Choose All eligible. |
| Q4 · Comparable bank ranking | 12–13, 16 · bank mean, months and rank | Use 34 banks with all 19 observed months. |
| Q5–7 · Participation, direction and May 2025 | 17–20 · prior rate, change and matched banks | Count changes by sign. Choose Original 39 for Q7. |
| Q8 · Approval and stability | 12–15 · bank mean, months, volatility and peers | Compare each bank against both panel means. |

## Three findings to explain

1. **Outcomes.** Across eligible rows, approval averaged 23.70%, business decline 75.53% and technical decline 0.77%.
2. **Membership.** In November 2025 the changing list rose 0.734 percentage points (pp). Among 42 matched banks, approval fell 0.210 pp.
3. **Comparability.** All 39 banks reporting throughout January–May 2025 improved from April to May. Mean approval rose from 18.39% to 25.76% (+7.37 pp). The cause remains unknown.

**Why four averages?** Giving each of 857 rows one vote yields 23.70%. Averaging 19 monthly means gives each month equal influence (23.84%). Averaging 56 bank means gives a short history the same influence as a long one (22.70%). Restricting to the 34 complete histories changes membership to 646 rows (24.72%).

**Limits.** Volume units and reuse authorization remain unverified throughout. Keep results local. Never convert these rates into transaction counts, customers, guaranteed collections or revenue losses. See the [release index](../reports/Current_Analytical_Release.md) for evidence.
