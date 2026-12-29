"""Create isolated 06D objects, reconcile in one transaction and export locally."""
import json
import re
import pandas as pd
from .phase06d import S, D, MASTER, ROOT, HISTORICAL, panel_mask
from .business_analysis import catalog, normalize, reporting_tables
from .analytical_validation import validate
from .mysql_audit import check, compare_rows
from .mysql_import import populate, query, statements
from .mysql_local import connect

SCRIPT=S/'sql/AutoPay_Radar_Analysis.sql'
BUSINESS_CONTEXT = """Count each active record once and use all dispositions in the denominator.
Match the same bank in consecutive calendar months before comparing changes.
Use the five-month historical cohort to keep the April and May population fixed.
Compare paired changes in each decline category without attributing a cause.
Compare mean rank with rank after subtracting one population standard deviation.
Require three consecutive dates before reporting the balanced-panel average.
Rank complete histories by unweighted bank means over the same dates.
Exclude the focal bank from its monthly peer reference to avoid self-comparison.
Rank complete histories by technical declines and check the month count.
Compare average business declines within the same complete cohort.
Join each bank to its exact prior calendar month and retain the largest rises.
Keep the sign of the change so a fall remains distinguishable from an increase.
Use population SD over all confirmed dates to compare dispersion.
Compare each bank with the other eligible banks reporting on the same dates.
Use file months so unresolved files remain visible even without a reporting date.
Treat below-average approval and elevated variability as review signals only.
Classify only complete histories against medians and compare with the dashboard mean rule.
Measure the effect of entry and exit by subtracting the matched change from the list change.
Give every eligible reporting bank equal weight within its month.
Use the lowest means to prioritize review and inspect the observation count.
Normalize the two decline shares within each bank-month before averaging.
Low standard deviation indicates consistency even when the mean rate is low.
Compare each matched bank once and retain ties as a separate outcome.
Subtract the minimum from the maximum monthly approval rate in percentage points.
Keep incomplete histories visible while limiting comparable ranks to complete banks.
Rank within a month and compare approval with that month's reporting populations.
Report percentage points separately from changes relative to a prior rate.
Require consecutive dates to avoid treating a missing month as evidence of momentum.
Measure the spread of changes for the original January to May population.
Group changes at displayed precision without assuming that equal rounded values prove duplication.
Compare each observed follow-up with both historical endpoints for banks present on that date.
Do not fill gaps or count the last three available rows as three consecutive dates.
Compare the composition of declines among complete histories over time.
Interpret correlation in light of the three rates summing to approximately one.
Compare only adjacent observations with a defined decline denominator.""".splitlines()
EXTRA="""CREATE SQL SECURITY INVOKER VIEW v_panel_05d_frozen_06d AS
SELECT b.* FROM v_balanced_cohort_05d b;
CREATE SQL SECURITY INVOKER VIEW v_lineage_06d AS
SELECT n.record_id, n.source_hash, n.source_path, n.source_row, n.filename_month,
o.record_id AS previous_slot_id, o.source_hash AS previous_hash, o.validation_status AS prior_status,
n.validation_status FROM v_master_06d n JOIN v_master_05d o
ON n.filename_month=o.filename_month AND n.source_row=o.source_row;
CREATE SQL SECURITY INVOKER VIEW v_quality_06d AS
SELECT filename_month, validation_status, quality_issue_codes, COUNT(*) AS records
FROM v_master_06d GROUP BY filename_month, validation_status, quality_issue_codes;
"""


def version(text):
    return text.replace('_05d','_06d').replace('Phase 05D','Phase 06D')


def prepare_sql():
    target=S/'sql/business_analysis'
    target.mkdir(exist_ok=True,parents=True)
    for f in (ROOT/'sql/business_analysis').glob('*.sql'):
        (target/f.name).write_text(version(f.read_text(encoding='utf8')),encoding='utf8')
    script=version((ROOT/'sql'/SCRIPT.name).read_text(encoding='utf8'))
    def teach(match):
        return match[0] + '\n# ' + BUSINESS_CONTEXT[int(match[1])-1]
    script, total = re.subn(r'^# Q(\d+)\..*$',teach,script,flags=re.M)
    check(total == len(BUSINESS_CONTEXT), 'Missing business question')
    # Ancillary views are installed by Schema_06D.sql. Keep the practice script rerunnable.
    SCRIPT.write_text(script,encoding='utf8')
    (S/'sql/Practice_06D.sql').write_text('USE autopay_radar;\n\n# 1 data '+script.split('# 1 data ',1)[1],encoding='utf8')
    commands=[]
    for file in ('01_schema.sql','02_views.sql','05d_historical.sql'):
        for cmd in statements(file):
            if cmd.startswith(('USE ','CREATE DATABASE')):
                continue
            if file!='05d_historical.sql':
                cmd=re.sub(r'\b(dim_bank|dim_date|fact_execution|v_\w+|(?:ck|fk|uq)_\w+)\b',r'\1_06d',cmd)
            commands.append(version(cmd))
    commands.extend(x.strip() for x in EXTRA.split(';') if x.strip())
    (S/'sql/Schema_06D.sql').write_text('USE autopay_radar;\n'+';\n'.join(commands)+';\n',encoding='utf8')
    return commands


class VersionedInsert:
    def __init__(self,cursor):
        self.cursor=cursor

    def executemany(self,cmd,params):
        check(cmd.startswith('INSERT INTO ') and '_05d ' in cmd,'Wrong target')
        self.cursor.executemany(version(cmd),params)


def run(load=False):
    master=pd.read_parquet(S/MASTER)
    old=pd.read_parquet(ROOT/MASTER)
    commands=prepare_sql() if load else []
    with connect() as db, db.cursor() as c:
        c.execute('USE autopay_radar')
        c.execute("SELECT GET_LOCK('autopay_radar_05a_import', 5)")
        check(c.fetchone()[0]==1,'Import busy')
        try:
            c.execute('SHOW FULL TABLES')
            known=dict(c.fetchall())
            for cmd in commands:
                view=re.match(r'CREATE SQL SECURITY INVOKER VIEW (\w+)',cmd)
                if view and view[1] in known:
                    continue
                c.execute(cmd)
            db.commit()
            db.start_transaction(readonly=not load,consistent_snapshot=True)
            if load and not query(c,'SELECT count(*) AS n FROM fact_execution_06d').n.item():
                populate(VersionedInsert(c),master,stage1=True)
            compare_rows(old,query(c,'SELECT * FROM v_master_05d'),'05D')
            compare_rows(old[old.in_balanced_cohort],query(c,'SELECT * FROM v_panel_05d_frozen_06d'),'05D panel')
            for name,mask in dict(master=master.record_id.notna(),rate_eligible=master.is_rate_eligible,
                historical=panel_mask(master,HISTORICAL),balanced_cohort=master.in_balanced_cohort,
                provisional=master.validation_status.eq('provisional'),quarantined=master.validation_status.eq('quarantined')).items():
                compare_rows(master[mask],query(c,'SELECT * FROM v_'+name+'_06d'),name)
            check(query(c,'SELECT COUNT(DISTINCT record_id) n FROM v_lineage_06d').n.item()==len(master),'Lineage')
            check(query(c,'SELECT SUM(records) n FROM v_quality_06d').n.item()==len(master),'Quality')
            keys=query(c,"""SELECT constraint_type AS kind,count(*) AS n FROM information_schema.table_constraints
             WHERE table_schema=DATABASE() AND table_name IN ('dim_bank_06d','dim_date_06d','fact_execution_06d')
             GROUP BY constraint_type""").set_index('kind').n.to_dict()
            check(keys['PRIMARY KEY']==3 and keys['FOREIGN KEY']==3 and keys['UNIQUE']>=2 and keys['CHECK']>0,'Keys')
            generated=query(c,"""SELECT column_name AS gen_col FROM information_schema.columns WHERE table_schema=DATABASE()
              AND table_name='fact_execution_06d' AND generation_expression<>''""").gen_col.tolist()
            check('eligible_month' in generated,'Missing generated key')
            frames={k:normalize(query(c,v['sql'])) for k,v in catalog(S/'sql/business_analysis').items()}
            frames['eligible']=normalize(query(c,"""SELECT record_id,bank_id,bank_name,reporting_month,approval_rate,
                 bd_rate,td_rate,in_balanced_cohort FROM v_rate_eligible_06d ORDER BY bank_id,reporting_month"""))
            results=validate(master,frames,expanded=True)
            extra=consolidated(c)
            check(extra['V18'].mismatched_banks.item()==0,'Cohort mismatch')
            check(extra['Q06'].rolling_approval_pct.count()==frames['Q16'].loc[
                lambda d:d.bank_id.isin(frames['Q15'].bank_id)&d.complete.eq(1),'reporting_month'].nunique(),'Window mismatch')
            for a,b in [('Q05','Q15'),('Q31','Q14'),('Q32','Q16')]:
                check(len(extra[a])==len(frames[b]),a)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            c.execute("SELECT RELEASE_LOCK('autopay_radar_05a_import')")
            c.fetchall()
    if load:
        out=D/'analytical_outputs'
        for sub,sets in [('consolidated',extra),('powerbi',reporting_tables(frames)),('',frames)]:
            (out/sub).mkdir(parents=True,exist_ok=True)
            for k,df in sets.items():
                df.to_csv(out/sub/(k+'.csv'),index=False,encoding='utf-8-sig')
        cohort=frames['eligible'].copy()
        cohort['in_original_five_month']=cohort.record_id.isin(master.loc[panel_mask(master,HISTORICAL),'record_id'])
        cohort['in_phase05d']=cohort.record_id.isin(old.loc[old.in_balanced_cohort,'record_id'])
        fields=['bank_id','reporting_month']
        cohort['matched_to_prior_month']=pd.MultiIndex.from_frame(cohort[fields]).isin(pd.MultiIndex.from_frame(frames['Q10'][fields]))
        cohort.to_csv(out/'cohort_membership.csv',index=False)
        summary=dict(active=len(master),cells=master.size,keys=keys,generated=generated,comparisons=results,
                     consolidated_rows={k:len(v) for k,v in extra.items()},passed=True)
        (D/'sql_python_reconciliation.json').write_text(json.dumps(summary,indent=2))
    print('Master cells',master.size,'SQL',len(extra),'Pandas',len(results))
    return master,frames,results,extra

def consolidated(cursor, script_path=SCRIPT):
    """Run all three read-only sections in the same transaction as the row audit."""
    script = script_path.read_text(encoding="utf8")
    frames = {}
    for i, (prefix, count) in enumerate([("E", 17), ("V", 19), ("Q", 35)], 1):
        block = script.split(f"# {i} data " if i < 3 else "# 3 business ", 1)[1]
        block = block.split(f"# {i+1} ", 1)[0].split("\n", 1)[1]
        body = "\n".join(line for line in block.splitlines() if not line.strip().startswith("#"))
        commands = [cmd.strip() for cmd in body.split(";") if cmd.strip()]
        check(len(commands) == count, "Query inventory changed")
        for n, cmd in enumerate(commands, 1):
            key = f"{prefix}{n:02}"
            check(cmd.lower().startswith(("select ", "with ", "describe ", "show ")), key)
            if script_path == SCRIPT and cmd.lower() == "show full tables":
                # The saved 06D inventory predates the additional 06E objects.
                cmd += " WHERE RIGHT(`Tables_in_autopay_radar`, 4) <> '_06e'"
            frames[key] = normalize(query(cursor, cmd))
    return frames

if __name__=='__main__':
    run(load=True)
