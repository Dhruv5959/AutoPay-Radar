"""Exercise view controls independently of the multipage browser router."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
import pytest

ROOT=Path(__file__).resolve().parents[1]


def view(index):
    code = f"""from radar.main import Workspace,PAGES
from radar.demo import generate
from radar.metrics import validate
PAGES[{index}][3](Workspace(validate(generate()),True,None))"""
    return AppTest.from_string(code,default_timeout=25).run()


@pytest.mark.parametrize("i",range(9))
def test_view(i):
    app=view(i)
    assert not app.exception and not app.error


def test_cta():
    app=AppTest.from_file(str(ROOT/"app.py"),default_timeout=25).run()
    app.button(key="hero_dash").click().run()
    assert not app.exception and app.select_slider[0].label=="Reporting period"


def test_overview_filter_recovery():
    app=view(1)
    app.selectbox[0].select("Current balanced").run()
    app.multiselect[0].select("Asterwick Bank").run()
    assert not app.exception
    app.select_slider[0].set_range("Jun 23","Jun 23").run()
    assert app.info and not app.exception
    app.button[0].click().run()
    assert not app.exception and not app.multiselect[0].value and not app.info


def test_two_and_five():
    app=view(3)
    names=app.multiselect[0].options
    for n in [5,2,0]:
        app.multiselect[0].set_value(names[:n]).run()
        assert not app.exception and len(app.multiselect[0].value)==n
        if n: assert len(app.get("plotly_chart"))==5
    assert app.info
    app.button[0].click().run()
    assert len(app.multiselect[0].value)==3
    app.selectbox[0].select("Individual histories").run()
    assert not app.exception


def test_radar_single_month():
    app=view(4)
    app.radio[0].set_value("Median").run()
    app.select_slider[0].set_range("Jan 23","Jan 23").run()
    assert app.info and not app.exception and not app.get("plotly_chart")


def test_public_boundary():
    for f in ROOT.rglob("*"):
        if f.is_dir() or any(x in f.parts for x in [".venv","__pycache__",".pytest_cache"]):
            continue
        assert f.suffix not in {".csv",".parquet",".sql",".xlsx",".abf",".pbix",".pbip",".env",".db",".dpapi"}
        if f.suffix==".py" and "tests" not in f.parts:
            text=f.read_text(encoding="utf8").lower()
            assert not any(t in text for t in ["mysql.connector","private_data_loader","read_parquet","read_csv","query_params","sys.path"])
