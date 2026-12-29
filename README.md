# AutoPay Radar

The frozen local data release is **06E**, covering January 2025 through November 2026. Start with the [release index](reports/Current_Analytical_Release.md) and [review](releases/06E/reports/Phase_3B_Review.md). Use the v4 workbook, the [Phase 3C Power BI presentation](powerbi/Phase_3C/AutoPay_Radar_3C.pbip) and MySQL views ending in _06e. The [private application](streamlit_app/phase09/private/README.md) reads the same local release.

Use the repository environment and local MySQL instance. The preserved evidence is required. Run the following from the repository root for the existing data pipeline. Preserve the frozen files. Use an isolated recovery copy for a rebuild.

```powershell
python -m src.phase06e
python -m src.release_06e
python -m src.analysis_06e
python -m pytest -q
```

The first step checks the pinned evidence and reopens the workbook. The second loads empty versioned tables or reconciles the existing ones. The third compares 06D and 06E. The [Phase 3C handoff](powerbi/Phase_3C/Phase_3C_Handoff.md) covers current Power BI checks and rollback. The earlier review documents private app QA.

Keep all banking data, local evidence, notebooks, results and screenshots private. Volume weighting and publication remain blocked. Earlier analytical releases remain available for historical checks.
