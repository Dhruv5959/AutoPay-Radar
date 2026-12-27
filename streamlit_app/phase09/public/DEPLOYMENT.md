# Local configuration

Use this directory as a standalone application root. The entry file is app.py. Keep the .streamlit directory, assets, radar modules and requirements.txt together. Version pins target CPython 3.13. Use the [run guide](README.md) for local execution. The default binding is loopback.

Only the generated demonstration is cached. The CSV and XLSX tools also process user-entered records on the application server. Public hosting requires a separate review of access, session isolation, retention, transport and upload handling. This build is for local use.

Configure only verified HTTPS profile links in radar/profile.py. Blank entries remain hidden. Palette and responsive rules are in assets/styles.css. The template limits are MAX_BYTES, MAX_ROWS and MAX_COLS in radar/files.py. Theme and the upload transport ceiling live in .streamlit/config.toml.

### Upload limits

The validators and both file pickers accept at most 2 MiB (2,097,152 bytes), 5,000 data rows and 20 columns. Streamlit 1.51 labels the picker in MB. Its HTTP buffer includes multipart metadata, so the server starts with a 3 MiB request buffer. After startup, choose_file lowers the widget setting to the file limit. This uses the pinned Streamlit configuration API because the installed version lacks a per-widget limit. Retest the exact boundary and one byte over when upgrading. The parser checks bytes independently.

Use Payment History Analysis for completed or pending attempts. Use AutoPay Safety Check for scheduled monthly events. Choose matching blank or example templates from each page. Navigation between modules transfers no file. Confirmation applies to the current preview only and replaces the previous analysis or schedule. Separate files are analysed independently.
