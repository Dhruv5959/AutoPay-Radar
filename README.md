# AutoPay Radar

The current local release is **Phase 05D, Stage 1**. Use the v2 master, MySQL objects ending in `_05d`, [consolidated SQL](sql/AutoPay_Radar_Analysis.sql) and the [05D handoff](reports/Phase_05D_Astra_Handoff.md). The unversioned MySQL objects and earlier notebooks preserve historical results.

Run `python -m src.recovery` to check the evidence, `python -m src.release_05d` for the reconciled local analysis and `python -m src.run_eda` for the current notebook. The existing local MySQL instance must be available for the latter two commands. Run `python -m pytest -q` for regression checks.

Keep all workbooks, evidence, extracts, reports and notebooks private. Volume weighting and publication remain blocked.
