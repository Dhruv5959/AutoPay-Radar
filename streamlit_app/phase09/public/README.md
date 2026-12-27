# AutoPay Radar · Phase 09

Interactive portfolio demonstration using synthetic data. Developed by Dhruv Patel.

Use the Payment Planner to model a collection cycle, Payment History to inspect your own anonymous attempts, and Safety Check to test a personal schedule. All examples are hypothetical. The research pages draw on [a seeded simulation](SIMULATION.md).

## Start locally

From this folder on Windows with Python 3.13 available, run the following commands.

```powershell
python -m venv ../radar-env
../radar-env/Scripts/python.exe -m pip install -r requirements.txt
../radar-env/Scripts/python.exe -m streamlit run app.py --server.port=8503
```

Open [the demo](http://127.0.0.1:8503/). With dependencies installed, python -m streamlit run app.py also starts a server on the default available port. Use Ctrl+C to stop a foreground session.

## How to use the tools

- **Payment Planner** accepts attempts and your approval rate. Add a target or both scenario bounds if available. Open reverse planning to calculate the required attempts for a desired approval count. The observed rate can also be explicitly transferred from confirmed history.
- **Bank distribution** accepts shares or counts. Add rows and choose equal allocation or supply the full mix. Enter custom rates per bank or select synthetic benchmarks. Six shared dates are required for exploratory analysis. Twelve or more give standard coverage.
- **Scenario Comparison** shows up to three saved plans against the first one. Duplicate a plan, edit it, recalculate and save under a different name. The last calculated result is a snapshot until you calculate again. Download the Excel report after running a scenario for the complete breakdown.
- **Payment History Analysis** provides blank and fictional CSV and XLSX examples. Use anonymous IDs and dates. Check mappings and validation, then confirm accepted rows. A retry belongs under the same payment ID and a new attempt ID. Only completed successes and failures enter the approval percentage.
- **AutoPay Safety Check** accepts an opening balance, month and year. Add automatic payments, expenses and income in order, or import and edit a schedule. Choose same-day priority and run the check. Use the due-date page to move one payment through days 1–28. Add fees only if they apply. Download the workbook for the latest results.
- **Bank Context** opens the institution explorer. Dashboard, Compare Banks, Radar and Decline Intelligence explain population changes and peer consistency. Data Quality, Sources & Definitions and Methodology describe limitations. About and Privacy & FAQ cover the project and session controls.

## Privacy and testing

Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials. Use anonymous examples. Clear My Data resets app session inputs, uploaded file references, results and saved scenarios. Downloaded files and any infrastructure retention are separate. Individual data is processed in memory and excluded from the shared demo cache.

The import limit is 2 MiB, 5,000 rows, 20 columns and one plain worksheet. Use UTF-8 CSV or XLSX with dates in YYYY-MM-DD or DD/MM/YYYY. No formulas or external links. See [configuration](DEPLOYMENT.md). To test, install pytest==8.3.4 using the same interpreter and run python -m pytest -q tests.
