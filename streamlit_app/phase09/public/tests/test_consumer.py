from radar.consumer import prepare,simulate,sweep,fees,money,paise
import pytest


def schedule(items,year=2026):
    return prepare([dict(Name=str(i),Day=day,Amount=value,Type=kind)
                    for i,(day,value,kind) in enumerate(items)],year,2)


def test_example():
    e=schedule([(3,12000,"AUTOPAY"),(7,5000,"AUTOPAY"),(10,30000,"INCOME"),(15,2000,"AUTOPAY")])
    r=simulate(1000000,e)
    assert [x["After"] for x in r["ledger"]]==[1000000,500000,3500000,3300000]
    assert r["buffer"]==700000 and r["outstanding"]==1200000
    assert r["paid"]==2 and r["bounces"]==1 and round(r["readiness"],2)==66.67
    frame=sweep(1000000,e,False,0)
    assert list(frame.Day)==list(range(1,29))
    assert frame.Buffer.tolist()==[700000]*10+[0]*18
    assert frame.Bounces.tolist()==[1]*10+[0]*18


@pytest.mark.parametrize("first",[True,False])
def test_sequence(first):
    e=schedule([(3,10,"INCOME"),(3,5,"INCOME"),(3,15,"AUTOPAY"),(3,20,"PLANNED_EXPENSE")])
    r=simulate(0,e,first)
    assert r["bounces"]==int(not first)
    assert r["unfunded"]==2000 and r["income"]==1500
    assert r["buffer"]==(2000 if first else 3500)
    assert r["auto_buffer"]==(0 if first else 1500)
    for offset in [-1,0]:
        assert bool(simulate(r["buffer"]+offset,e,first)["difficulties"])==(offset<0)


@pytest.mark.parametrize("year,last",[(2024,29),(2025,28),(2000,29),(2100,28)])
def test_leap(year,last):
    e=schedule([(29,10,"AUTOPAY"),(31,5,"AUTOPAY")],year)
    assert [x["day"] for x in e]==[last,last]
    assert simulate(0,e)["bounces"]==2
    assert simulate(0,e)["buffer"]==1500


def test_fees():
    assert fees(2,500,400,0)["Total"]==180000
    assert fees(1,500,400,0,2)["Total"]==180000
    assert fees(3,22,15,0,0)["Total"]==0
    assert simulate(0,[])["readiness"] is None
    assert paise("12.34")==1234
    assert money(1000000001)=="₹1,00,00,000.01"


@pytest.mark.parametrize("v",[-1,"inf","nan","0.001",None])
def test_amount(v):
    with pytest.raises(ValueError):paise(v)
