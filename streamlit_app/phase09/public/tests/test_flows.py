import io
import pytest
import pandas as pd
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
from radar import files
from radar.imports import sample


def open_view(index,manual=False):
    data="None" if manual else "validate(generate())"
    return AppTest.from_string(f"""from radar.main import Workspace,PAGES
from radar.demo import generate
from radar.metrics import validate
PAGES[{index}][3](Workspace({data},True,None))""",default_timeout=20).run()


def tap(app,name):
    next(item for item in app.button if item.label==name).click().run()
    assert not app.exception


@pytest.mark.parametrize("index",range(9,17))
def test_route(index):
    app=open_view(index)
    assert not app.exception and not app.error


def test_manual_planning_without_benchmarks():
    app=open_view(9,True)
    tap(app,"Calculate outcomes")
    assert app.error
    app.number_input[1].set_value(80.0)
    tap(app,"Calculate outcomes")
    assert app.session_state["result"]["summary"]["Approved"]==800
    tap(app,"Save scenario")
    assert len(app.session_state["plans"])==1
    tap(app,"Reset all inputs")
    assert "result" not in app.session_state.filtered_state


def test_manual_schedule_without_benchmarks():
    app=open_view(12,True)
    tap(app,"Load ₹10,000 example")
    tap(app,"Run safety check")
    assert app.session_state["simulation"]["result"]["buffer"]==700000
    tap(app,"Clear schedule")
    assert "simulation" not in app.session_state.filtered_state


def test_reports():
    out=files.workbook({"Summary":pd.DataFrame({"Field":["=unsafe","@text","valid"],"Value":[100,200,0]})})
    sheet=load_workbook(io.BytesIO(out)).active
    assert sheet["A2"].data_type=="s" and sheet["A3"].value.startswith("'")
    assert sheet["B2"].value==100


def test_duplicate_date_formats():
    events=sample((2024,2))
    events.loc[len(events)]=["03/02/2024","emi","autopay","12000.0"]
    valid,issues,duplicates=files.validate(events,(2024,2))
    assert duplicates==2 and len(valid)==4


def test_clear():
    app=AppTest.from_string("""from radar.main import clear_data
import streamlit as st
if "epoch" not in st.session_state:
    for key in ["accepted","business","plans","simulation","events","fee_result","trial","result"]:
        st.session_state[key]="temporary"
st.button("Clear",on_click=clear_data)""").run()
    tap(app,"Clear")
    assert "temporary" not in app.session_state.filtered_state.values()
