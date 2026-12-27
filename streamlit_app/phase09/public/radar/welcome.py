"""Problem-focused entry points and concise, local methodology."""
import streamlit as st
from . import ui,landing,business

PRIVACY="Your inputs are processed by the application server. Avoid uploading sensitive personal or banking credentials."


def home(app):
    coverage = (f"{len(app.names)} institutions · {app.e.month.nunique()} of {len(app.dates)} months · {ui.period(app.dates)}"
                if app.names else "Manual mode")
    st.html('<div class="front pageintro"><div><h1>AutoPay Radar</h1>'
            '<div class="sub">Recurring payment intelligence for businesses and individuals.</div></div>'
            f'<span class="pill">{coverage}</span></div>')
    left,right=st.columns([1.55,1])
    with left,st.container(key="merchant"):
        ui.workspace(0,"For businesses","Plan your collections","Estimate approvals, review past attempts and compare collection plans.")
        app.link("planner","Open Business Planner","hero_plan","primary",":material/arrow_forward:")
        with st.container(key="businesslinks",gap=None):
            app.link("history","Payment History Analysis","hero_history",icon=":material/upload_file:")
            app.link("overview","Explore Bank Performance","hero_bank",icon=":material/monitoring:")
            app.link("plans","Scenario Comparison","hero_plans",icon=":material/view_week:")
    with right,st.container(key="personal"):
        ui.workspace(3,"For individuals","Check your balance","See when scheduled payments could leave you short.")
        app.link("safety","Run Safety Check","hero_safety","secondary",":material/calendar_month:")
        with st.container(key="personallinks",gap=None):
            app.link("dates","Due-Date Simulator","hero_dates",icon=":material/date_range:")
            app.link("fees","Bounce Fee Calculator","hero_fees",icon=":material/payments:")
    with st.container(border=True):
        ui.title("How many attempts could be approved?", "Hypothetical example · Adjust the sliders to explore",surface=True)
        a,b=st.columns([1,1.35],vertical_alignment="center")
        with a:
            n=st.slider("Payment attempts",100,5000,1000,100)
            rate=st.slider("Approval assumption (%)",0,100,80)
        r=business.quick(n,rate)
        with b:
            ui.cards([("Approved",f'{r["Approved"]:,}',"Expected attempts","Attempts × approval rate."),
                      ("Declined",f'{r["Declined"]:,}',"Expected attempts","Attempts less approvals.")])
    with ui.block("How it works"):
        st.write("Enter a rate for gym renewals or tuition fees, test a different mix, then save up to three plans. For delivery subscriptions, import attempt records to distinguish repeated collections from unique obligations.")
        st.caption(app.disclosure)
        if app.names:
            st.write(f"{len(app.names)} institutions · {app.e.month.nunique()} observed months out of {len(app.dates)} · {ui.period(app.dates)}")
        st.write(PRIVACY)
        app.link("sources","Data sources and calculation definitions","sources_link","secondary")
        app.link("privacy","Privacy and frequently asked questions","privacy_link")


def sources(app):
    app.header("Data Sources & Calculation Definitions","How inputs become results.","Data and research")
    ui.note(app.disclosure)
    if app.names:
        st.write(f"{ui.period(app.dates)} · {app.e.month.nunique()} months with eligible records. " +
                 ("The benchmark pages use a reproducible simulation." if app.demo else
                  "The private release uses authenticated mandate execution workbooks. Gaps have no eligible outcome."))
    for title,copy in [
        ("Approval and declines","Use your observed rate, a hypothetical rate or an explicitly transferred completed-attempt rate. Declines equal attempts less approvals. Optional categories must reconcile within 0.02 percentage points."),
        ("Distribution and rounding","Sum bank shares times their approval assumptions. Allocate displayed counts by flooring first, then assign remaining attempts to the largest fractions. Input order resolves ties."),
        ("Scenario percentiles","On dates shared by every selected bank, calculate the mix-weighted approval. Sort those values and interpolate at index (n − 1) × p for p of 0.25, 0.50 or 0.75. Six to eleven shared months permit exploration. Twelve or more are standard. Historical scenarios illustrate possible inputs only."),
        ("Repeated attempts","Approval uses successful divided by successful plus failed attempts. Pending and unknown rows stay outside the denominator. A payment ID groups retries. A successful attempt can still require separate settlement evidence."),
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
