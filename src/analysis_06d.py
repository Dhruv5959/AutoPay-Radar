"""Supplement the 06D SQL reconciliations with unweighted descriptive checks."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .phase06d import ROOT, S, MASTER, FIELDS, REASONS, digest
from .mysql_audit import check


def analyze(base=S):
    reports = base / 'reports'
    out = reports / 'analytical_outputs'
    analytics = out / 'exploratory'
    analytics.mkdir(exist_ok=True)
    m = pd.read_parquet(base / MASTER)
    e = m[m.is_rate_eligible].copy()
    e['month'] = pd.to_datetime(e.reporting_month).dt.to_period('M')
    full = pd.period_range(m.filename_month.min(), m.filename_month.max(), freq='M')
    x = e.pivot(index='month', columns='bank_id', values='approval_rate').reindex(full)
    names = e.drop_duplicates('bank_id').set_index('bank_id').bank_name
    ids = sorted(e.loc[e.in_balanced_cohort, 'bank_id'].unique())
    panel = x[ids]
    current = panel.dropna(how='all')
    check(current.notna().all().all(), 'Incomplete panel')
    # Exact calendar offsets. Missing months never get filled.
    pairs = x.sub(x.shift(12)).mul(100).dropna(how='all')
    yoy = pairs.agg(['count','mean','median','min','max'],axis=1)
    yoy.columns = ['paired_banks','mean_pp','median_pp','min_pp','max_pp']
    yoy['panel_mean_pp'] = pairs[ids].mean(axis=1)
    yoy.to_csv(analytics/'matched_yoy.csv')
    pairs.rename(columns=names).to_csv(analytics/'matched_yoy_by_bank.csv')
    monthly = pd.DataFrame({'observed':x.count(axis=1),'list_rate':x.mean(axis=1),
        'matched_pp':x.diff().mean(axis=1)*100,'panel_rate':panel.mean(axis=1)})
    monthly['rolling_3m'] = monthly.panel_rate.rolling(3,min_periods=3).mean()
    monthly.to_csv(analytics/'calendar.csv')
    sql = pd.read_csv(out/'consolidated/Q06.csv')
    np.testing.assert_allclose(100*monthly.rolling_3m[monthly.observed.gt(0)],
                               sql.rolling_approval_pct,atol=.0050001,rtol=0,equal_nan=True)
    # Each bank is excluded from its own peer reference each month.
    peer = current.rsub(current.sum(axis=1),axis=0)/(current.shape[1]-1)
    gap = (current-peer)*100
    stats = pd.DataFrame({'bank_name':names.loc[ids],'mean':current.mean(),
        'sd_pp':100*current.std(ddof=0),'relative_sd_pp':gap.std(ddof=0),
        'above_peer_months':gap.gt(0).sum(),'mean_gap_pp':gap.mean(),
        'first_to_last_pp':100*(current.iloc[-1]-current.iloc[0])})
    def groups(a,v):
        high,steady = stats['mean'].ge(a), stats.sd_pp.le(v)
        return np.select([high & steady,high,steady],['Strong and Consistent',
            'Strong but Inconsistent','Consistently Underperforming'],default='Weak and Inconsistent')
    stats['mean_group']=groups(stats['mean'].mean(),stats.sd_pp.mean())
    stats['median_group']=groups(stats['mean'].median(),stats.sd_pp.median())
    stats['sensitive']=stats.mean_group.ne(stats.median_group)
    stats.sort_values('mean',ascending=False).to_csv(analytics/'persistence.csv',index_label='bank_id')
    latest = x.diff().mul(100).stack()
    latest.index.names=['month','bank_id']
    movers=latest.rename('change_pp').reset_index()
    movers['bank_name']=movers.bank_id.map(names)
    movers.sort_values('change_pp').to_csv(analytics/'adjacent_changes.csv',index=False)
    bias=pd.read_csv(out/'Q21.csv')
    bias=bias[bias.changing_pp*bias.matched_pp<0]
    bias.to_csv(analytics/'sign_reversals.csv',index=False)
    print(yoy.iloc[:,[0,1,5]].round(3).to_string())
    print(stats.groupby('mean_group').bank_name.agg(list).loc[['Strong and Consistent','Weak and Inconsistent']].to_dict())
    for key in ['first_to_last_pp','relative_sd_pp','sd_pp']:
        print(key, [(stats.at[j,'bank_name'],round(stats.at[j,key],4)) for j in (stats[key].idxmin(),stats[key].idxmax())])
    print(movers.sort_values('change_pp').iloc[[0,-1]].to_string(index=False))
    print('always above peers',stats[stats.above_peer_months==len(current)].bank_name.tolist())
    print('rolling windows',monthly.rolling_3m.count(), monthly.rolling_3m.idxmax(), monthly.rolling_3m.max())
    print('peak',monthly.panel_rate.idxmax(),monthly.panel_rate.max())
    print('largest selection effect',pd.read_csv(out/'Q21.csv').sort_values('selection_gap_pp', key=abs).iloc[-1].to_dict())
    print('all available means')
    print(e.groupby('bank_name').agg(n=('month','size'),approval=('approval_rate','mean'),bd=('bd_rate','mean'),td=('td_rate','mean')).apply(lambda a: a.idxmax()))
    print('membership',len(ids), 'always below',stats.above_peer_months.eq(0).sum())


if __name__=='__main__':
    analyze()
