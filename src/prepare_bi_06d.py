"""Create the release candidate from verified staged exports and 06C presentation files."""
from .phase06d import ROOT,S,MASTER,STEM
from pathlib import Path
import json,shutil,subprocess,sys

V=ROOT/'releases/06D'
P=V/'powerbi'


def prepare():
    for folder in ('reports','notebooks','excel','sql','data/processed'):
        shutil.copytree(S/folder,V/folder,dirs_exist_ok=True)
    for folder in ('AutoPay_Radar.Report','AutoPay_Radar.SemanticModel','tools'):
        shutil.copytree(ROOT/'powerbi'/folder,P/folder,dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('.pbi','.platform','__pycache__'))
    shutil.copyfile(ROOT/'powerbi/AutoPay_Radar.pbip',P/'AutoPay_Radar_06D.pbip')
    for folder in ('screenshots','documentation','design'):
        (P/folder).mkdir(exist_ok=True)
    tool=P/'tools/build_model.py'
    code=tool.read_text(encoding='utf8').replace("P/'AutoPay_Radar.pbip'","P/'AutoPay_Radar_06D.pbip'")
    code=code.replace("'is_original','in_balanced_cohort'","'is_original','in_phase05d','in_balanced_cohort'")
    code=code.replace("cols.update(is_original=", "cols.update(in_phase05d='boolean',is_original=")
    code=code.replace('Result = Table.RemoveColumns(Evidence,',
        'Frozen = Table.AddColumn(Evidence, "in_phase05d", each Logical.FromText([audit]{0}[in_phase05d]), type logical),\n    Result = Table.RemoveColumns(Frozen,')
    code=code.replace('Expanded 34','Current balanced').replace("'Current balanced','Original 39'","'Current balanced','05D historical','Original 39'")
    code=code.replace('    "Original 39", CALCULATE({expr}', '''    "05D historical", CALCULATE({expr}, KEEPFILTERS(Fact_Execution[in_phase05d] = TRUE())),
    "Original 39", CALCULATE({expr}''')
    code=code.replace("    display_columns(existing['model'])", """    existing['model']['expressions'][0]['expression']=param
    for t in existing['model']['tables']:
        if t['name'] in ('Fact_Execution','Cohort'):
            replacement=next(obj for obj in tables if obj['name']==t['name'])
            t['partitions'][0]['source']=replacement['partitions'][0]['source']
            if t['name']=='Fact_Execution' and not any(col['name']=='in_phase05d' for col in t['columns']):
                t['columns'].append(next(col for col in replacement['columns'] if col['name']=='in_phase05d'))
    display_columns(existing['model'])""")
    tool.write_text(code,encoding='utf8')
    for script in (tool,P/'tools/build_report.py'):
        subprocess.run([sys.executable,'-B',str(script)],check=True)
    t=P/'tools/Test-Desktop.ps1'
    t.write_text(t.read_text(encoding='utf8').replace('Expanded 34','Current balanced'),encoding='utf8')
    t=P/'tools/validate.py'
    code=t.read_text(encoding='utf8').replace('release 05D','release 06D').replace('_v2.xlsx','_v3.xlsx').replace('v2 Master','v3 Master')
    code=code.replace('.eq(15).all()', '.eq(master.reporting_month.nunique()).all()')
    code=code.replace('[1100,681,56,15,65,354,34,510,195,0]','[1100,857,56,19,89,154,34,646,195,0]')
    code=code.replace('[3,16,13,2]','[3,16,12,3]').replace('len(changed)==3','len(changed)==4')
    code=code.replace('"Expanded 34":panel','"Current balanced":panel,"05D historical":f.loc[ledger.index[ledger.in_phase05d]]')
    code=code.replace('confirmed.sum() == 15','confirmed.sum() == 19').replace('held.sum() == 419','held.sum() == 243')
    code=code.replace('    for row in live["groupsByCohort"]:', '''    assert {row["Population"] for row in live["groupsByCohort"]}=={"05D historical","Current balanced","Original 39","All eligible"}
    assert ledger.in_phase05d.sum()==510
    for row in live["groupsByCohort"]:''')
    code=code.replace('periods.MeanRate.isna().sum() == 7', 'periods.MeanRate.isna().sum() == inventory.rate_eligible_rows.eq(0).sum()')
    code=code.replace('len(paired) == 10', 'len(paired) == int((inventory.rate_eligible_rows.gt(0) & inventory.rate_eligible_rows.shift().gt(0)).sum())')
    code=code.replace('assert all(v is None for v in live["singlePeriod"].values())','assert live["singlePeriod"]["SD"] is None and live["singlePeriod"]["Strong"] is None\n    equal(live["singlePeriod"]["Latest"],delta.loc["2025-08-01"].mean())')
    t.write_text(code,encoding='utf8')


if __name__=='__main__':
    prepare()
