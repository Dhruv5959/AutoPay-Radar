"""Page routing and separate widget and session values for persistent filters."""
from dataclasses import dataclass, field
from functools import partial
import pandas as pd
import streamlit as st

from . import ui, metrics as m
from . import landing, performance, investigation

PAGES = [
    ("home","Home","home",landing.home),
    ("overview","Overview","grid_view",performance.overview),
    ("explorer","Bank Explorer","account_balance",performance.explorer),
    ("compare","Compare Banks","compare_arrows",performance.compare),
    ("radar","Performance Radar","radar",performance.radar),
    ("declines","Decline Intelligence","trending_down",investigation.declines),
    ("quality","Data Quality","verified_user",investigation.quality),
    ("methodology","Methodology","menu_book",landing.methodology),
    ("about","About the Project","info",landing.about),
]
S = st.session_state


def widget_key(name):
    return f"widget_{name}_{S.get('generation_'+name,0)}"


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
        self.e = m.eligible(self.raw)
        self.dates = m.calendar(self.raw)
        self.panel = m.balanced(self.e,self.raw.loc[self.raw.verified,"month"].unique())
        self.names = sorted(self.e.bank.unique())
        self.defaults = m.profiles(self.panel).sort_values("approval",ascending=False).index[::4][:3].tolist()
        self.disclosure = ("Interactive portfolio demonstration using synthetic data." if self.demo
                           else "Private analysis · Local use only · Distribution restricted")

    def go(self, page):
        st.switch_page(self.pages[page])

    def link(self,page,label,key,kind="tertiary",icon=None):
        if st.button(label,key=key,type=kind,icon=icon):
            self.go(page)

    def header(self,name,question,tag="Workspace"):
        st.html(f'<div class="row"><div class="sectiontag">{tag}</div>'
                f'<span class="pill">{ui.period(self.dates)}</span></div>'
                f'<div class="pagehead">{name}</div><div style="color:#afc2d8">{question}</div>')
        st.caption(self.disclosure)

    def period_filter(self):
        dates = list(self.dates.strftime("%b %y"))
        bounds = S.get("keep_period",(dates[0],dates[-1]))
        a,b = st.select_slider("Reporting period",options=dates,
            value=bounds,key=widget_key("period"),on_change=persist,args=("period",))
        return self.dates[dates.index(a):dates.index(b)+1]

    def filters(self, *, scope=False):
        with st.container(border=True):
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
        with st.sidebar,st.container(key="sidebar",gap=None):
            ui.brand()
            for slug,name,symbol,_ in PAGES[1:]:
                if slug in ("overview","radar","methodology"):
                    group = dict(overview="Workspace",radar="Analytics",methodology="Project")[slug]
                    st.html(f'<div class="sectiontag">{group}</div>')
                if st.button(name,icon=f":material/{symbol}:",type="primary" if slug==route else "tertiary",
                             width="stretch",key="nav_"+slug):
                    self.go(slug)
            st.divider()
            self.link("home","Return to Home","return",icon=":material/arrow_back:")
            st.caption(self.disclosure)


def run(loader, *, demonstration=True, extension=None):
    st.set_page_config(page_title="AutoPay Radar",page_icon=str(ui.ASSETS/"favicon.png"),layout="wide")
    st.html(ui.ASSETS/"styles.css")
    try:
        with st.spinner("Preparing the analytical workspace…"):
            app = Workspace(m.validate(loader()),demonstration,extension)
    except (ValueError,KeyError,TypeError,OSError,AttributeError):
        st.error("The dataset is missing or failed validation. Check the local release and restart.")
        return
    for slug,name,symbol,view in PAGES:
        app.pages[slug] = st.Page(partial(view,app),title=name+" · AutoPay Radar",
            url_path=slug,default=slug=="home")
    page = st.navigation(list(app.pages.values()),position="hidden")
    if page.url_path:
        app.sidebar(page.url_path)
    page.run()
