# AutoPay Radar · Synthetic practice files

All amounts are in Indian rupees. All examples are fictional. Real bank names are labels in the supplied examples. No historical banking observations were used to generate any outcome. The industry labels are examples only.

## Payment History Analysis

Upload **one format per exercise**. Each CSV contains the same observations as its XLSX. Review the preview, keep **Synthetic demonstration data** selected, confirm **I supplied the complete attempt history for each obligation**, then choose **Analyse accepted rows**. A new confirmation replaces the previous analysis. Removing the file clears its results.

| Payment history | Attempts | Completed | Approved | Obligations | Recovered | Unresolved |
|---|---:|---:|---:|---:|---:|---:|
| Coaching_Payment_History | 34 | 30 | 14 (46.67%) | 24 | 4 (₹13,500) | 10 |
| Gym_Payment_History | 4,791 | 4,722 | 3,438 (72.81%) | 4,027 | 506 (₹7,50,994) | 589 |

Start with coaching. Ten first attempts and four retries succeeded. Of the ten unresolved payments, six ended in failure and four were pending or unknown. Only successful and failed attempts enter the approval denominator. Failed attempts can repeat. An approval alone cannot establish settlement.

The 3 coaching and 70 gym review rows have unknown outcomes or unclassified failures. They stay in the import. A recovery requires a consistent amount, consecutive attempt numbers starting at 1, chronological dates and a final success after failures. Use a new payment ID for every separate obligation.

## AutoPay Safety Check

Open **Import a schedule** and choose **Household_AutoPay_Schedule** in either format. Select **November 2026** or use the suggested switch. Confirm **Replace schedule with accepted rows**. Enter **₹10,000** as opening cash and run the check. Toggle the same-day order and run again.

| Order | Paid | Bounces | Unpaid AutoPay | Unfunded expenses | Closing cash | Extra funds for all debits |
|---|---:|---:|---:|---:|---:|---:|
| Debits first | 5/7 | 2 | ₹18,000 | ₹0 | ₹2,000 | ₹16,000 |
| Income first | 6/7 | 1 | ₹12,000 | ₹25,000 | ₹21,000 | ₹16,000 |

The simulation skips unaffordable debits without an automatic retry. Moving the bike EMI to after salary is a useful due-date exercise. Fees are separate assumptions.

## Reference and limits

**Expected_Results.xlsx** is a reference only. Open it separately to compare totals, monthly and bank results, and both household ledgers. It contains fixed input summaries and formulas for derived results. It does not refresh from edited imports.

The supplied coaching and household CSVs were retained. The supplied gym file had 5,473 attempts. A deterministic selection (seed 306) removed 481 one-attempt, 75 two-attempt and 17 three-attempt obligations in full. Two single successes per month were changed to pending and one to unknown for practice. No retry chain was cut.

Use anonymous references. The limits are 5,000 rows, 20 columns and 2 MiB per file. Use one plain Excel worksheet or UTF-8 CSV. **Clear My Data** resets the active session. Downloaded files remain on your device.
