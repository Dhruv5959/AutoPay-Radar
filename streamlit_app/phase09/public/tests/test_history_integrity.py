"""Attempt validity, obligation reliability and import security are separate checks."""
from io import BytesIO

import pandas as pd
import pytest
from openpyxl import Workbook

from radar import files as f


def history(statuses):
    return pd.DataFrame([[f"T{i}", "P1", f"2026-11-0{i}", "Example", 500, status,
                          "BUSINESS" if status=="FAILED" else "", i]
                         for i,status in enumerate(statuses.split(),1)],columns=f.ATTEMPTS)


@pytest.mark.parametrize("statuses,recovered,unresolved",[
    ("FAILED SUCCESS",1,0), ("FAILED FAILED SUCCESS",1,0),
    ("FAILED FAILED",0,1), ("FAILED PENDING",0,1),
    ("PENDING SUCCESS",None,None), ("SUCCESS SUCCESS",None,None),
    ("UNKNOWN SUCCESS",None,None), ("SUCCESS FAILED",None,None)])
def test_retry_trails(statuses,recovered,unresolved):
    accepted,notes,_=f.validate(history(statuses))
    totals,ledger=f.history_summary(accepted,True)
    assert totals["Attempts"]==len(statuses.split())
    assert totals["Confirmed recoveries"]==recovered
    assert totals["Unresolved obligations"]==unresolved
    assert ledger.Recovered.sum()==(recovered or 0)
    assert totals["Recovered value"]==(None if recovered is None else recovered*50000)
    if recovered is None:
        assert notes.Row.nunique()==len(accepted) and ledger.Value.isna().all()
    assert f.history_summary(accepted,False)[0]["Unique obligations"] is None


@pytest.mark.parametrize("column,value",[
    ("attempt_number",""),("attempt_number",3),("attempt_number",1),
    ("amount",501),("amount",""),("attempt_date","2026-10-31")])
def test_broken_history(column,value):
    frame=history("FAILED SUCCESS").astype(object)
    frame.at[1,column]=value
    accepted,notes,_=f.validate(frame)
    assert len(accepted)==2 and len(notes)==2
    totals,ledger=f.history_summary(accepted,True)
    assert ledger.Value.isna().all() and not ledger.Recovered.any()
    assert totals["Approval rate"]==50 and totals["Confirmed recoveries"] is None


def test_order_and_duplicate():
    data=history("FAILED SUCCESS").iloc[::-1].copy()
    data["attempt_date"]="2026-11-01"
    accepted,notes,_=f.validate(data)
    assert notes.empty and f.history_summary(accepted,True)[0]["Confirmed recoveries"]==1
    data["attempt_id"]="repeat"
    accepted,notes,duplicates=f.validate(data)
    assert accepted.empty and duplicates==2 and len(notes)==2


def test_no_completed_attempts():
    data=history("PENDING UNKNOWN")
    data["payment_id"]=["A","B"]
    data["attempt_number"]=1
    accepted,_,_=f.validate(data)
    totals,_=f.history_summary(accepted,True)
    assert totals["Approval rate"] is totals["Failure rate"] is None
    assert totals["Unresolved obligations"]==2 and totals["Last outcome failed"]==0
    assert f.breakdown(accepted,"bank_name")["Approval %"].isna().all()


@pytest.mark.parametrize("issue",["sheet","book","merged"])
def test_plain_workbook_only(issue):
    wb=Workbook()
    wb.active.append(["attempt_id","status"])
    if issue=="merged":
        wb.active.merge_cells("A2:B2")
    elif issue=="sheet":
        wb.active.protection.sheet=True
    else:
        wb.security.lockStructure=True
    stream=BytesIO()
    wb.save(stream)
    with pytest.raises(f.UploadError,match="Protected|merged"):
        f.read_file("bad.xlsx",stream.getvalue())
