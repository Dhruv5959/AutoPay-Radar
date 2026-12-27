# Return to Phase 08A

Phase 09 lives under streamlit_app/phase09. To end a review, download only the reports you intend to keep and select Clear My Data. Close the tabs. For a foreground process use Ctrl+C. For a background launcher, check the process command line in Task Manager and end only the Streamlit process using this phase09 folder on port 8503 or 8504.

Open the original [Phase 08A handoff](../../reports/Phase_08A_Streamlit_Astra_Handoff.md) for the restart commands on ports 8501 and 8502. Use its original public and private directories. The Phase 06D release and MySQL schema need no migration.

If an older application file becomes damaged, extract the [103-file backup](../../data/backups/pre_phase09/phase08a.zip) into a fresh local folder. Verify the byte counts and SHA-256 values in the [manifest](../../data/backups/pre_phase09/manifest.csv) before restoring the affected files. The backup covers the original application, documentation and QA evidence, excluding logs and environment caches. The release inputs stay in their original location.
