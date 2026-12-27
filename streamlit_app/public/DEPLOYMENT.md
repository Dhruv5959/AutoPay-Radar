# Local configuration and optional deployment

This folder is designed to stand alone. The following steps describe a future release after owner review. Nothing here publishes the app automatically.

1. Run the [local checks](README.md). Use a fresh repository root containing only app.py, requirements.txt, .streamlit/config.toml, .gitignore, assets, radar, tests and these Markdown guides. Do not copy a parent folder, developer environment, screenshots, local caches or environment files.
2. Check all file names and repository history. Review the source, generator, links, theme and dependency pins. Re-run the tests in a clean copy. No secrets, data upload control or external data connections are required.
3. After separate authorization, a repository containing this standalone directory as its root can be selected in Streamlit Community Cloud. Choose app.py as the entry file and Python 3.13 under advanced settings. Keep .streamlit/config.toml in the root configuration folder. Check package installation logs before sharing a URL. [Streamlit file organization](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization) · [Deployment settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
4. Recheck the home buttons, navigation, filter resets, CSVs, date gaps and responsive charts. Only the generated simulation may be exposed here.

## Configure

Set verified public HTTPS links in radar/profile.py. The six optional entries are GitHub, LinkedIn, Portfolio, Resume, Repository and Case study. Empty or invalid links stay hidden. Test a configured link before sharing. Never store credentials in URLs.

The theme lives in .streamlit/config.toml and assets/styles.css. Palette, icon and formatting helpers live in radar/ui.py. The application renders the original SVG mark and uses its PNG favicon. The random seed is fixed in radar/demo.py. Changing the generator requires rerunning analytical tests. The navigation paths are home at /, then /overview, /explorer, /compare, /radar, /declines, /quality, /methodology and /about.
