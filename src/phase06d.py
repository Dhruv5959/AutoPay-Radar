"""Rebuild the private 06D staging area from pinned local evidence.

Run python -m src.phase06d. Never changes 05D inputs or active outputs.
"""
import json
import shutil
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP

import pandas as pd

from . import pipeline as etl
from .config import ROOT, RATES, MONTHS, PERIODS
from .inventory import periods
from .extract import COLUMNS, read_file
from .master import read_release, workbook, STEM
from .master_checks import reconcile_exports
from .recovery import digest, displayed, SOURCE, MASTER, HISTORICAL, panel_mask
from .mysql_audit import check

S = ROOT / 'data/staging/06d'
D = S / 'reports'
E = Path('data/evidence/phase06d')
MANUAL = Path('data/manual_source_verification')
REASONS = {
    '2025-06':'New June execution download agrees with the live table. Archive the May copy.',
    '2025-07':'July 2025 confirmed independently. The 2026 copy has the wrong year.',
    '2026-01':'January agrees with its selector. February repeats the title with different data.',
    '2026-02':'February download has a January heading. Website transcription retained separately.',
    '2026-04':'April agrees in all displayed fields. The May download conflicts with its own selector.',
    '2026-05':'May download disagrees with the website. A corrected execution workbook is required.',
    '2026-07':'Historical download belongs to July 2025. No matching July 2026 download received.'}
HELD = {'2026-02','2026-05','2026-07'}
FIELDS = ['total_volume',*RATES]


def label(value):
    return ' '.join(value.split()).casefold()


def read_candidate(path, month):
    rel = path.relative_to(S).as_posix()
    meta = pd.Series(dict(source_path=rel,source_file=path.name,source_hash=digest(path),filename_month=month))
    profiles, entries = read_file(S,meta)
    check(len(profiles)==1,rel)
    frame = pd.DataFrame(entries,columns=COLUMNS,dtype=object)
    # Only the four transcriptions have two one-cell notes after rank 50.
    if path.name.startswith('AutoPay_'):
        check(len(frame)==52 and frame.iloc[50:][['bank_name_raw', *[k+'_raw' for k in FIELDS]]].isna().all().all()
              and frame.iloc[50:].serial_raw.str.len().gt(20).all(),rel)
        frame=frame.iloc[:50].copy()
    frame['rank_no']=frame.serial_raw.astype(int)
    frame=etl.numeric(frame).sort_values('rank_no')
    check(frame.rank_no.tolist()==list(range(1,51)) and frame.bank_name_raw.map(label).is_unique,rel)
    frame['label']=frame.bank_name_raw.map(label)
    return frame


def captures():
    for period in REASONS:
        evidence = S/E/(period+'.json')
        info=json.loads(evidence.read_bytes())
        sel="Mandate Execution\n"+MONTHS[int(period[-2:])-1][:3].title()+"\n"+period[:4]+"\nDownload"
        check(info['url']==SOURCE and sel in info['header'] and 'Top 50 Remitter Banks' in info['header'],period)
        site=displayed(info['rows'])
        check(len(set(v[0] for v in site.values()))==50,period)
        yield period,info,site


def review(old):
    register, detail, accepted, candidates = [],[],[],[]
    for month,info,site in captures():
        prior=old[old.filename_month.eq(month)]
        hist=S/prior.source_path.iloc[0]
        live=S/E/info['download'] if info['download'] else None
        by_name={v[0]:(rank,*v[1:]) for rank,v in site.items()}
        files=[hist,*sorted(f for f in (S/MANUAL).glob('*.xlsx') if periods(f.stem)==[month])]
        if live:
            files.append(live)
        check(len(files)>=2 and digest(hist)==prior.source_hash.unique().item(),month)
        for f in files:
            df=read_candidate(f,month)
            head=df.heading_month.iloc[0]
            trans=f.name.startswith('AutoPay_')
            if trans or f==live:
                check(df.numeric_valid.all(),f.name)
                if trans:
                    check(head==month,f.name)
            source_type=('HISTORICAL_WORKBOOK' if f==hist else 'OFFICIAL_WEBSITE_TRANSCRIPTION' if trans
                         else 'OFFICIAL_WORKBOOK' if live and digest(f)==digest(live) else 'UNVERIFIED_SOURCE')
            if f.parent==S/MANUAL:
                candidates.append(df)
            diffs=[]
            for row in df.itertuples():
                counterpart=by_name.get(row.label)
                values=[Decimal(str(getattr(row,k)))*(1 if j==0 else 100) for j,k in enumerate(FIELDS)]
                record=dict(month=month,source=f.relative_to(S).as_posix(),source_id=row.record_id,
                            rank=row.rank_no,bank=row.bank_name_raw,web_rank=counterpart[0] if counterpart else None,
                            rank_label_match=row.label==site[row.rank_no][0])
                for j,(key,val) in enumerate(zip(FIELDS,values),1):
                    web=counterpart[j] if counterpart else None
                    record[key+'_source']=float(val)
                    record[key+'_web']=float(web) if counterpart else None
                    record[key+'_diff']=val.quantize(Decimal('.01'),ROUND_HALF_UP)!=web if counterpart else None
                diffs.append(record)
            detail.extend(diffs)
            n=sum(bool(x[k+'_diff']) for x in diffs for k in FIELDS)
            matched=sum(x['web_rank'] is not None for x in diffs)
            aligned=sum(x['rank_label_match'] for x in diffs)
            if trans:
                check((aligned,n,matched)==(50,0,50),f.name)
            if f==live:
                if month=='2026-05':
                    check(matched==50 and n==199 and head==month,'Reopen May adjudication')
                else:
                    check((aligned,n,matched)==(50,0,50),f.name)
                if month not in HELD:
                    check(head==month and df.file_codes.eq('').all(),f.name)
                    accepted.append(dict(period=month,original_path=hist.relative_to(S).as_posix(),
                        original_hash=digest(hist),evidence_path=f.relative_to(S).as_posix(),
                        evidence_hash=digest(f),reference=SOURCE,access_date=info['utc'][:10],
                        decision='confirm' if digest(hist)==digest(f) else 'replace',reason=REASONS[month]))
            verified=month not in HELD and not trans and live and digest(f)==digest(live)
            register.append(dict(period=month,filename=f.name,heading=df.reporting_month_raw.iloc[0],
                source_type=source_type,location=f.relative_to(S).as_posix(),official_selector=SOURCE,
                retrieval_utc=info['utc'] if f==live else '',sha256=digest(f),
                web_capture_utc=info['utc'],web_screenshot_sha256=digest(S/E/(month+'.png')),
                web_table_sha256=digest(S/E/(month+'.json')),observations=len(df),columns=6,
                rank_label_matches=aligned,paired_labels=matched,numeric_differences=n,
                status='VERIFIED' if verified else 'WEB_ONLY' if trans else 'CONFLICTING_SOURCE',
                previous_issues='|'.join(sorted(set(prior.quality_issue_codes.str.split('|',regex=False).explode()))),
                decision='replace' if verified and month=='2025-06' else 'confirm' if verified else
                'candidate only' if trans else 'archive' if month=='2025-06' else 'hold',
                reason=REASONS[month]))
    check({r['period'] for r in accepted}==set(REASONS)-HELD,'Incomplete acceptance')
    reg=pd.DataFrame(register)
    reg.to_csv(D/'source_evidence.csv',index=False)
    pd.DataFrame(detail).to_csv(D/'website_comparisons.csv',index=False)
    manifest=S/'data/reference/official_downloads.csv'
    pd.concat([pd.read_csv(manifest),pd.DataFrame(accepted)]).to_csv(manifest,index=False)
    return reg,pd.concat(candidates,ignore_index=True)


def adjudicate(rows):
    # Preserve the original detectors. Resolve only the independently proven side of each pair.
    rows=rows.copy()
    rows[['record_id','filename_month','duplicate_codes']].to_csv(D/'pre_decision_anomalies.csv',index=False)
    for confirmed,conflict,code in [('2026-01','2026-02','SHARED_HEADING'),('2026-04','2026-05','MATCH_AT_2DP')]:
        for p in (confirmed,conflict):
            pair=rows[rows.filename_month.eq(p)]
            check(len(pair)==50 and pair.duplicate_codes.eq(code).all(),p)
        rows.loc[rows.filename_month.eq(confirmed),'duplicate_codes']=''
    return rows


def build():
    D.mkdir(exist_ok=True,parents=True)
    for folder in ('raw_data','data/raw','data/reference','data/evidence',str(MANUAL)):
        if (ROOT/folder).exists():
            shutil.copytree(ROOT/folder,S/folder,dirs_exist_ok=True)
    pins=json.loads((ROOT/'data/reference/phase06d_hashes.json').read_bytes())
    actual={p.relative_to(S).as_posix() for folder in (S/E,S/MANUAL)
            for p in folder.rglob('*') if p.is_file()}
    check(actual == set(pins), 'Unreviewed or missing evidence. Reopen the evidence review.')
    for key,value in pins.items():
        check(digest(S/key)==value,key)
    old=pd.read_parquet(ROOT/MASTER)
    reg,candidates=review(old)
    files,profile,raw=etl.extract(S)
    files,profile,raw,manifest=etl.apply_evidence(S,files,profile,raw)
    banks,mapped=etl.map_banks(S,etl.numeric(raw))
    flagged,profile=etl.anomalies(mapped,profile)
    review_map=etl.attach_review(etl.source_review(S,files),manifest)
    result=etl.validate(adjudicate(flagged),review_map)
    source,fact=etl.consolidate(raw,result)
    months=etl.calendar(files,profile,result)
    issues=etl.issue_report(result,months,files,profile)
    profile.to_csv(D/'file_profiles.csv',index=False)
    issues.to_csv(D/'data_quality_issues.csv',index=False)
    months.to_csv(D/'period_coverage.csv',index=False)
    etl.write_reports(S,result,profile,months,manifest)
    etl.export(S,source,fact,banks,months,issues)
    frames=read_release(S)
    master=frames['Master_Data']
    print(master.validation_status.value_counts(),master.reporting_month.nunique(),
          master.in_balanced_cohort.sum(),master[master.is_rate_eligible].bank_id.nunique())
    print(master[master.filename_month.isin(REASONS)].groupby(['filename_month','validation_status']).size())
    return old,frames,reg,candidates


def finish():
    old,frames,reg,inputs=build()
    master=frames['Master_Data']
    # Side-by-side transitions include every slot. Replacement links follow exact labels,
    # with rank used only for unmatched source slots, never as a bank identity.
    check(master.groupby('filename_month').size().eq(50).all(),'Unexpected population')
    prior=old.set_index('record_id')
    before=prior[prior.is_rate_eligible]
    current=master.set_index('record_id')
    pd.testing.assert_frame_equal(before.drop(columns='in_balanced_cohort'),
        current.loc[before.index].drop(columns='in_balanced_cohort'),check_exact=True)
    check(set(prior.index)<=set(current.index)|set(frames['Superseded_Archive'].record_id),'lost history')
    check(set(old[old.in_balanced_cohort].record_id)<=set(master[master.is_rate_eligible].record_id),'old panel')
    check(set(old[panel_mask(old,HISTORICAL)].record_id)==set(master[panel_mask(master,HISTORICAL)].record_id),'five months')
    static=master[master.filename_month.isin(HELD)]
    check(static.validation_status.eq('quarantined').all(),'Candidate leak')
    known=set(master[master.source_verified].filename_month.unique())
    check(panel_mask(master,sorted(known)).equals(master.in_balanced_cohort),'panel')
    _,inputs=etl.map_banks(S,inputs)
    inputs['candidate_source']='official workbook'
    trans=inputs.source_file.str.startswith('AutoPay_')
    inputs.loc[trans,'candidate_source']='website transcription'
    inputs['web_candidate_only']=trans
    # A corroborating copy can support an active workbook without being loaded twice.
    inputs['evidence_status']=inputs.source_path.map(reg.set_index('location').status)
    inputs['source_verified']=inputs.evidence_status.eq('VERIFIED')
    inputs['rate_eligible']=False  # No separate fact for a manual copy.
    inputs['volume_eligible']=False
    inputs['publication_ready']=False
    inputs.to_csv(D/'candidate_observations.csv',index=False)
    transitions=[]
    for month,group in master.groupby('filename_month'):
        previous=old[old.filename_month.eq(month)]
        check(len(previous)==len(group),month)
        # Use physical IDs for unchanged files. The old June file never establishes June identities.
        earlier=previous.set_index('record_id')
        june=month=='2025-06'
        if june:
            earlier=previous.set_index('source_row')
        for row in group.itertuples():
            past=earlier.loc[row.source_row if june else row.record_id]
            oldid=previous.loc[previous.source_row.eq(row.source_row),'record_id'].item() if june else row.record_id
            r=dict(filename_month=month,previous_id=oldid,record_id=row.record_id,
                linkage='physical slot only, not a bank match' if june else 'same record',
                prior_bank=past.bank_name_raw,bank_name=row.bank_name_raw,bank_id=row.bank_id,
                previous_status=past.validation_status,new_status=row.validation_status,
                previous_issues=past.quality_issue_codes,remaining_issues=row.quality_issue_codes,
                previous_path=past.source_path,new_path=row.source_path,previous_hash=past.source_hash,
                new_hash=row.source_hash,decision='recovered' if row.is_rate_eligible and not past.is_rate_eligible
                else 'held' if not row.is_rate_eligible else 'retained',
                reason=REASONS.get(month,'Unchanged 05D disposition'))
            for k in RATES:
                r['previous_'+k]=past[k]
                r[k]=getattr(row,k)
            transitions.append(r)
    transitions=pd.DataFrame(transitions)
    check(transitions.previous_id.is_unique and transitions.record_id.is_unique,'Repeated transition')
    transitions.to_csv(D/'transitions.csv',index=False)
    # Compare website alternatives separately at displayed precision including unsupported identities.
    alternatives=[]
    for month,g in inputs.groupby('filename_month'):
        preferred=g[g.web_candidate_only] if g.web_candidate_only.any() else g
        check(len(preferred)==50 and preferred.label.is_unique,month)
        prev=old[old.filename_month==month]
        now=master[master.filename_month==month]
        for t in preferred.itertuples():
            rec=dict(period=month,candidate_id=t.record_id,bank=t.bank_name_raw,bank_id=t.bank_id,
                     candidate_identity_valid=t.identity_valid,candidate_path=t.source_path,
                     candidate_hash=t.source_hash,candidate_type=t.candidate_source,
                     reason=REASONS[month],candidate_decision='web only' if t.web_candidate_only else 'workbook corroborated')
            for key in FIELDS:
                rec[key]=getattr(t,key)
            for prefix,ds in [('previous',prev),('active',now)]:
                match=ds[ds.bank_name_raw.map(label)==t.label]
                how='exact label' if len(match)==1 else 'no unique match'
                if t.identity_valid:
                    test=ds[(ds.bank_id==t.bank_id)&ds.identity_valid]
                    if len(test)==1:
                        match,how=test,'verified bank ID'
                rec[prefix+'_link']=how
                if len(match)==1:
                    first=match.iloc[0]
                    for key in ['record_id','bank_name_raw','source_path','source_hash','validation_status','quality_issue_codes',*FIELDS]:
                        rec[prefix+'_'+key]=first[key]
            alternatives.append(rec)
    comparison=pd.DataFrame(alternatives)
    comparison.to_csv(D/'candidate_comparison.csv',index=False)
    may=comparison[comparison.period=='2026-05'].copy()
    for key in FIELDS:
        factor=1 if key=='total_volume' else 100
        may[key+('_difference' if factor==1 else '_change_pp')]=((may[key]-may['previous_'+key])*factor).round(2)
    may.to_csv(D/'may_2026_by_bank.csv',index=False)
    frames.update(Source_Evidence=reg,Eligibility_Transition=transitions,
        Recovery_Summary=transitions.groupby(['filename_month','previous_status','new_status','decision']).size().reset_index(name='records'))
    base=S/MASTER.with_suffix('')
    master.to_parquet(base.with_suffix('.parquet'),index=False)
    master.to_csv(base.with_suffix('.csv'),index=False)
    path=S/'excel'/(STEM+'_v3.xlsx')
    path.parent.mkdir(exist_ok=True)
    workbook(path,frames)
    reconcile_exports(path,base,frames)
    print(comparison.groupby(['period','previous_link']).size())


if __name__=='__main__':
    finish()
