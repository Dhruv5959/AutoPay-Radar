"""Page routing and separate widget and session values for persistent filters."""
from dataclasses import dataclass, field
from functools import partial
import pandas as pd
import streamlit as st

from . import ui, metrics as m
from . import landing, performance, investigation, welcome, planner, safety, imports

PAGES = [
    ("home","Home","home",welcome.home),
    ("overview","Business Dashboard","grid_view",performance.overview),
    ("explorer","Bank Explorer","account_balance",performance.explorer),
    ("compare","Compare Banks","compare_arrows",performance.compare),
    ("radar","Performance Radar","radar",performance.radar),
    ("declines","Decline Intelligence","trending_down",investigation.declines),
    ("quality","Data Quality","verified_user",investigation.quality),
    ("methodology","Methodology","menu_book",landing.methodology),
    ("about","About AutoPay Radar","info",landing.about),
    ("planner","Payment Planner","calculate",planner.planner),
    ("plans","Scenario Comparison","view_week",planner.plans),
    ("history","Payment History Analysis","upload_file",imports.history),
    ("safety","AutoPay Safety Check","shield",safety.safety),
    ("dates","Due-Date Simulator","calendar_month",safety.dates),
    ("fees","Bounce Fee Calculator","payments",safety.fees),
    ("sources","Sources & Definitions","functions",welcome.sources),
    ("privacy","Privacy & FAQ","help",welcome.privacy),
]
S = st.session_state


def clear_data():
    epoch=S.get("epoch",0)+1
    S.clear()
    S.epoch=epoch
    S.revision=epoch*100000
    S.event_version=epoch*100000
    S.cleared=True


def widget_key(name):
    return f"widget_{name}_{S.get('epoch',0)}_{S.get('generation_'+name,0)}"


def reset(*names):
    # A fresh widget identity clears the browser's displayed selection too.
    for name in names or ("period","banks","cohort","explore","highlight","groups","threshold"):
        S.pop("keep_"+name,None)
        S["generation_"+name] = S.get("generation_"+name,0) + 1


def persist(name):
    S["keep_"+name] = S[widget_key(name)]


def select(name, label, options, default, *, multi=False, **kwargs):
    options = list(options)
    saved = S.get("keep_"+name,default)
    if multi:
        saved = [k for k in saved if k in options]
    elif saved not in options:
        saved = default
    args = dict(key=widget_key(name),on_change=persist,args=(name,),**kwargs)
    if multi:
        return st.multiselect(label,options,default=saved,**args)
    return st.selectbox(label,options,index=options.index(saved),**args)


@dataclass
class Workspace:
    raw: pd.DataFrame
    demo: bool
    extension: object
    pages: dict = field(default_factory=dict)
    select = staticmethod(select)
    key = staticmethod(widget_key)
    reset = staticmethod(reset)

    def __post_init__(self):
        if self.raw is None:
            self.names=[]
            self.dates=[]
            self.disclosure="Bank data unavailable · manual calculators are ready."
            return
        self.e = m.eligible(self.raw)
        self.dates = m.calendar(self.raw)
        self.panel = m.balanced(self.e,self.raw.loc[self.raw.verified,"month"].unique())
        self.names = sorted(self.e.bank.unique())
        self.defaults = m.profiles(self.panel).sort_values("approval",ascending=False).index[::4][:3].tolist()
        self.disclosure = ("Interactive portfolio demonstration using synthetic data." if self.demo
                           else "Private analysis · Local use only · Distribution restricted")

    def go(self, page):
        if hasattr(self,"menu"):
            self.menu.empty()
        st.switch_page(self.pages[page])

    def link(self,page,label,key,kind="tertiary",icon=None):
        if st.button(label,key=key,type=kind,icon=icon):
            self.go(page)

    def header(self,name,question,tag="Workspace"):
        context=ui.period(self.dates) if self.names else "Manual mode"
        if name in ("Payment Planner","Scenario Comparison","AutoPay Safety Check","Due-Date Simulator","Bounce Fee Calculator","Payment History Analysis"):
            context="Session only"
        st.html(f'<div class="pageintro"><div><h1 class="pagehead">{name}</h1>'
                f'<div class="sub">{question}</div></div><span class="pill">{context}</span></div>')

    def period_filter(self):
        dates = list(self.dates.strftime("%b %y"))
        bounds = S.get("keep_period",(dates[0],dates[-1]))
        a,b = st.select_slider("Reporting period",options=dates,
            value=bounds,key=widget_key("period"),on_change=persist,args=("period",))
        return self.dates[dates.index(a):dates.index(b)+1]

    def filters(self, *, scope=False, compact=False):
        with st.container(border=True):
            if compact:
                ui.title("Reporting window",surface=True)
                columns = [st.container(gap="small") for _ in range(4)]
            else:
                st.html('<span class="surface"></span>')
                columns = st.columns([1.45,1,1,.65] if scope else [4,1],vertical_alignment="center")
            with columns[0]:
                dates = self.period_filter()
            e = self.e[self.e.month.isin(dates)]
            panel = self.panel[self.panel.month.isin(dates)]
            if scope:
                choices = {"All eligible":e, "Current balanced":panel}
                for flag,label in (("original","Original cohort"),("prior","Earlier balanced")):
                    if flag in e:
                        choices[label] = e[e[flag]]
                with columns[2]:
                    cohort = select("cohort","Analytical cohort",choices,"All eligible")
                    e = choices[cohort]
                self.rank_dates = e.month.unique()
                with columns[1]:
                    banks = select("banks","Banks",self.names,[],multi=True,placeholder="All banks")
                    if banks:
                        e = e[e.bank.isin(banks)]
            columns[-1].button("Reset filters",on_click=reset,icon=":material/restart_alt:",width="stretch")
        return dates,e,panel

    def sidebar(self,route):
        groups = [
            ("For businesses","work_outline",[1,9,2,3,4,5,11,10]),
            ("For individuals","person_outline",[12,13,14]),
            ("Data and research","monitoring",[6,7,15]),
            ("Project","help_outline",[8,16]),
        ]
        self.menu = st.sidebar.empty()
        with self.menu.container(),st.container(key="sidebar",gap="small"):
            st.html('<div class="mark">'+ui.svg_image((ui.ASSETS/"logo.svg").read_text())+'</div>')
            self.link("home","Home","top_home","secondary" if route else "primary",":material/home:")
            for i,(group,symbol,indices) in enumerate(groups):
                active = any(route==PAGES[j][0] for j in indices)
                with st.container(key=f"rail_{i}_{'on' if active else 'off'}"):
                    with st.popover(group,help=group,icon=f":material/{symbol}:",width="stretch"):
                        with st.container(key=f"navgroup{i}",gap="small"):
                            ui.title(group)
                            for index in indices:
                                slug,name,icon,_=PAGES[index]
                                if st.button(name,icon=f":material/{icon}:",type="primary" if slug==route else "tertiary",
                                             width="stretch",key="nav_"+slug):
                                    self.go(slug)
                            if i==1:
                                self.link("explorer","Bank Context","bank_context",icon=":material/account_balance:")
            st.divider()
            self.link("home","Return to Home","return",icon=":material/arrow_back:")


def run(loader, *, demonstration=True, extension=None):
    st.set_page_config(page_title="AutoPay Radar",page_icon=str(ui.ASSETS/"favicon.png"),layout="wide")
    st.html(ui.ASSETS/"styles.css")
    try:
        with st.spinner("Preparing the analytical workspace…"):
            app = Workspace(m.validate(loader()),demonstration,extension)
    except (ValueError,KeyError,TypeError,OSError,AttributeError):
        app=Workspace(None,demonstration,extension)
    for slug,name,symbol,view in PAGES:
        if not app.names and slug in ("overview","explorer","compare","radar","declines","quality"):
            view=unavailable
        app.pages[slug] = st.Page(partial(view,app),title=name+" · AutoPay Radar",
            url_path=slug,default=slug=="home")
    page = st.navigation(list(app.pages.values()),position="hidden")
    app.sidebar(page.url_path)
    with st.container(horizontal=True,vertical_alignment="center",key="menubar"):
        ui.brand()
        if not page.url_path:
            app.link("overview","Business Dashboard","hero_dash")
            app.link("methodology","Methodology","guide")
            app.link("about","About","about_link")
        st.html(f'<span class="source">{app.disclosure}</span>')
        st.button("Clear My Data",icon=":material/delete:",on_click=clear_data,
                  key="clear_session" if page.url_path else "clear_home")
    if S.pop("cleared",False):
        st.success("Session cleared. Inputs and saved plans have been reset.")
    page.run()
    if page.url_path and page.url_path not in ("history","safety","privacy"):
        st.caption(welcome.PRIVACY)


def unavailable(app):
    st.info("Bank benchmarks are unavailable. Use your own assumptions in the planner.")
    app.link("planner","Open Business Planner","manual_fallback","primary")
