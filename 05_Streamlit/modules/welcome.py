"""Problem-focused entry points and concise, local methodology."""
import streamlit as st
from . import ui

PRIVACY="Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials."


def home(app):
    st.html('<div class="front"><div class="eyebrow">Recurring payment intelligence</div>'
            '<h1>Understand recurring payments.<br> Find failures. Track recoveries.</h1></div>')
    from .imports import sample_buttons
    from .safety import request_example

    st.write("Review past payments from your records and simulate upcoming bills.")
    st.caption("No bank connection, sign-in or banking credentials required. AutoPay Radar never initiates payments or collects money.")
    with st.container(key="home_tasks"):
        business, personal, banks = st.columns(3)
        with business, st.container(key="merchant", height="stretch"):
            ui.workspace(0, "For businesses", "Business Payments",
                         "Analyse customer payments, find unresolved bills and track recoveries.")
            app.link("history", "Analyse my payments", "hero_history", "primary", ":material/arrow_forward:")
            if st.button("Try sample data", key="hero_samples", type="tertiary"):
                st.session_state.show_samples = not st.session_state.get("show_samples", False)
        with personal, st.container(key="personal", height="stretch"):
            ui.workspace(3, "For individuals", "Personal AutoPay",
                         "Check if your balance can cover upcoming automatic payments and expenses.")
            app.link("safety", "Create my schedule", "hero_safety", "primary", ":material/arrow_forward:")
            if st.button("Try household example", key="hero_household", type="tertiary"):
                request_example(app)
        with banks, st.container(key="intelligence", height="stretch"):
            ui.workspace(4, "For analysts", "Bank Intelligence",
                         "Compare approval trends and decline patterns across fictional banks." if app.demo else
                         "Compare historical approval trends and decline patterns across banks.")
            app.link("overview", "Explore banks", "hero_dash", "primary", ":material/arrow_forward:")
            app.link("compare", "Compare banks", "hero_compare")
    if st.session_state.get("show_samples"):
        sample_buttons(app)
    st.caption("Bank comparisons use fictional data. Use anonymous test files here." if app.demo else
               "Historical bank figures are for private review. Business results come from your selected history.")


def sources(app):
    app.header("Data Sources & Calculation Definitions","How inputs become results.","Data and research")
    ui.note(app.disclosure)
    if app.names:
        st.write(f"{ui.period(app.dates)} · {app.e.month.nunique()} months with eligible records. " +
                 ("The benchmark pages use a reproducible simulation." if app.demo else
                  "The private release uses official mandate execution workbooks and verified website transcriptions. Gaps have no eligible outcome."))
    for title,copy in [
        ("Approval and declines","Use your observed rate, a hypothetical rate or an explicitly transferred completed-attempt rate. Declines equal attempts less approvals. Optional categories must reconcile within 0.02 percentage points."),
        ("Distribution and rounding","Sum bank shares times their approval assumptions. Allocate displayed counts by flooring first, then assign remaining attempts to the largest fractions. Input order resolves ties."),
        ("Scenario percentiles","On dates shared by every selected bank, calculate the mix-weighted approval. Sort those values and interpolate at index (n − 1) × p for p of 0.25, 0.50 or 0.75. Six to eleven shared months permit exploration. Twelve or more are standard. Historical scenarios illustrate possible inputs only."),
        ("Repeated attempts","Approval uses successful divided by successful plus failed attempts. Pending and unknown rows stay outside the denominator. A payment ID groups retries. Confirm the full history with one amount and consecutive numbers starting at 1. Only failures followed by a final success count as a recovery. A successful attempt can still require separate settlement evidence."),
        ("Cash buffer","Follow the chosen event order, with original row order for same-type ties. Skip uncovered payments and expenses in the simulation. A second path pays everything. The largest deficit on that path is the extra opening amount. The AutoPay-only figure excludes optional expenses."),
        ("Performance volatility","Population standard deviation in percentage points measures dispersion over observed months. At least two observations are needed. Bank Context uses the Bank Explorer and has no effect on personal simulations.")]:
        with st.expander(title):
            st.write(copy)
    app.link("methodology","Explore the analytical methodology","go_method","secondary")


def privacy(app):
    app.header("Privacy & Frequently Asked Questions","What happens to my data?","Project")
    ui.note("Use fictional examples or anonymous test files. Leave out names, contact details, bank or card numbers, UPI IDs, passwords and keys.")
    st.write("Streamlit processes your file on the application server. On a local installation that server runs on your computer. A hosted version sends your inputs to the host.")
    st.write("Uploaded rows, manual entries, calculations and plans use session memory. The server may use temporary storage during transfer. Reconnecting can restore a recent session.")
    st.write("Clear My Data resets the active app session, including file selections, schedules, results, filters and saved plans. It cannot erase downloads in your browser or guarantee deletion from host logs, backups or temporary storage.")
    st.write("Bank comparisons use a separate cache. " + ("This demo generates fictional bank records and runs without a private database." if app.demo else "This edition reads an approved historical workbook. Uploaded files stay separate from the research database."))
    st.write("Examples use synthetic transactions. For uploads use anonymous test references and generic labels. Exclude names, contacts, card and account numbers, UPI IDs, passwords and keys. The app handles inputs and reports in server memory for this session. Clear My Data resets this session’s uploads, calculations, filters, schedules and saved plans. A disconnected session may persist temporarily on the server. Your own downloads and any infrastructure retention follow separate policies.")
    for q,a in [("Can the platform collect payments?","It illustrates calculations only. It has no connection to your accounts or payment service."),
                ("Will a particular payment succeed?","Actual timing, institution decisions and other transactions can change the outcome. The safety check only tests your entered schedule."),
                ("Can I move an EMI?","The simulator tests hypothetical dates. Ask your provider about actual changes."),
                ("What do the bank figures mean?","They describe reporting populations. They cannot establish the outcome for one customer."),
                ("How are fees calculated?","You supply each applicable fee. Your institution’s terms and waivers determine actual charges.")]:
        with st.expander(q):
            st.write(a)
