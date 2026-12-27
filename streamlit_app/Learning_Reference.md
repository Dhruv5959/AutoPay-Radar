# AutoPay Radar · Streamlit learning reference

Start with [the public entry point](public/app.py). Trace a click from the [router](public/radar/main.py) into [a dashboard view](public/radar/performance.py), down to the [analytical functions](public/radar/metrics.py), then back to the [chart layer](public/radar/charts.py). Use the generated demo for interview practice.

## Reading the implementation

A Streamlit widget interaction reruns the script. The entry point caches only the deterministic simulation. A new Workspace builds its eligible rows, calendar and balanced peer group. A callable for each route is registered with st.Page. st.navigation runs the selected callable. This keeps inactive charts out of the render path.

A browser session has its own state. A widget key identifies the visible control. A separate saved value keeps a selection after that control disappears on another page. The callback copies the choice before the next render. When a user resets filters the application discards saved selections and restores the visible defaults. Session filters are independent of the release-wide quality calculations.

The public entry point imports the generator. The separate local launcher adds the reusable package to its own import path and passes a verified reader into the same interface. That dependency direction lets a standalone public copy run without any path back to the source release. The private historical follow-up is provided as an extra callable only to the local version.

## Ten functions to explain in an interview

| Function | What to explain | A question to practise |
|---|---|---|
| [generate](public/radar/demo.py) | A fixed NumPy seed ties together common movement, institution variation, holds and rotating membership. | Why generate outcomes in integer basis points? |
| [run](public/radar/main.py) | Creates the workspace, registers callable pages and dispatches one route. | What is recomputed after a click? |
| [Workspace.filters](public/radar/main.py) | Applies dates, cohorts and optional banks while retaining an independent panel. | Which filters affect the coverage denominator? |
| [validate](public/radar/metrics.py) | Rejects inconsistent release keys, missing eligible rates, invalid ranges or totals. | Why can a held row have a missing rate? |
| [balanced](public/radar/metrics.py) | Keeps institutions reporting on every required date. | How would a membership change affect ranking? |
| [profiles](public/radar/metrics.py) | Computes institution means and population SD. | Why suppress single-month volatility? |
| [benchmarks](public/radar/metrics.py) | Uses the mean or median of complete bank summaries. | How do you prevent a bank from becoming its own benchmark? |
| [comparison](public/radar/metrics.py) | Finds dates common to all selected banks. | Which population answers a fair two-bank comparison? |
| [changes](public/radar/metrics.py) | Compares the same banks across adjacent months and measures the changing-list result separately. | How can the two changes have opposite signs? |
| [scatter](public/radar/charts.py) | Uses fixed peer cutoffs, four shaded regions, hover details and independent highlighting. | What do both axes measure? |

## Worked examples from the implementation

The following excerpts use the same variable names as the application. Rates in this layer are on a 0–100 scale. Source fractions are multiplied by 100 once in the local adapter.

```python
# Count each bank once per date after duplicate-key validation.
selected = e[e.bank.isin(banks)]
counts = selected.groupby("month").bank.nunique()
shared = counts[counts.eq(len(banks))].index

# Align every calendar month before differencing.
x = e.pivot(index="month", columns="bank", values="approval").reindex(dates)
delta = x.diff()
# Column-wise subtraction preserves each bank's own gaps.
matched = delta.mean(axis=1)
changing_list = x.mean(axis=1).diff()
```

If February is missing, March minus February is unavailable. A separate January-to-March comparison is valid when explicitly labelled as a custom interval. A trailing three-month average also needs three consecutive observations.

```python
# Bank summaries are computed from eligible records.
grouped = e.groupby("bank")
data = grouped[RATES].mean()
data["months"] = grouped.month.nunique()
data["sd"] = grouped.approval.std(ddof=0).where(data.months >= 2)
```

Population SD describes the observed months. A bank can be consistently weak. The default approval threshold is the mean of balanced bank means. The stability threshold is the mean of their individual population SDs. A value equal to the first threshold counts as strong, and a value equal to the second counts as consistent.

```python
# The same chart helper renders all three outcomes.
monthly = m.monthly(e, dates)
ch.series(monthly, height=328)
```

The chart helper builds one Plotly trace per column. Each trace has a shared calendar, a named colour, a percentage or percentage-point unit and connectgaps disabled. Hover, legend and zoom interactions operate in the browser. Page filters rerun Python. The held-record chart counts overlapping issue occurrences, so its bars need not sum to the total held population.

## Testing and preparing a release

1. From the public directory, run python -m pytest -q tests in the environment described in the [run guide](public/README.md). The metric tests separately calculate averages and standard deviations with Python statistics. AppTest exercises controls and empty states.
2. From the same directory in the intact local workspace, add ../qa/test_local.py to the command to compare against saved SQL, Python and Desktop outputs. The [QA script](qa/isolated.py) copies only public into a temporary folder, removes inherited module paths and reruns the public suite.
3. Use Edge to follow the [interaction checks](qa/actions.cjs). Confirm that selecting a bank changes its view and leaves the complete peer benchmark stable. Verify that an exported CSV contains the same scope shown on screen.
4. Read the [deployment checklist](public/DEPLOYMENT.md). Explain why a clean repository containing only the reviewed public directory is safer than hiding a private menu option. Do not publish the research workspace.
