"""Phase 06D release checks, separate from the immutable 05A/05D regressions."""
import csv
from decimal import Decimal
import json
from zipfile import ZipFile

import nbformat
import numpy as np
import pandas as pd
from PIL import Image
import pytest

from src.phase06d import (S, ROOT, MASTER, E, REASONS, HELD, RATES, STEM, captures,
                          digest, read_candidate, panel_mask, HISTORICAL, label)
from src.config import RATE_TOLERANCE
from src.transform import rate
from src.release_06d import run
from src.business_analysis import reporting_tables
from src.mysql_audit import compare_rows
from src.master import read_release

V = ROOT / 'releases/06D'
R = V / 'reports'
O = R / 'analytical_outputs'
B = V / 'powerbi'
BASE = ROOT / 'data/backups/pre_06d_20261227'
pytestmark = pytest.mark.skipif(not (V / MASTER).exists(), reason='Private 06D release absent')


@pytest.fixture(scope='module')
def master():
    return pd.read_parquet(V / MASTER)


@pytest.fixture(scope='module')
def sql():
    return run()


def test_backup_and_v2():
    manifest = list(csv.DictReader((BASE/'manifest.csv').open(encoding='utf8')))
    with ZipFile(BASE/'snapshot.zip') as z:
        assert len(z.namelist()) == len(manifest) and z.testzip() is None
        for r in manifest:
            name = r['path']
            assert z.getinfo(name).file_size == int(r['bytes'])
            if name.startswith(('raw_data/', 'data/raw/', 'excel/', 'data/reference/', 'data/processed/')):
                assert digest(ROOT/name) == r['sha256']
    v2 = pd.read_excel(ROOT/'excel'/(STEM+'_v2.xlsx'),sheet_name='Master_Data',
                       dtype={k: str for k in ['total_volume_raw', *[r+'_raw' for r in RATES]]})
    assert v2.superseded_by_hash.isna().all()
    v2['superseded_by_hash'] = ''  # Active rows store this empty string as an empty Excel cell.
    compare_rows(pd.read_parquet(ROOT/MASTER), v2, 'archived v2')


def test_evidence_seven_months():
    entries = pd.read_csv(R/'source_evidence.csv')
    assert set(entries.period) == set(REASONS)
    pins = json.loads((ROOT/'data/reference/phase06d_hashes.json').read_bytes())
    assert all(digest(ROOT/k) == h for k,h in pins.items())
    assert all(digest(ROOT/t.location) == t.sha256 for t in entries.itertuples())
    for month, info, rows in captures():
        assert len(rows) == 50
        assert entries.loc[entries.period.eq(month),'web_screenshot_sha256'].eq(digest(ROOT/E/(month+'.png'))).all()
        assert bool(info['download']) or month == '2026-07'
    retry = json.loads((ROOT/E/'july_retry/2026-07.json').read_bytes())
    assert retry['rows'] == json.loads((ROOT/E/'2026-07.json').read_bytes())['rows']


@pytest.mark.parametrize('month',['2026-02','2026-04','2026-05','2026-07'])
def test_transcription_by_rank(month):
    register = pd.read_csv(R/'source_evidence.csv')
    row = register[(register.period==month) & (register.source_type=='OFFICIAL_WEBSITE_TRANSCRIPTION')]
    assert len(row) == 1 and row.status.item() == 'WEB_ONLY'
    t = read_candidate(S/row.location.item(),month)
    assert t.numeric_valid.all() and t.heading_month.eq(month).all()
    assert t.rank_no.tolist() == list(range(1,51)) and t.label.is_unique
    rows = next(rows for k,_,rows in captures() if k==month)
    for r in t.itertuples():
        web = rows[r.rank_no]
        assert label(r.bank_name_raw)==web[0]
        assert Decimal(str(r.total_volume))==web[1]
        np.testing.assert_allclose([r.approval_rate,r.bd_rate,r.td_rate],
                                   [float(v)/100 for v in web[2:]],rtol=0,atol=1e-12)


def test_percentage_scale_and_tolerance(master):
    assert rate('19.45%','s','')[0] == pytest.approx(.1945)
    assert rate(.1945,'n','0.00%')[0] == .1945
    assert rate(.1945,'n','General')[1] == 'AMBIGUOUS'
    assert rate(1.1,'n','0.00%')[1]=='OUT_OF_RANGE'
    v = master[master.is_rate_eligible][list(RATES)]
    assert v.notna().all().all() and ((v>=0)&(v<=1)).all().all()
    assert v.sum(axis=1).sub(1).abs().max() <= RATE_TOLERANCE+1e-12


def test_exact_and_display_conflicts(master):
    base = pd.read_parquet(ROOT/MASTER).groupby('filename_month').source_hash.first()
    new = master.groupby('filename_month').source_hash.first()
    assert base['2025-06'] == base['2025-05'] != new['2025-06']
    assert base['2025-07'] == base['2026-07'] == new['2025-07']
    assert new['2026-01'] != new['2026-02'] and new['2026-04'] != new['2026-05']
    audit = pd.read_csv(R/'website_comparisons.csv')
    live = audit[audit.source.str.startswith(E.as_posix()+'/')]
    cols = ['total_volume_diff','approval_rate_diff','bd_rate_diff','td_rate_diff']
    assert live[live.month.eq('2026-05')][cols].sum().tolist() == [50,50,50,49]
    assert live[live.month.eq('2026-04')][cols].sum().sum() == 0
    assert live[live.month.eq('2026-05')].web_rank.nunique()==50


def test_no_unsupported_promotion(master):
    confirmed = master[master.source_verified]
    assert confirmed.heading_month.eq(confirmed.filename_month).all()
    assert set(master[~master.source_verified].filename_month)==HELD
    assert master[master.filename_month.isin(HELD)].validation_status.eq('quarantined').all()
    assert not master.source_path.str.contains('manual_source_verification').any()
    assert not master[['volume_eligible','publication_ready']].any().any()
    assert master.total_attempts_est.isna().all()
    assert master.volume_unit.eq('unknown').all()


def test_record_lineage_and_transitions(master):
    old = pd.read_parquet(ROOT/MASTER)
    tx = pd.read_csv(R/'transitions.csv')
    assert tx.previous_id.is_unique and set(tx.previous_id) == set(old.record_id)
    assert tx.record_id.is_unique and set(tx.record_id) == set(master.record_id)
    assert pd.crosstab(tx.previous_status,tx.new_status).loc['quarantined',
        ['validated','provisional','quarantined']].tolist()==[176,24,154]
    assert master.groupby('filename_month').size().eq(50).all()
    assert len(master)==len(old)==1100
    before = old[old.is_rate_eligible].set_index('record_id')
    after = master.set_index('record_id').loc[before.index]
    pd.testing.assert_frame_equal(before,after,check_exact=True)
    archive = read_release(S)['Superseded_Archive']
    assert len(archive)==100 and set(old.record_id)-set(master.record_id) <= set(archive.record_id)
    assert set(archive.superseded_by_hash)<=set(master.source_hash)
    assert set(master.record_id).isdisjoint(archive.record_id)


def test_identity_and_slots(master):
    x = pd.read_csv(R/'candidate_comparison.csv')
    assert x.candidate_id.is_unique and len(x)==350 and x.groupby('period').size().eq(50).all()
    assert x[x.previous_link=='verified bank ID'].candidate_identity_valid.all()
    assert x[x.previous_link=='no unique match'].previous_record_id.isna().all()
    assert master[master.is_rate_eligible][['structural_valid','identity_valid','numeric_valid','source_verified']].all().all()
    assert master[~master.identity_valid].is_rate_eligible.sum()==0
    assert not master[master.is_rate_eligible].duplicated(['reporting_month','bank_id']).any()


def test_dynamic_and_historical_cohorts(master):
    months = sorted(master.loc[master.source_verified,'filename_month'].unique())
    assert panel_mask(master,months).equals(master.in_balanced_cohort)
    assert master.in_balanced_cohort.sum()==master[master.in_balanced_cohort].bank_id.nunique()*len(months)
    ledger = pd.read_csv(O/'cohort_membership.csv')
    old = pd.read_parquet(ROOT/MASTER)
    assert set(ledger[ledger.in_phase05d].record_id)==set(old[old.in_balanced_cohort].record_id)
    assert set(ledger[ledger.in_original_five_month].record_id)==set(master[panel_mask(master,HISTORICAL)].record_id)
    assert ledger.in_original_five_month.sum()==195 and ledger.in_phase05d.sum()==510


def test_mysql_and_sql_pandas(sql,master):
    m,frames,checks,extra=sql
    pd.testing.assert_frame_equal(master,m,check_exact=True)
    assert len(checks)==22 and all(t['passed'] for t in checks.values())
    assert len(extra)==71 and extra['V18'].mismatched_banks.item()==0
    assert (O/'consolidated').exists()
    for k,frame in extra.items():
        assert len(pd.read_csv(O/'consolidated'/(k+'.csv'))) == len(frame),k


def test_export_reconciliation(sql):
    for key,frame in reporting_tables(sql[1]).items():
        actual=pd.read_csv(O/'powerbi'/(key+'.csv'))
        for col in ('date','month_start','reporting_month'):
            if col in actual:
                actual[col]=pd.to_datetime(actual[col])
        pd.testing.assert_frame_equal(frame.reset_index(drop=True),actual,check_dtype=False,atol=1e-12,rtol=0)


def test_governance_independence(master):
    d=json.loads((B/'documentation/Desktop_results.json').read_bytes())
    assert d['governance']==d['governanceFiltered']
    assert len(d['governanceByFile'])==master.filename_month.nunique()
    assert all(all(r[k]==v for k,v in d['governance'].items()) for r in d['governanceByFile'])
    assert d['governance']['Unknown']==d['governance']['Pending']==len(master)
    assert d['governance']['Publishable']==0
    assert json.loads((B/'documentation/Validation.json').read_bytes())['status']=='PASS'


def test_calendar_and_rolling():
    cal=pd.read_csv(O/'exploratory/calendar.csv')
    assert len(cal)==22 and cal.observed.eq(0).sum()==3
    assert cal.rolling_3m.notna().equals(cal.observed.gt(0).rolling(3).sum().eq(3))
    assert cal.matched_pp.notna().equals(cal.observed.gt(0).rolling(2).sum().eq(2))


def test_notebooks_and_screens():
    notebooks=list((V/'notebooks').glob('*.ipynb'))
    assert len(notebooks)==2
    for path in notebooks:
        cells=[c for c in nbformat.read(path,4).cells if c.cell_type=='code']
        assert [c.execution_count for c in cells]==list(range(1,len(cells)+1))
        assert not any(o.output_type=='error' for c in cells for o in c.outputs)
    shots=list((B/'screenshots').glob('*.png'))
    assert len(shots)==5
    for f in shots:
        with Image.open(f) as img:
            assert img.size==(1316,740)
            img.verify()


def test_06d_schema_and_historical_objects(sql):
    with (ROOT/'reports/analytical_outputs/consolidated/E05.csv').open(encoding='utf-8-sig') as f:
        original={tuple(r) for r in list(csv.reader(f))[1:]}
    current=set(sql[3]['E05'].itertuples(index=False,name=None))
    assert original <= current
    assert {name for name,kind in current-original}=={
        base+'_06d' for base in ['dim_bank','dim_date','fact_execution','v_master','v_rate_eligible',
        'v_balanced_cohort','v_historical','v_monthly_coverage','v_provisional','v_quarantined',
        'v_panel_05d_frozen','v_quality','v_lineage']}


def test_v3_excel_matches_facts(master):
    path=V/'excel'/(STEM+'_v3.xlsx')
    data=pd.read_excel(path,sheet_name='Master_Data',dtype={k:str for k in ['total_volume_raw',*[r+'_raw' for r in RATES]]})
    assert data.superseded_by_hash.isna().all()
    data['superseded_by_hash']=''
    compare_rows(master,data,'06D v3')
    audit=pd.read_excel(path,sheet_name='Eligibility_Transition')
    assert set(audit.record_id)==set(master.record_id)
    for k in RATES:
        np.testing.assert_allclose(audit[k],master[k],equal_nan=True,rtol=0,atol=1e-12)


def test_06d_live_mapping_and_april_comparison():
    c=pd.read_csv(R/'candidate_comparison.csv')
    apr=c[c.period.eq('2026-04')]
    assert (apr.previous_link=='verified bank ID').sum()==47
    assert apr.previous_link.eq('exact label').sum()==3
    for field in ['total_volume', *RATES]:
        np.testing.assert_allclose(apr['previous_'+field].round(2 if field=='total_volume' else 4),
                                   apr[field],rtol=0,atol=1e-12)
    diffs=pd.read_csv(R/'may_2026_by_bank.csv').filter(regex='change_pp|difference')
    assert diffs.notna().all().all() and diffs.ne(0).sum().tolist()==[50,50,50,49]


def test_06d_peer_context_and_bookmarks():
    doc=json.loads((B/'documentation/Desktop_results.json').read_bytes())
    a=doc['overall']
    np.testing.assert_allclose([a['Peer'],a['SD']],[doc['singleBank']['Peer'],doc['singleBank']['PeerSD']],atol=1e-12)
    assert doc['singlePeriod']['SD'] is None
    assert len(doc['groupsByCohort'])==4
    assert doc['singlePeriod']['Latest']==pytest.approx(pd.read_csv(O/'Q21.csv').set_index('reporting_month').at['2025-08-01','matched_pp'])
    info=json.loads((B/'documentation/Definition_QA.json').read_bytes())
    assert info['nav_links']==16 and info['slicer_targets']==8 and info['back']==['Bank detail']
    assert info['measures']==144 and info['relationships']==5 and info['tables']==11
    assert info['tooltip_links']['Governance methodology']==6


def test_06d_yoy_exact_lag(master):
    rates=master[master.is_rate_eligible].copy()
    rates['date']=pd.to_datetime(rates.reporting_month)
    old=rates[['date','bank_id','approval_rate']].copy()
    old.date+=pd.DateOffset(years=1)
    pairs=rates.merge(old,on=['bank_id','date'],validate='1:1')
    delta=100*(pairs.approval_rate_x-pairs.approval_rate_y)
    monthly=delta.groupby(pairs.date.dt.strftime('%Y-%m')).agg(['mean','count'])
    actual=pd.read_csv(O/'exploratory/matched_yoy.csv',index_col=0)
    assert monthly.index.equals(actual.index)
    np.testing.assert_allclose(monthly[['mean','count']],actual[['mean_pp','paired_banks']],rtol=0,atol=1e-10)
