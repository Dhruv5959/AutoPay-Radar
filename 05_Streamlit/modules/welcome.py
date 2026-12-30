"""Problem-focused entry points and concise, local methodology."""
import streamlit as st
from . import ui,landing,business

PRIVACY="Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials."


def home(app):
    st.html('<div class="front"><div class="eyebrow">Recurring payment intelligence</div>'
            '<h1>Understand payment failures, track recoveries<br> and plan recurring payments.</h1></div>')
    business_col,personal_col,bank_col=st.columns(3)
    with business_col,st.container(key="merchant"):
        ui.workspace(0,"For businesses","Business payments",
                     "Review past attempts, find failed payments and see which retries succeeded.")
        app.link("history","Analyse Payment History","hero_history","primary",":material/arrow_forward:")
        app.link("planner","Plan Payments","hero_plan",icon=":material/calculate:")
    with personal_col,st.container(key="personal"):
        ui.workspace(3,"For individuals","Personal AutoPay",
                     "Check whether your balance can cover bills when they fall due.")
        app.link("safety","Run Safety Check","hero_safety","primary",":material/arrow_forward:")
        app.link("dates","Simulate Due Dates","hero_dates",icon=":material/calendar_month:")
    with bank_col,st.container(key="intelligence"):
        ui.workspace(4,"Bank intelligence","Bank performance",
                     "Compare approval and decline rates across fictional banks and periods." if app.demo else
                     "Explore historical approval and decline rates across reporting banks.")
        app.link("overview","Explore Bank Performance","hero_dash","primary",":material/arrow_forward:")
        app.link("compare","Compare Banks","hero_compare",icon=":material/compare_arrows:")
    with st.container(key="quick"):
        ui.title("Quick estimate","Hypothetical payment attempts based on your assumption",surface=True)
        a,b=st.columns([1,1.3],vertical_alignment="center")
        with a:
            n=st.slider("Payment attempts",100,5000,1000,100)
            rate=st.slider("Approval assumption (%)",0,100,80)
        r=business.quick(n,rate)
        with b:
            ui.cards([("Approved",f'{r["Approved"]:,}',"Expected attempts","Attempts × approval rate."),
                      ("Declined",f'{r["Declined"]:,}',"Expected attempts","Attempts less approvals.")])
            st.html(f'<div class="split" aria-hidden="true"><span style="width:{rate}%"></span></div>')
    st.caption("The demo uses fictional bank data. Use only anonymous examples here." if app.demo else
               "Private bank statistics are historical. Your own results come from the payment history you confirm.")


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
    ui.note(PRIVACY)
    st.write("Use anonymous payment references and generic labels. The app handles inputs and reports in server memory for this session. Clear My Data resets the session. Your own downloads and any infrastructure retention follow separate policies.")
    for q,a in [("Can the platform collect payments?","It illustrates calculations only. It has no connection to your accounts or payment service."),
                ("Will a particular payment succeed?","Actual timing, institution decisions and other transactions can change the outcome. The safety check only tests your entered schedule."),
                ("Can I move an EMI?","The simulator tests hypothetical dates. Ask your provider about actual changes."),
                ("What do the bank figures mean?","They describe reporting populations. They cannot establish the outcome for one customer."),
                ("How are fees calculated?","You supply each applicable fee. Your institution’s terms and waivers determine actual charges.")]:
        with st.expander(q):
            st.write(a)
