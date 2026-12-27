"""Import boundaries, schema hints and safe user-facing diagnostics."""
from io import BytesIO
from pathlib import Path
import tomllib

import pandas as pd
import pytest
from openpyxl import Workbook

from radar import files as f
from radar.imports import other_module, sample

MONTH = (2026, 11)


def test_picker_matches_validator(monkeypatch):
    from streamlit import config
    from radar import imports
    path = Path(__file__).resolve().parents[1] / ".streamlit/config.toml"
    settings = tomllib.loads(path.read_text())["server"]
    assert settings["maxUploadSize"] * 1024**2 > f.MAX_BYTES  # multipart envelope
    monkeypatch.setattr(config, "get_option", lambda key: settings[key.split(".")[1]])
    monkeypatch.setattr(config, "set_option", lambda key,v: settings.update(maxUploadSize=v))
    monkeypatch.setattr(imports.st, "file_uploader", lambda *a,**kw: None)
    imports.choose_file("history")
    assert settings["maxUploadSize"] * 1024**2 == f.MAX_BYTES
    with pytest.raises(f.UploadError,match="2,097,153 bytes"):
        f.read_file("file.csv",b"a"*(f.MAX_BYTES+1))


@pytest.mark.parametrize("columns,period,target", [
    (f.ATTEMPTS, MONTH, "history"), (f.EVENTS, None, "safety"),
    (["transaction_id","transaction_date","outcome"], MONTH, "history"),
    (["date","description","type","amount_inr"], None, "safety"),
    (["date","amount"], None, None), (["amount","date"], MONTH, None),
    (f.EVENTS, MONTH, None), (f.ATTEMPTS, None, None),
    (["attempt_id","attempt_date","decision"], None, None),
])
def test_schema(columns,period,target):
    assert other_module(columns,period)==target


@pytest.mark.parametrize("ext",["csv","xlsx"])
def test_limits_with_schema(ext):
    frame=pd.DataFrame({"attempt_id":range(5473),"attempt_date":"2026-11-01","status":"SUCCESS"})
    def read(df):
        data=f.csv_bytes(df) if ext=="csv" else f.workbook({"Template":df})
        return f.read_file("file."+ext,data)
    assert len(read(frame.iloc[:5000]))==5000
    with pytest.raises(f.UploadError,match="5,473.*5,000") as error:
        read(frame)
    assert other_module(error.value.headers,MONTH)=="history"


@pytest.mark.parametrize("data,reason",[
    (b"a,b\n1,2,3","Row 2 has 3 columns"),
    (b"a,b\n1,=example","Row 2, column 2 contains a formula"),
    (b"a,b\n1,\xff","UTF-8"),
    (b"a,b\n","0 data rows"),
    (b"a,b\n1,"+b"x"*161,"161 characters"),
    (b"a,b\n"+b"x,"*20+b"y","21 columns"),
    (b"a,a\n1,2\n","distinct nonempty headers"),
])
def test_diagnostics(data,reason):
    with pytest.raises(f.UploadError,match=reason):
        f.read_file("file.csv",data)


def test_security_precedes_workbook_hints():
    buf=BytesIO()
    wb=Workbook()
    wb.active.append(f.ATTEMPTS)
    wb.active["A6000"]="=SUM(1,2)"
    wb.save(buf)
    with pytest.raises(f.UploadError,match="formulas"):
        f.read_file("unsafe.xlsx",buf.getvalue())


def test_month_selection_never_changes_dates():
    source=sample(MONTH)
    valid,issues,_=f.validate(source,(2026,12))
    assert valid.empty and issues.Reason.eq("Outside selected month").all()
    assert len(f.validate(source,MONTH)[0])==len(source)
