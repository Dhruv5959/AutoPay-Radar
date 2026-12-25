# Phase 05B analytical contract

## Execution

Use the existing Windows virtual environment, isolated project server and reviewed inputs from [Phase 05A](phase_05a_mysql.md). From the project root run these commands in order. Stop on any failure and treat earlier exports as stale until all checks pass.

```powershell
.\.venv\Scripts\python.exe -m src.mysql_local start
.\.venv\Scripts\python.exe -m src.business_analysis
.\.venv\Scripts\python.exe -m src.run_eda
.\.venv\Scripts\python.exe -m pytest -q --junitxml=reports/analytical_outputs/test_results.xml
```

The first analysis command validates the full master release, rechecks the MySQL data in a read-only transaction and executes the annotated query collection. No new schema objects are needed. For manual inspection select autopay_radar in the existing console and source the individual files in sql/business_analysis or reports/Phase_05B_SQL_Reference.sql. The second command runs all notebook cells and renders private charts. The test suite checks the exported artifacts, so generate them first.

Keep the annotated SQL format intact. Each block starts with six comment lines for ID and question, stakeholder, input, eligibility, method and limitation. Terminate each standalone SELECT or WITH query with one semicolon. The catalog checks the inventory before execution. The consolidated reference, analytical CSVs and validation JSON are generated. Edit the source queries. Preserve historical reports separately when changing releases.

## Populations

- **Inventory** counts active physical source rows by filename month, including records whose headings disagree. A confirmed date still requires row-level checks. Excluded versions remain in Excel and DuckDB only.
- **Eligible cross-section** uses one verified, structurally sound, numerically valid and identity-approved observation per bank and reporting month. Unresolved records are never imputed. Eligible periods are actual calendar months.
- **Fixed panel** requires one eligible observation in each of all five consecutive verified months. Membership from the existing flag is checked independently against the intersection. Only this panel supports five-month stability comparisons.
- **Adjacent matches** require the same bank key in both consecutive months. The paired population can differ from the fixed panel. Changing-population movement compares two independent monthly lists. Its difference from the paired movement measures sensitivity to membership, without attributing a cause.
- **Coverage gaps** use the cross product of ever-eligible keys and eligible months. These are gaps in availability. They do not identify missing attempts, inactive banks or a market denominator.

Provisional means no hard validation failure but insufficient source or identity evidence. Quarantine includes structural, numerical, duplication, date conflict and file-level holds. Reasons overlap. Unknown units and pending reuse occur even on rate-eligible rows. Neither establishes permission to compute attempts, weight rates or publish.

## Estimation and controls

All means give each observed bank equal weight within a month. Pooled distributions represent bank-months and give longer series more observations. A monthly peer mean excludes the bank itself. The balanced reference includes the bank if it belongs to the panel. Rank ties share positions. Approval uses competition ranking, declines use dense ranking. Monthly rank is descriptive, with one row per bank. Approval change ranks use ten decimal places in percentage points to avoid spurious ties or differences from binary precision. If no movement qualifies, the directional rank stays blank.

SQL uses exact adjacent-date joins for changes and checks endpoints for rolling windows on unique month keys. Pandas independently reindexes each bank to month starts before shifting. The first two observations and all windows containing gaps are blank. A streak compares two strict changes over three months. Overlapping windows are dependent.

Rates are decimal fractions, percentage-point changes multiply the difference by 100, and relative changes divide by the prior fraction. Null and zero baselines leave relative change unknown. Do not add rates across months. A decline share divides each component by BD plus TD within a bank before averaging valid shares. Structural dependence between the three outcomes precludes interpreting their correlations as causal effects.

Population standard deviation describes only the observed set. Mean minus one population SD tests ranking sensitivity under a fixed variability penalty. It is neither a confidence bound nor a forecast. No significance test treats observations from the same banks as independent.

Row reconciliation allows 0.02 percentage points plus a 0.0000000001 point numerical guard. Master-level comparisons retain Phase 05A tolerances. Analytical comparisons require matching keys, null locations and labels with absolute numeric tolerance 1e-9. Q01, Q02, Q03 and Q13 use floating-point division to preserve shares beyond default decimal division precision. A changed period range, cohort or eligibility regime requires revalidation of constraints, interpretations, chart annotations and reports before reuse.

## Exclusions

No verified volume units or consistent attempt denominators are available. Q22 inspects permission flags only. Withhold volume sums, weighted rates, estimated outcomes, Pareto and cumulative decline contributions, volume mix decomposition and volume scatter plots. Rates do not count customers, establish financial loss, assign responsibility or predict future outcomes. Keep data, reports, notebook and charts local.
