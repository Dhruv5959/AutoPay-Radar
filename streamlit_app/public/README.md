# AutoPay Radar

**Interactive portfolio demonstration using synthetic data.** Developed by Dhruv Patel.

Explore changes in execution approval, compare fictional banks over shared months, test benchmark sensitivity and inspect simulated reporting gaps. The standalone app needs no login, uploads, database, keys, external models or data files. All inputs are generated in memory.

## Run locally

Use CPython 3.13 from this directory. Keeping the environment outside the folder makes it easier to review deployment contents.

```powershell
python -m venv ../radar-env
../radar-env/Scripts/Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address=127.0.0.1
```

Open [the local demo](http://127.0.0.1:8501). With the environment active, the standard command `python -m streamlit run app.py` also works. Press Ctrl+C in that terminal to stop. For tests install `pytest==8.3.4` separately and run `python -m pytest -q tests`.

## Explore

- Home previews the two institutions selected lower on the page. Open full comparison carries that pair over.
- Overview and Decline Intelligence share calendar, institution and cohort filters. Clear bank selections for all banks. The coverage card uses every collected row in the period.
- Bank Explorer includes other reporting banks as a monthly reference. Its top peer gap compares to the balanced panel.
- Compare Banks accepts two to five banks. Common months restricts every metric to shared dates. Individual histories shows different denominators and leaves unmatched cells blank. In both modes the written spread uses shared dates.
- Performance Radar uses all complete peers across the selected dates. Highlighting and category filters leave the reference unchanged. Select Median to see sensitivity.
- Data Quality always covers the entire simulation. Methodology includes an interactive composition example. About provides project details and optional contact links.

Read [deployment and configuration](DEPLOYMENT.md) and [simulation and privacy](SIMULATION.md).
