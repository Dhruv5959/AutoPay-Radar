from fractions import Fraction as F
import numpy as np
import pandas as pd
import pytest
from radar.business import quick,goals,required,plan,cases,compare,allocate
from radar.benchmarks import portfolio,tier

def test_quick():
    r=quick(1000,80)
    assert (r["Approved"],r["Declined"],r["Business declines"])==(800,200,None)
    assert quick(1000,80,15,5)["Technical declines"]==50

def test_distribution():
    rows=[{"Bank":i,"Approval %":a,"Share %":w,"Attempts":10*w} for i,a,w in zip("ABC",[80,70,90],[50,30,20])]
    for exact in (True,False):
        r,t=plan(1000,rows,exact)
        assert (r["Approval %"],r["Approved"],r["Declined"])==(79,790,210)
        assert t.Allocated.sum()==1000
    for bad in (rows[:2],[rows[0],rows[0]]):
        with pytest.raises(ValueError):
            plan(1000,bad)

def test_goals():
    g=goals(2000,75,85)
    assert [g[k] for k in ["Current","Target","Additional","Change pp"]]==[1500,1700,200,10]
    assert required(800,80)==1000 and required(1,33)==4
    assert goals(100,0,20)["Relative %"] is None
    with pytest.raises(ValueError):required(1,0)
    assert list(cases(1000,65,75,85).Approved)==[650,750,850]
    with pytest.raises(ValueError):cases(100,70,65,90)
    assert compare([quick(5,50)]*2)["Approval count change"].sum()==0

@pytest.mark.parametrize("n,a",[(0,0),(1,50),(100,100),(7,0),(13,33.33)])
def test_round(n,a):
    r=quick(n,a)
    assert r["Approved"]+r["Declined"]==n
    assert allocate(n,[F(1,3)]*3)==[n//3+int(i<n%3) for i in range(3)]

@pytest.mark.parametrize("args",[(1,-5),(-1,5),(1,101),(1,90,9,2),(1,None),(3.5,20)])
def test_invalid(args):
    with pytest.raises(ValueError):quick(*args)

def test_joint():
    data=pd.DataFrame({"A":[10,90,10,90,10,90,10],"B":[90,10,90,10,90,10,np.nan]})
    weights=[F(1,2)]*2
    x,b,r=portfolio(data,weights)
    assert list(b)==[50,50,50] and len(x)==6 and r.mean()==50
    for n in (0,1,5):
        with pytest.raises(ValueError):portfolio(data.iloc[:n],weights)
    assert [tier(n) for n in [5,6,11,12]]==["Unavailable","Limited","Limited","Standard"]
