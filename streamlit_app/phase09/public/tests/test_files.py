import pandas as pd
import pytest
from radar import files as f
from radar.imports import sample


@pytest.mark.parametrize("ext",["csv","xlsx"])
def test_templates(ext):
    for period in [None,(2024,2)]:
        frame=sample(period)
        content=f.csv_bytes(frame) if ext=="csv" else f.workbook({"Template":frame})
        read=f.read_file("input."+ext,content)
        valid,issues,dup=f.validate(read,period)
        assert len(valid)==5 and not dup and "Rejected" not in issues.Action.tolist()
        if not period:
            totals=f.breakdown(valid,"bank_name")
            assert totals.SUCCESS.sum()==1 and totals.FAILED.sum()==2
            ledger=f.obligations(valid,True)
            assert len(ledger)==4 and ledger.Recovered.sum()==1
            assert ledger.Value.isna().sum()==2


@pytest.mark.parametrize("name,data",[("x.txt",b"abc"),("x.csv",b""),("x.csv",b"abc"),
    ("x.xlsm",b"PK"),("x.csv",b"PK\x03\x04"),("x.xlsx",b"csv"),pytest.param("x.csv",b"x"*(f.MAX_BYTES+1),id="oversized"),
    ("x.csv",b"a,b\n1,=1+1"),("x.csv",b"a,b\n1,2,3")])
def test_refused(name,data):
    with pytest.raises(ValueError):f.read_file(name,data)


def test_validation():
    with pytest.raises(ValueError):f.validate(sample().drop(columns="status"))
    data=sample()
    data.at[0,"attempt_id"]="T2"
    data.at[2,"attempt_date"]="2024-02-31"
    data.at[3,"status"]="mystery"
    valid,notes,dup=f.validate(data)
    assert len(valid)==2 and dup==2 and set(valid.status)=={"UNKNOWN"}
    assert len(notes)==5
    valid,_,_=f.validate(data,mapping={"MYSTERY":"SUCCESS"})
    assert valid.status.iloc[0]=="SUCCESS"
    events=sample((2024,2))
    events.at[0,"event_type"]="BAD"
    assert len(f.validate(events,(2024,2))[0])==4
    assert f.validate(events,(2024,3))[0].empty


def test_unreliable():
    df=sample().iloc[:2].copy()
    df.at[1,"amount"]=700
    data,notes,_=f.validate(df)
    assert len(notes)==2 and f.obligations(data,True).Value.isna().all()
    df.at[1,"amount"]=500
    data=f.validate(df)[0]
    assert f.obligations(data,True).Value.sum()==50000
    assert f.obligations(data).Value.isna().all()


def test_sanitize():
    for text in [" =1+1","+x","-cmd","@formula","\tbad"]:
        assert f.safe(text).startswith("'")
    assert f.safe(-2)==-2


def test_formula_rejected():
    from io import BytesIO
    buf=BytesIO()
    from openpyxl import Workbook
    wb=Workbook()
    wb.active.append(["a","b"])
    wb.active.append(["=1+2","other"])
    wb.save(buf)
    with pytest.raises(ValueError):f.read_file("book.xlsx",buf.getvalue())
