"""Adapt the existing local notebooks for the private 06D release and execute them."""
import os
import re
import sys
import nbformat
from nbclient import NotebookClient
import pandas as pd
from .phase06d import S, ROOT, MASTER, D


def execute():
    os.environ['PATH']=str(ROOT/'.venv/Scripts')+os.pathsep+os.environ['PATH']
    os.environ['PYTHONPATH']=str(ROOT)
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
    (S/'notebooks').mkdir(exist_ok=True)
    (D/'figures/seaborn').mkdir(parents=True,exist_ok=True)
    data=pd.read_parquet(S/MASTER)
    size=int(data.in_balanced_cohort.sum())
    count=data.reporting_month.nunique()
    banks=data[data.in_balanced_cohort].bank_id.nunique()
    for name in ['05d_exploratory_analysis','AutoPay_Radar_Seaborn_Practice']:
        prod=name.startswith('05d')
        nb=nbformat.read(ROOT/'notebooks'/(name+'.ipynb'),4)
        for i,c in enumerate(nb.cells):
            a=c.source.replace('05d','06d').replace('05D','06D').replace('v2','v3')
            if c.cell_type=='markdown':
                if prod:
                    a=a.replace('Stage 1','Phase 06D').replace('seven without','three without').replace('all 15 confirmed months','all confirmed months').replace('bank?s','bank’s').replace('January?May','January–May')
                    if i==23:a='## Adjacent comparisons and rolling windows\nCompare the changing list with matched banks. Three-month averages require contiguous calendar months.'
                else:
                    if i in (18,23,28,33,38,45,50):
                        a='**Reading the result**  \n'+{18:'Compare status shares using the full active release.',23:'Compare only banks observed in every confirmed month.',28:'A break marks an unavailable reporting month.',33:'Histogram bin totals reconcile to the number of eligible observations.',38:'The IQR spans the middle half of observed approval rates.',45:'The chart uses peer means. The SQL sensitivity analysis uses medians.',50:'Blank cells are unavailable. Only observed rates have annotations.'}[i]
                    elif i in (0,3,9,11,51,53):
                        a={0:'# AutoPay Radar | Seaborn practice\nPrivate Phase 06D execution statistics',3:'## 03. Check the v3 master and typed fields',9:'## 05. Construct cohorts from eligible observations',11:'### Reconcile with the 06D SQL outputs',51:'## 07. Compare the May shift across populations',53:'The matched-bank and changing-list estimates answer different questions. The observations do not establish a cause. See the accompanying 06D business findings.'}[i]
                    else:
                        a=re.sub(r'(?i)\b15 (observed months|months|dates|observations)',lambda m:f'{count} '+m[1],a)
                        a=a.replace('the 15 rates',f'the {count} rates').replace('681','857').replace('510 cells',f'{size} cells').replace('seven missing','three missing')
            elif prod and i==1:
                a=a.replace('draw(number, results)','draw(number, results, root / "data/staging/06d/reports/figures/production")')
            elif not prod:
                if i==8:
                    a=a[:a.index('expected =')] + '''q = pd.read_csv(sql_dir / "Q01.csv").iloc[0]
q2 = pd.read_csv(sql_dir / "Q02.csv")
expected = {"Active rows":q.active_rows,"Fields":40,"Eligible rows":q.eligible_rows,
 "Provisional":q2.provisional_rows.sum(),"Quarantined":q2.quarantined_rows.sum(),
 "File months":q.file_months,"Confirmed months":q.confirmed_months,"Eligible banks":q.eligible_banks,
 "Expanded banks":len(pd.read_csv(sql_dir / "Q15.csv")), "Volume eligible":q2.volume_eligible_rows.sum()}
''' + a[a.index('audit ='):]
                if i==10:
                    a=a[:a.index('assert observed.equals')] + '''assert observed.equals(pd.DatetimeIndex(sorted(master.loc[master.source_verified,"reporting_month"].unique())))
''' + a[a.index('# A bank'):]
                    a=a.replace('(510, 34)','(len(observed)*expected["Expanded banks"], expected["Expanded banks"])')
                if i==25:
                    a=a.replace('.eq(34)', '.eq(panel.bank_id.nunique())').replace('trend.groupby("run").size().tolist() == [5, 5, 1, 1, 3]','trend.run.nunique() == 1 + (np.diff(observed.to_period("M").asi8) != 1).sum()')
                if i==42:a=a.replace('== 22','== len(labels) - len(points)')
                a=a.replace('15 observed months',f'{count} observed months').replace('15 dates',f'{count} dates').replace('15 observations',f'{count} observations')
                if 'plt.show()' in a:
                    a=a.replace('plt.show()',f'plt.savefig(root / "reports/figures/seaborn/{i:02}.png", dpi=180, bbox_inches="tight")\nplt.show()')
            c.source=a
            if c.cell_type=='code':
                c.outputs=[]
                c.execution_count=None
        target=S/'notebooks'/(name.replace('05d','06d')+'.ipynb')
        client=NotebookClient(nb,timeout=180,kernel_name='python3',resources={'metadata':{'path':str(S)}})
        client.execute()
        nbformat.write(nb,target)
        print(target.name,sum(c.cell_type=='code' for c in nb.cells),flush=True)


if __name__=='__main__':
    execute()
