# Local configuration

Use this directory as a standalone application root. The entry file is app.py. Keep the .streamlit directory, assets, radar modules and requirements.txt together. Version pins target CPython 3.13. Use the [run guide](README.md) for local execution. The default binding is loopback.

Only the generated demonstration is cached. The CSV and XLSX tools also process user-entered records on the application server. Public hosting requires a separate review of access, session isolation, retention, transport and upload handling. This build is for local use.

Configure only verified HTTPS profile links in radar/profile.py. Blank entries remain hidden. Palette and responsive rules are in assets/styles.css. The template limits are MAX_BYTES, MAX_ROWS and MAX_COLS in radar/files.py. Theme and the upload transport ceiling live in .streamlit/config.toml.
