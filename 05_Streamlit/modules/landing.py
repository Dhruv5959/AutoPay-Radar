"""Portfolio entry, transparent worked examples and project profile."""
from html import escape
from urllib.parse import urlparse
import streamlit as st
from . import charts as ch, ui, metrics as m
from .profile import LINKS


def contacts():
    for name,url in LINKS.items():
        parsed = urlparse(url)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username:
            st.link_button(name,url)


def home(app):
    with st.container(horizontal=True,vertical_alignment="center",key="menubar",gap="small"):
        ui.brand()
        app.link("home","Home","link_home")
        app.link("overview","Dashboard","link_dash")
        app.link("compare","Compare Banks","link_comp")
        app.link("methodology","Methodology","link_method")
        app.link("about","About","link_about")
        app.link("overview","Explore Platform  ↗","link_go","primary")
    with st.container(key="hero"):
        left,right = st.columns([1.07,1],vertical_alignment="center",gap="large")
        with left:
            st.html('<div class="label">Banking intelligence</div>'
                '<div class="headline">Explore the performance behind every <span class="accent">AutoPay execution.</span></div>'
                '<div class="intro">Compare bank performance, investigate payment declines and uncover reporting patterns through interactive banking analytics.</div>')
            with st.container(horizontal=True):
                app.link("overview","Explore Dashboard  →","hero_dash","primary")
                app.link("compare","Compare Banks","hero_compare","secondary",":material/compare_arrows:")
            st.html(f'<div class="mini">{app.disclosure}</div>')
        with right,st.container(key="heroart",gap=None):
            spot = st.container()
            plot = st.container()
            foot = st.container()
    ui.section("Explore the platform","Capabilities")
    features = [("Bank Benchmarking","Compare approval rates across the same reporting months."),
                ("Decline Intelligence","Separate business declines from technical issues."),
                ("Performance Radar","See which banks combine high approval with low variability."),
                ("Data Quality","Trace reporting gaps and check which records qualify.")]
    st.html('<div class="tiles">'+''.join(f'<div class="tile">{ui.icon(i,ui.COLORS[i])}<b>{a}</b><p>{b}</p></div>'
                                          for i,(a,b) in enumerate(features))+'</div>')
    ui.section("Compare two banks","Interactive preview")
    with st.container(border=True):
        a,b = st.columns(2)
        names = sorted(app.panel.bank.unique())
        with a:
            first = app.select("sample1","First bank",names,app.defaults[0])
        with b:
            others = [k for k in names if k!=first]
            second = app.select("sample2","Second bank",others,app.defaults[1] if app.defaults[1]!=first else others[0])
        selected = [first,second]
        pair,shared = m.comparison(app.panel,selected,True)
        stats = m.profiles(pair).loc[selected]
        delta = stats.approval.iloc[0]-stats.approval.iloc[1]
        for i,(bank,rate) in enumerate(stats.approval.items()):
            st.html(f'<div class="row"><b>{escape(bank)}</b><b>{ui.fmt(rate)}</b></div>'
                    f'<div style="background:#233249;border-radius:8px;margin-top:8px"><div style="height:9px;border-radius:8px;background:{ui.COLORS[i]};width:{rate}%"></div></div>')
        st.caption(f"{first} versus {second} · {ui.pp(delta)} approval across {len(shared)} matched months")
        if st.button("Open full comparison  →",type="primary"):
            st.session_state.keep_compare = selected
            st.session_state.keep_mode = "Common months"
            st.session_state.pop("keep_period",None)
            app.go("compare")
    window = app.dates[-9:]
    trend = pair.pivot(index="month",columns="bank",values="approval").reindex(window)[selected]
    latest = trend.dropna().iloc[-1]
    change = trend.diff().iloc[-1,0]
    with spot:
        st.html(f'<div class="previewtop">Approval trend<span class="pill">{ui.period(window)}</span></div>'
                f'<div style="margin-top:16px"><span class="previewval">{ui.fmt(latest.iloc[0])}</span>'
                f'<span style="color:{ui.GREEN if change>=0 else ui.CORAL}">{ui.pp(change)}</span></div>'
                f'<div class="mini">{escape(first)} · latest month vs previous</div>')
    with plot:
        ch.series(trend,preview=True,height=207)
    with foot:
        st.html('<div class="herofoot">'+''.join(f'<div><div class="mini"><i class="dot" style="background:{ui.COLORS[i]}"></i>{escape(bank)}</div><b>{ui.fmt(rate)}</b></div>'
            for i,(bank,rate) in enumerate(latest.items()))+f'<div><div class="mini">Approval gap</div><b>{ui.pp(latest.iloc[0]-latest.iloc[1])}</b></div></div>')
    ui.section("From source to insight","Analytical workflow")
    ui.workflow()
    st.caption("The original research workflow. This interactive demo runs independently." if app.demo else "Local release workflow")
    ui.section("Technology stack")
    ui.stack()
    with st.container(key="foot"):
        with st.container(horizontal=True,vertical_alignment="center"):
            ui.brand()
            st.caption("Developed by Dhruv Patel")
            app.link("methodology","Project methodology","footer_method")
            contacts()
        st.caption(app.disclosure)


def methodology(app):
    app.header("Methodology","How a monthly bank observation becomes a defensible comparison.","Project")
    st.write("A customer can try to pay the same bill several times. Count attempts to investigate failures, then group them by bill to check recovery. Bank trends answer a separate question about institutions reporting each month.")
    with st.expander("How we check your payment history"):
        st.write("We check references, dates and amounts before counting attempts. Only successes and failures enter the approval rate. Pending and unknown results stay visible.")
        st.write("Bill results require complete histories with consecutive retry numbers, consistent amounts and chronological dates. A successful retry counts once. Confirm settlement with the provider.")
    ui.workflow()
    ui.note("The original study uses access-restricted execution reports. This portfolio demo generates independent fictional institutions and outcomes. All quality statuses are simulated."
            if app.demo else "This local workspace reads verified release records. Its separate portfolio counterpart uses independent fictional data.")
    with st.expander("01   The business problem",expanded=True):
        st.write("Did execution approval change for the same banks, or did the list of reporting institutions change? Separate approvals from business and technical declines before comparing periods.")
    with st.expander("02   Dataset structure and limitations"):
        st.write("Each eligible row represents one institution in one month. The three reported rates sum to approximately 100%. A list of banks is a sample. The average gives every observed row equal weight. It cannot reveal transaction counts or market share.")
        if app.demo:
            st.write("Seed 80317 generates institution baselines, drift, independent dispersion, common movements and rotating participation. Integer basis points keep the simulated outcomes reconciled.")
    with st.expander("03   Cleaning and verification"):
        st.write("Check reporting headings against source dates, reconcile conflicting versions, confirm institution identity and reject duplicate eligible keys. Validate every percentage and allow at most 0.02 percentage points of rounding error in the total. Preserve missing dates as gaps.")
    with st.expander("04   SQL architecture"):
        st.markdown("**Bank dimension**  1 → many  **Execution facts**  many ← 1  **Calendar dimension**")
        st.code("SELECT month_key, AVG(approval_pct) AS approval\nFROM execution_facts\nWHERE eligible = 1\nGROUP BY month_key ORDER BY month_key;",language="sql")
        st.caption("Illustrative query. The browser application needs no database connection.")
    with st.expander("05   Exploratory analysis"):
        st.write("The arithmetic mean is the sum of rates divided by the number observed. A move from 40% to 43% is +3 percentage points. Reindexing to a full calendar keeps rolling windows honest.")
        st.code("# First insert every calendar month\nx = rates.reindex(calendar)\nchange_pp = x.diff()\nrolling = x.rolling(3, min_periods=3).mean()",language="python")
    with st.expander("06   Benchmarks and consistency"):
        st.write("A balanced bank reports in every verified month. For the selected dates we average those banks’ individual means and their population standard deviations. Population SD is the square root of the mean squared distance from a bank’s own average. A single month cannot establish variability.")
        st.latex(r"\sigma=\sqrt{\frac{1}{N}\sum_i (x_i-\bar x)^2}")
        st.write("Approval at or above the benchmark is strong. Volatility at or below its threshold is consistent. Median sensitivity uses the middle bank value on each axis. Partial histories are indicative. The radar uses complete histories only.")
    with st.expander("07   Reporting population bias",expanded=True):
        st.write("Two banks hold steady at 50% and 70%. Move the incoming bank’s rate to see what happens when it joins the reporting list.")
        entrant = st.slider("Incoming bank approval (%)",0,100,90)
        ui.cards([("Original list","60.00%","Two banks","(50 + 70) / 2"),
                  ("New list",ui.fmt((120+entrant)/3),"Three banks","Including the entrant"),
                  ("Matched change","0.00 pp","Same two banks","Both rates stayed fixed")])
        st.write(f"The published average would move by {ui.pp((entrant-60)/3)}. A matched comparison keeps only institutions observed on both dates.")
    with st.expander("08   Dashboard design"):
        st.write("The overview uses eligible bank-months. Rankings require equal histories. The bank profile also shows the monthly mean of the other reporters. Compare Banks defaults to shared months and states its sample size. Radar filters leave the peer reference intact.")
    with st.expander("09   Governance and lessons"):
        st.write("Source verification, rate suitability, volume units and publication permission are separate gates. An issue can occur alongside other issues. Missing performance is unavailable. These descriptive comparisons support investigation and cannot establish cause.")


def about(app):
    app.header("About the Project","AutoPay Radar · Developed by Dhruv Patel","Project")
    with ui.block("What problem does it solve?"):
        st.write("Owners need to know which bills still need attention after retries. Households need to see when cash could run short. Analysts need consistent comparisons across banks.")
    with ui.block("Where the numbers come from"):
        st.write("Business reports use the payment attempts you confirm. Personal simulations follow your schedule in date order. " +
                 ("The portfolio generates fictional bank histories independently." if app.demo else
                  "The private edition reads verified monthly bank records from an Excel workbook."))
        st.write("Every row is checked before use. Missing dates remain gaps. A bank average gives each usable monthly record equal weight. It cannot predict your collection rate.")
    with ui.block("How the application works"):
        st.write("Python handles calculations. Pandas cleans, validates and groups rows. Streamlit runs the interface and server. Plotly draws interactive charts.")
        st.write("In the wider research project, Excel supports source review, MySQL supports historical analysis and Power BI provides separate reporting. This application runs without a database connection.")
    st.caption("Use anonymous test inputs. Approval does not confirm settlement. Simulations depend on timing and assumptions.")
    with st.container(horizontal=True):
        app.link("methodology", "How calculations work", "about_method", "secondary")
        app.link("privacy", "How files are handled", "about_privacy", "secondary")
        contacts()
