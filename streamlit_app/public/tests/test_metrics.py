from statistics import mean, pstdev
import numpy as np
import pandas as pd
import pytest
from radar import metrics as m
from radar.demo import generate


@pytest.fixture
def raw():
    return m.validate(generate())


def test_seed_and_population(raw):
    pd.testing.assert_frame_equal(raw,m.validate(generate()))
    assert not raw.equals(generate(23))
    assert 50<=raw.bank.nunique()<=60
    assert raw.month.nunique()==24
    assert raw.groupby("month").size().nunique()>1
    assert raw[m.RATES].ge(0).all().all() and raw[m.RATES].le(100).all().all()
    np.testing.assert_allclose(raw[m.RATES].sum(axis=1),100,atol=1e-10)
    assert not raw.duplicated(["bank","month"]).any()
    assert raw.status.nunique()==3


def test_independent_panel_and_cutoffs(raw):
    data = {}
    for row in raw.itertuples():
        if row.status=="Eligible":
            data.setdefault(row.bank,[]).append(row.approval)
    n=raw.loc[raw.verified,"month"].nunique()
    complete={k:v for k,v in data.items() if len(v)==n}
    panel=m.balanced(m.eligible(raw))
    assert len(complete)>=25 and set(panel.bank)==set(complete)
    ref=m.benchmarks(panel)
    assert ref==pytest.approx([mean(map(mean,complete.values())),mean(map(pstdev,complete.values()))])
    stats=m.classify(m.profiles(panel),ref)
    assert set(stats.group)==set(m.GROUPS)
    assert m.classify(stats.iloc[:1],ref).gap.iloc[0]==pytest.approx(stats.iloc[0].gap)
    assert m.benchmarks(panel,"Median")==pytest.approx([np.median(list(map(mean,complete.values()))),
                                                       np.median(list(map(pstdev,complete.values())))])


@pytest.mark.parametrize("n",[2,5])
def test_common_mode(raw,n):
    e=m.eligible(raw)
    names=sorted(e.bank.unique())[:n]
    common,months=m.comparison(e,names,True)
    individual,_=m.comparison(e,names,False)
    expected=set.intersection(*(set(e.loc[e.bank==b,"month"]) for b in names))
    assert set(months)==expected and len(common)==n*len(expected)
    assert len(individual)>=len(common)
    assert m.comparison(e,[],True)[0].empty
    assert m.comparison(e,names+["Absent"],True)[0].empty


def test_coverage_and_missing(raw):
    e=m.eligible(raw)
    dates=m.calendar(raw)
    x=m.changes(e,dates)
    missing=raw[~raw.verified].month.unique()
    assert m.monthly(e,dates).approval.isna().sum()==len(missing)
    bank=m.balanced(e).bank.iloc[0]
    for t in missing:
        after=t+pd.offsets.MonthBegin()
        assert pd.isna(m.detail(e,bank,dates).at[after,"change"])
        assert pd.isna(x.at[after,"Matched banks"])
    assert m.profiles(e[e.month==dates[0]]).sd.isna().all()
    assert (raw.status.ne("Eligible").sum()+len(e))==len(raw)


def test_matched(raw):
    e=m.eligible(raw)
    a,b=sorted(e.month.unique())[-2:]
    matched=m.pair(e,a,b)
    rates={month:{r.bank:r.approval for r in e[e.month==month].itertuples()} for month in [a,b]}
    keys=rates[a].keys()&rates[b].keys()
    assert matched["count"]==len(keys)
    assert matched["approval"]==pytest.approx(mean(rates[b][k]-rates[a][k] for k in keys))


@pytest.mark.parametrize("bad",["empty","missing","duplicate","range","sum","identity","unverified","null","status"])
def test_invalid(raw,bad):
    i=raw[raw.status=="Eligible"].index[0]
    if bad=="empty": raw=raw.iloc[:0]
    elif bad=="missing": raw=raw.drop(columns="month")
    elif bad=="duplicate": raw=pd.concat([raw,raw.iloc[[i]]])
    else:
        field,v=dict(sum=("approval",1),range=("approval",101),identity=("bank",""),
                     unverified=("verified",False),null=("technical",np.nan),status=("status","bad"))[bad]
        raw.loc[i,field]=v
    with pytest.raises(ValueError):
        m.validate(raw)
