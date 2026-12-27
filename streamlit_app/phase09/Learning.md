# AutoPay Radar · A practical guide for Dhruv

Start with the [planner](http://127.0.0.1:8503/planner). Choose a hypothetical gym, enter 1,000 attempts and 80% approval, save the plan, then duplicate it and raise the assumption to 85%. The extra 50 approvals are a mathematical difference between plans. A manager would need separate operational evidence to assess whether the change is attainable.

## Walk through the implementation

| User problem | Feature and code | Why it matters |
|---|---|---|
| “How many attempts could be approved?” | [Quick planner and goals](public/radar/business.py) | A business can plan before it has detailed bank records. |
| “What if my customer mix differs?” | [Distribution and scenarios](public/radar/planner.py) | Merchants can test sensitivity using their own shares. |
| “How much history supports this assumption?” | [Matched portfolio](public/radar/benchmarks.py) | Common dates preserve simultaneous bank movements. |
| “How do banks compare?” | [Dashboard, profiles and performance groups](public/radar/performance.py) | Shows the observation count and separates level from consistency. |
| “Did a changing mix distort last month's comparison?” | [Declines and quality](public/radar/investigation.py) | Compares adjacent matched changes with changing-list results. |
| “How many obligations are represented by these retries?” | [History analysis](public/radar/imports.py) | Separates operational attempts from underlying obligations. |
| “Can I cover all debits on time?” | [Cash flow engine](public/radar/consumer.py) | A positive closing balance can coexist with shortages earlier in the month. |
| “What changes if one date moves?” | [Safety, due dates and fees](public/radar/safety.py) | A change can affect later obligations. The whole schedule must be replayed. |
| “Can I examine the assumptions later?” | [Reports](public/radar/reports.py) | Excel provides calculation context and CSV provides the summary. |

### Streamlit and session state

Streamlit runs Python from top to bottom after a widget action. The router registers callable pages and renders the selected one. Session state stores a draft, a last calculated snapshot and up to three saved plans. The app deep-copies plans so edits do not change previous comparisons. A revision number gives inputs new widget keys when resetting or loading a saved plan. The form for adding events batches edits. Clear My Data clears the current app session and rotates keys. The generated public frame is the only shared data cache. User uploads and financial inputs never enter that cache.

Read [main.py](public/radar/main.py) and follow the selected page from its route to its rendering function. Look for the private launcher passing its own loader into the shared interface. That direction lets the standalone directory run without access to the local reader. If historical data is unavailable, the manual inputs still work.

### Business arithmetic

Let N be attempts and A be an approval fraction. In [business.py](public/radar/business.py), rate converts percentages once. The inputs 50%, 30% and 20% with rates of 80%, 70% and 90% give 0.50 × 0.80 + 0.30 × 0.70 + 0.20 × 0.90 = 0.79. Expect 790 approvals and 210 declines per 1,000 attempts. That outcome depends on the merchant's mix. Publicly reported bank volumes have unresolved units and play no role in the weights.

```python
# Inside plan, w and a are exact fractions.
approved += w*a
# Make the two displayed counts add to n.
yes,no = allocate(n,[approved,1-approved])
```

Hamilton allocation floors the ideal counts then gives leftover attempts to the largest fractional remainders. Input order breaks ties. Three equal banks sharing ten attempts receive 4, 3 and 3. Keep fractional expectations for the rate calculation so rounding does not move the underlying rate. Business and technical rates remain unavailable if the merchant only supplies approval. If all are present, the total may differ by 0.02 percentage points for source rounding.

A change from 75% to 85% means 10 percentage points and a relative increase of 10 ÷ 75 × 100 = 13.33%. On 2,000 attempts the difference is 200. When the starting rate is zero, relative improvement is undefined. Reverse planning with a goal of 800 at 80% requires ceiling(800 ÷ 0.80) = 1,000 attempts. This is a capacity calculation. Actual retry decisions require the provider's rules.

### Historical portfolio and visualization

Read [benchmarks.py](public/radar/benchmarks.py). Build a matrix with one row per calendar month and one column per selected bank. Keep the intersection of eligible dates. Dot product means multiply corresponding values and sum them.

```python
# A month contributes only if every active bank has an eligible rate.
matched=values.iloc[:,active].dropna()
series=matched.dot([float(weights[i]) for i in active])
cutoffs=np.percentile(series,[25,50,75],method="linear")
```

NumPy sorts the monthly portfolio and uses the fractional index (n − 1) × p. At index 1.25 use 75% of value 1 and 25% of value 2 with zero-based indexing. Two banks alternating between 10% and 90% in opposite directions give exactly 50% every month with equal weights. Averaging their separate low percentiles would incorrectly imply a 10% low case. For an even number of shared dates the contribution table averages the two middle portfolio rows, so the contributions reproduce the portfolio median.

Fewer than six observations withhold a historical scenario. Six through eleven are exploratory. Twelve or more are standard. These are coverage choices. Population standard deviation measures dispersion using the number observed as denominator. With a single observation the app suppresses volatility. Interquartile range is the 75th percentile minus the 25th.

[Plotly](public/radar/charts.py) uses one trace per series. Shared x coordinates align hover information. Blank calendar rows and disabled gap connections preserve the elapsed time. Scatter reference lines come from the whole peer panel. Highlighting one bank changes its emphasis while preserving the benchmark.

### Imports and retries

[files.py](public/radar/files.py) bounds input size and structure before building a DataFrame. CSV uses UTF-8 and XLSX uses a restricted read-only workbook. Column mapping turns user headers into template names. Dates, amounts, statuses, unique IDs and retry order undergo separate checks. Review the first 20 rows and the validation report before confirming. Sanitizing exports prevents untrusted cell text from becoming a spreadsheet formula.

For one success, two failures, one pending and one unknown, the approval rate is 1 ÷ 3 = 33.33%. The two open or unknown outcomes stay visible outside the denominator. A ₹500 failure followed by a successful retry on the same ID gives ₹1,000 attempted, ₹500 successful, ₹500 failed and one ₹500 obligation. Only complete, consistent histories support an obligation value. Approval alone cannot establish settlement. Aggregate NPCI execution reports do not identify individual customers, their available balances or the cause of a decline.

### Balance simulation

Convert rupees to integer paise before arithmetic. The default order processes AutoPay, then expenses, then income. Credits-first moves income to the front. Preserve entry order for ties. A day beyond the month length moves to month end. Run three paths simultaneously.

```python
# full includes all debits, including ones the simulated ledger will skip.
full+=delta
if kind!="PLANNED_EXPENSE":
    auto+=delta
buffer=max(buffer,-full)
auto_buffer=max(auto_buffer,-auto)
# Only affordable debits affect the spendable balance.
shortage=max(0,-(balance+delta))
if not shortage:
    balance+=delta
```

With ₹10,000 opening, ₹12,000 EMI, ₹5,000 rent, ₹30,000 salary and ₹2,000 insurance, the spendable path is ₹10,000 → ₹5,000 → ₹35,000 → ₹33,000. The fully paid path reaches −₹7,000 before salary. Adding ₹7,000 at opening makes every payment possible. The skipped EMI remains outstanding in full. Readiness is 2 ÷ 3 = 66.67%. Expenses have a separate shortfall classification. If no AutoPay is scheduled, readiness is inapplicable.

The date simulator replays all events for each candidate day. A payment can displace another, so inspect the new difficulties column as well as the total. With two bounces and user-entered charges of ₹500 and ₹400 each, potential fees equal 2 × (500 + 400) = ₹1,800.

## Practice independently

1. Enter ten attempts across three equal shares and reconcile the allocated counts by hand.
2. Compare a 0% current rate with a 10% target. Explain the difference between additional approvals and relative improvement.
3. Use two banks with missing months and identify exactly which dates entered the portfolio percentiles.
4. Download the example history and add one retry. Change its amount and explain why obligation values become unavailable.
5. Move salary onto the EMI day and compare both orderings. Add a planned expense and reconcile both buffers.
6. Inspect an automated test before running it. Predict its result and add a test for a duplicated ID with a conflicting status.

## Interview questions and answers

1. **What is the unit of business analysis?** A payment attempt. Multiple attempts can relate to one obligation.
2. **Why ask for attempts instead of customers?** Customer counts do not specify retries or the number of obligations.
3. **Why use merchant weights?** They encode the expected allocation of that merchant's attempts.
4. **Why exclude reported volume weights?** Comparable units and magnitude have yet to be established.
5. **Why reject a 98% mix?** The missing 2% has no declared bank or assumption.
6. **Why use largest remainders?** It preserves the integer total while allocating leftover units to the largest fractions.
7. **What if the decline split is unknown?** Calculate total declines from approval and leave the categories unavailable.
8. **Why allow rounding tolerance?** Independent reported percentages may round slightly away from 100%.
9. **How do percentage points differ from percent growth?** Points subtract percentages. Relative growth divides the difference by the starting value.
10. **Why round up when reverse planning?** A fractional attempt cannot meet a whole-attempt planning target.
11. **How is a balanced panel built?** Keep banks with eligible observations in every required verified month.
12. **How does a matched pair differ?** It needs eligibility on just the two dates being compared.
13. **Why preserve a blank calendar date?** It prevents a two-month movement being labelled a monthly change.
14. **Which historical rate is the base?** The median of matched monthly portfolio rates.
15. **What does the low case represent?** The empirical 25th percentile under the selected mix.
16. **Why avoid independent bank quartiles?** They can combine observations that never occurred together.
17. **What is limited history?** Six through eleven matched months, marked exploratory.
18. **What is interquartile range?** The distance between the 75th and 25th percentiles.
19. **Why use population volatility?** It describes the observed period itself using every observed value.
20. **Why keep the reference stable?** A selected bank needs an independent peer population for meaningful positioning.
21. **What creates population bias?** Entrants and departures can shift a list mean even when continuing banks stay constant.
22. **What is the completed denominator?** Successful plus failed attempts. Pending and unknown remain visible separately.
23. **How do you identify a recovery?** Link a later observed success to an earlier failure on the same ordered payment ID.
24. **When do you suppress obligation values?** When identifiers, completeness, ordering, consistent amounts or reliable outcomes are missing.
25. **What is the distinction between attempted and obligation value?** Attempts count retries. Obligation value counts each validated payment ID once.
26. **Why use integer paise?** It avoids binary rounding errors in repeated money arithmetic.
27. **Why can a positive closing balance hide a bounce?** Income may arrive after a debit was due.
28. **How is the opening buffer derived?** Take the absolute size of the deepest negative fully paid balance, floored at zero.
29. **Why run a separate fully paid path?** Skipping uncovered debits in the cash simulation would understate total funding needs.
30. **What if the same-day order changes?** Earlier credits can cover payments that would otherwise be skipped.
31. **How does a planned expense differ from AutoPay?** An uncovered expense remains unfunded and does not count as a bank bounce.
32. **What if an EMI falls on February 31?** Move it to the actual last day of February and display the adjustment.
33. **Why replay every candidate day?** Each payment affects funds available for later events.
34. **How is privacy isolation tested?** Run the public directory alone, inspect its contents and verify that a second browser context has an empty session.
35. **How are tests independent?** Compare calculations with hand-worked examples, standard library statistics, saved SQL results and the original historical release.
36. **Why combine browser and Python testing?** A correct calculation can coexist with a stale browser selection or a broken download.
37. **What does a Streamlit callback do?** It changes session state before the next render so the page uses the updated choice.
38. **Why keep calculations outside Streamlit?** Pure functions are easier to verify against known inputs and reuse across editions.
39. **How would you defend the limits of this project?** Explain that observed rates describe historical groups and household readiness describes a supplied schedule. Neither guarantees a payment.
40. **What would you demonstrate first?** Calculate one simple plan, compare it with a second assumption and trace the change through the formula and exported report.
