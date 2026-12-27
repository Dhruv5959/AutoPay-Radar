# Phase 09 quality review

**27 December 2026 · Local review · Dhruv Patel**

## Automated results

| Run | Observed result | Evidence |
|---|---|---|
| Existing project | 130 passed in 26.00 s | [Regression log](qa/regression.log) |
| Phase 09 application and release checks | 90 passed in 6.79 s | [Application log](qa/application.log) |
| Standalone copy of the public directory | 85 passed again in 6.95 s | [Isolation record and file inventory](qa/isolated.json) |
| Viewport checks | 17 routes at seven widths, 119 checks | [Route diagnostics](qa/views.json) |
| Navigation | 20 checkpoints | [Browser record](qa/navigation.json) |
| Business and personal workflows | 16 checkpoints | [Journey record](qa/journeys.json) |
| Historical scenarios, import and session isolation | Seven checkpoints | [Additional checks](qa/extra.json) |

There are **220 distinct passing test cases** across the project and Phase 09. The 85-case rerun is a subset. The existing test suite ran with its local database temporarily active. The standalone service, calculations and imports ran with MySQL stopped. Both local health endpoints returned OK. An independent directory copy ran with the source package, private adapter and database package unavailable. The dependency check succeeded. The 103 archived files matched the originals again at handoff.

### Calculation evidence

| Inputs | Expected and verified result |
|---|---|
| 1,000 at 80% | 800 approved and 200 declined |
| 50%, 30%, 20% shares with 80%, 70%, 90% approval | 79% combined, 790 approved, 210 declined. Equivalent exact counts also pass. |
| 2,000 at 75% with an 85% target | 1,500 to 1,700, +200 and +10 pp |
| 800 desired approvals at 80% | 1,000 attempts |
| 1,000 at 65%, 75%, 85% | 650, 750 and 850 approvals |
| Two opposing bank histories and equal weights | Matched portfolio stays at 50% for every percentile |
| ₹10,000 worked schedule | One simulated bounce, ₹33,000 closing, ₹12,000 outstanding, two of three paid, 66.67% readiness, ₹7,000 extra required |
| Move that EMI through days 1–28 | Days 1–10 require ₹7,000. Days 11–28 tie at zero with debit-first ordering. |
| Two occurrences, ₹500 and ₹400 fees | ₹1,800 total potential exposure |
| Example history | One success, two failed, one pending, one unknown. One observed recovery across four IDs. Approval is 33.33% of three completed attempts. |

[Business tests](public/tests/test_business.py) · [Schedule tests](public/tests/test_consumer.py) · [Import tests](public/tests/test_files.py) · [Session and fallback tests](public/tests/test_flows.py) · [Release checks](qa/test_local.py)

### Browser review

The latest successful automated run took 3.237 seconds between selecting Open Business Planner and finding the computed 800 approvals. It used the default attempt count and typed the rate. This is an automated smoke test. No merchant participated. Earlier runs were also under one minute.

The Edge checks exercised navigation, keyboard activation, 360-pixel scrolling, the mobile sidebar, two saved plans, duplication, modifying a rate, equal allocation, bank addition and removal, invalid-row feedback, synthetic shared dates, private benchmark coverage, schedule import and manual addition, fee overrides, report and template downloads, merchant transfer and clearing. A fresh browser context did not inherit the first context's schedule. The date filter has automated Streamlit coverage. The full desktop viewport set was 1920, 1440, 1280 and 1024 pixels wide, with additional 768, 390 and 360 checks. The diagnostic script found no page-level horizontal overflow in its measured containers. Wide tables can scroll internally. Full-page captures expand the viewport height for the scrollable Streamlit content. Examples contain fictional or hypothetical inputs.

The first Excel round trip identified an automatic filter that created a defined name in the template. The plain templates now omit that filter. A follow-up import regression caught a Python indentation error in the schedule editor and was corrected. An asynchronous bank-row check initially read the page before the new editor appeared. The final journey waits for the render and verifies the validation message, removal and updated allocations. Later screenshots show the revised due-date annotation. Some earlier route screenshots show the initial period badge and footer wording. Browser coverage used headless Edge on Windows. Native touch devices, other browser engines, assistive technology, formal accessibility conformance, unusual workbook producers and production load were outside this local run.

### Privacy and reliability

Data entered into the forms and imported rows are session-scoped. The generator is the only cached dataset. Exports use memory buffers, with formula-like strings escaped, URL conversion disabled and no application-level financial input logging. File processing rejects unsupported types, encryption, macros, worksheet formulas, external references and invalid structural limits. The parser accepts a deliberately narrow subset of XLSX. A workbook containing defined names can be rejected even when the visible table looks simple. Export it as a plain template or UTF-8 CSV in that case. Review partial imports explicitly. Closing a tab is different from clearing a session. Use Clear My Data on a shared computer and manage downloaded files separately.

The private adapter verifies input hashes. The public module has no private switch. Its scanner checks restricted identifiers, actual eligible bank labels, extensions and known local paths. Tests cannot establish infrastructure retention policies. Both servers use loopback binding. No public hosting is part of this release.

### Reproduce locally

From streamlit_app/phase09/public with the application interpreter and pytest 8.3.4 installed, run the following.

```powershell
python -m pytest -q tests ../qa/test_local.py -p no:cacheprovider
python ../qa/isolated.py
```

Run the existing project tests from its root in the original environment with its normal local MySQL service. The browser scripts require Node, Edge and Playwright Core installed in the local QA location referenced by [browser.cjs](qa/browser.cjs). Run that script, [navigation.cjs](qa/navigation.cjs), [journeys.cjs](qa/journeys.cjs) and [extras.cjs](qa/extras.cjs) from the qa directory with both launchers active. The browser dependency sits outside the application runtime.
