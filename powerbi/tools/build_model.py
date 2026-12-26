"""Generate the local Import model and standalone measure / Power Query references."""
from pathlib import Path
import json, uuid,csv

P=Path(__file__).resolve().parents[1]
R=P/'AutoPay_Radar.Report'
S=P/'AutoPay_Radar.SemanticModel'
DATA=P.parent/'reports/analytical_outputs/powerbi'
def save(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False) if not isinstance(obj,str) else obj,encoding='utf8')
def guid(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,'autopay-radar-06/'+name))

base='https://developer.microsoft.com/json-schemas/fabric/'
save(P/'AutoPay_Radar.pbip',{'$schema':base+'pbip/pbipProperties/1.0.0/schema.json','version':'1.0','artifacts':[{'report':{'path':R.name}}],'settings':{'enableAutoRecovery':True}})
save(R/'definition.pbir',{'$schema':base+'item/report/definitionProperties/2.0.0/schema.json','version':'4.0','datasetReference':{'byPath':{'path':'../'+S.name}}})
save(S/'definition.pbism',{'$schema':base+'item/semanticModel/definitionProperties/1.0.0/schema.json','version':'1.0','settings':{}})
tables=[]
rels=[]
specs={'Fact_Execution':'FactExecution','Dim_Bank':'DimBank','Dim_Date':'DimDate','QualityCoverage':'QualityCoverage','QualityCounts':'QualityCounts','DimDataQuality':'DimDataQuality','QualityIssues':'QualityIssues'}
string={'bank_id','bank_name','record_id','filename_month','validation_status','issue_code','year_month'}
dates={'month_start','date','reporting_month'}
dec={'approval_rate','td_rate','bd_rate','usable_share'}
param='"'+str(DATA)+'" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'
save(P/'power_query/ExportFolder.m',param)
def table(name,cols,m,hidden=False):
    cc=[]
    for k,typ in cols.items():
        c=dict(name=k,sourceColumn=k,dataType=typ,summarizeBy='none',lineageTag=guid(name+'/'+k))
        if typ=='dateTime':
            c.update(formatString='yyyy-MM-dd',annotations=[dict(name='UnderlyingDateTimeDataType',value='Date')])
        if k in dec:c['formatString']='0.00%'
        if k in ['bank_id','record_id','is_original','in_balanced_cohort','is_rate_eligible','source_verified','month_number'] or (name=='Fact_Execution' and k in dec|dates) or (name=='QualityCounts' and k in string):c['isHidden']=True
        if (name,k) in [('Dim_Date','date'),('Dim_Bank','bank_id'),('QualityCoverage','filename_month'),('DimDataQuality','validation_status')]:c['isKey']=True
        cc.append(c)
    t=dict(name=name,columns=cc,partitions=[dict(name=name,mode='import',source=dict(type='m',expression=m.splitlines()))],lineageTag=guid(name),isHidden=hidden)
    if name=='Dim_Date':t['dataCategory']='Time'
    tables.append(t)
    save(P/'power_query'/(name.replace(' ','_')+'.m'),m)
for name,source in specs.items():
    fields=next(csv.reader((DATA/(source+'.csv')).open(encoding='utf-8-sig')))
    cols={k:('string' if k in string else 'dateTime' if k in dates else 'double' if k in dec else 'int64') for k in fields}
    types={'string':'type text','dateTime':'type date','double':'type number','int64':'Int64.Type'}
    pairs=',\n        '.join('{"'+k+'", '+types[t]+'}' for k,t in cols.items())
    m=f'''let
    Input = Csv.Document(File.Contents(ExportFolder & "\\{source}.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{
        {pairs}
    }}, "en-US")'''
    last='Typed'
    if name=='Fact_Execution':
        cols.update(is_original='boolean',is_rate_eligible='boolean',source_verified='boolean')
        m+=''',
    UniqueRows = if Table.RowCount(Table.Distinct(Typed, {"bank_id","reporting_month"})) <> Table.RowCount(Typed)
        or List.Count(List.Distinct(Typed[record_id])) <> Table.RowCount(Typed)
        then error "Duplicate execution key" else Typed,
    Early = Table.SelectRows(UniqueRows, each [reporting_month] >= #date(2025,1,1) and [reporting_month] <= #date(2025,5,1)),
    Presence = Table.Group(Early, {"bank_id"}, {{"n", each List.Count(List.Distinct([reporting_month])), Int64.Type}}),
    Members = List.Buffer(Table.SelectRows(Presence, each [n]=5)[bank_id]),
    Historical = Table.AddColumn(UniqueRows, "is_original", each List.Contains(Members,[bank_id]) and [reporting_month] <= #date(2025,5,1) and [reporting_month] >= #date(2025,1,1), type logical),
    // Check every key against the separate release membership ledger before exposing rate flags.
    Ledger = Table.PromoteHeaders(Csv.Document(File.Contents(ExportFolder & "\\..\\cohort_membership.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv])),
    Verified = Table.NestedJoin(Historical, {"record_id","bank_id"}, Ledger, {"record_id","bank_id"}, "audit", JoinKind.LeftOuter),
    RateGate = Table.AddColumn(Verified, "is_rate_eligible", each if Table.RowCount([audit])=1 then true else error "Eligibility ledger mismatch", type logical),
    Evidence = Table.AddColumn(RateGate, "source_verified", each if [is_rate_eligible] and [reporting_month] <> null then true else error "Unverified month", type logical),
    Result = Table.RemoveColumns(Evidence, {"audit"})'''
        last='Result'
    if name=='QualityCoverage':
        cols.update(source_state='string')
        m+=''',
    State = Table.AddColumn(Typed, "source_state", each if [confirmed_rows]=[active_rows] then "Confirmed" else if [confirmed_rows]=0 then "Unresolved" else "Partial", type text)'''
        last="State"
    table(name,cols,m+'\nin\n    '+last)
for a,ac,b,bc in [('Fact_Execution','bank_id','Dim_Bank','bank_id'),('Fact_Execution','reporting_month','Dim_Date','date'),('QualityCounts','filename_month','QualityCoverage','filename_month'),('QualityCounts','validation_status','DimDataQuality','validation_status'),('QualityIssues','validation_status','DimDataQuality','validation_status')]:
    rels.append(dict(name=guid(a+ac),fromTable=a,fromColumn=ac,toTable=b,toColumn=bc,fromCardinality='many',toCardinality='one',crossFilteringBehavior='oneDirection',isActive=True))
groups=['Strong and Consistent','Strong but Inconsistent','Consistently Underperforming','Weak and Inconsistent']
for name,key,values in [('Cohort','Population',['All eligible','Expanded 34','Original 39']),('Segments','Segment',groups),('Radar Measures','Anchor',['Local'])]:
    table(name,{key:'string'},'#table(type table ['+key+'=text], {'+', '.join('{"'+s+'"}' for s in values)+'})')
tables[-1]['columns'][0]['isHidden']=True
M='Radar Measures'
measures=[]
pct='0.00%;-0.00%;0.00%'
pp='+0.000" pp";-0.000" pp";0.000" pp"'
sd='0.00" pp"'
num='#,0'
def add(n,d,f=None,desc='',hidden=False):
    z=dict(name=n,expression=d.strip().splitlines(),displayFolder=folder,lineageTag=guid('m/'+n),description=desc or folder+' / '+n,isHidden=hidden)
    if f:z['formatString']=f
    measures.append(z)

folder='01 Inventory'
for n,k in [('Total Active Records','active_rows'),('Eligible Records','rate_eligible_rows'),('Provisional Records','provisional_rows'),('Quarantined Records','quarantined_rows'),('Volume Eligible','volume_eligible_rows'),('Unresolved Rows','unresolved_rows')]:
    add(n,f'SUM(QualityCoverage[{k}])',num,'File-month inventory only. Independent of bank, reporting date and disposition.')
add('Analytical Coverage %','DIVIDE([Eligible Records], [Total Active Records])',pct,'Ratio of sums. All active records in the file selection remain in the denominator.')
add('Held Records','[Provisional Records] + [Quarantined Records]',num)
add('Status Rows','SUM(QualityCounts[records])',num)
add('Issue Occurrences','SUM(QualityIssues[affected_rows])',num,'Release-wide occurrences. Overlapping issues cannot be summed to count unique observations.')
add('Confirmed Months','CALCULATE(COUNTROWS(QualityCoverage), QualityCoverage[source_state] = "Confirmed") + 0',num)
add('File Months','COUNTROWS(QualityCoverage)',num)
add('Month Availability','''VAR fileKey = SELECTEDVALUE(QualityCoverage[filename_month])
VAR n = CALCULATE(COUNTROWS(Fact_Execution), TREATAS({fileKey}, Dim_Date[year_month]))
RETURN IF(HASONEVALUE(Dim_Bank[bank_name]) && NOT ISBLANK(fileKey),
    SWITCH(TRUE(), [Unresolved Rows] > 0, "?", n > 0, "●", "–"))''',desc='File month is applied to the calendar only for this availability lookup. ? unresolved, dot eligible, dash missing or held.')
add('Availability Colour','SWITCH([Month Availability], "●", "#2DD4BF", "?", "#F59E0B", "#64748B")')
add('Coverage Colour','IF([Analytical Coverage %] > 0, "#2DD4BF", "#F87171")')
folder='02 Performance'
F='Fact_Execution'
D='Dim_Date'
B='Dim_Bank'
add('Population Label','IF(ISFILTERED(Cohort[Population]), SELECTEDVALUE(Cohort[Population], "Choose one cohort"), "All eligible")')
def scoped(expr):
    return f'''SWITCH([Population Label],
    "Expanded 34", CALCULATE({expr}, KEEPFILTERS(Fact_Execution[in_balanced_cohort] = 1)),
    "Original 39", CALCULATE({expr}, KEEPFILTERS(Fact_Execution[is_original] = TRUE())),
    "All eligible", {expr})'''
for n,k in [('Average Approval Rate','approval_rate'),('Average Business Decline Rate','bd_rate'),('Average Technical Decline Rate','td_rate')]:
    add(n,scoped(f'AVERAGE({F}[{k}])'),pct,'Arithmetic mean per eligible bank-month, scoped by reporting period, bank and population. No volume weights.')
add('Eligible Banks',scoped('DISTINCTCOUNT(Fact_Execution[bank_id])'),num)
add('Eligible Months',scoped('DISTINCTCOUNT(Fact_Execution[reporting_month])'),num)
add('Latest Observed',scoped('MAX(Fact_Execution[reporting_month])'),'mmm yyyy')
add('Period Caption','''VAR n = [Eligible Months]
RETURN IF(ISBLANK(n), "No eligible observations", FORMAT(n,"0") & " observed  /  to " & FORMAT([Latest Observed],"MMM yyyy"))''')
add('Trend Title','"Monthly performance  /  " & [Population Label] & "  ·  " & [Period Caption]')
add('Period Approval','IF(NOT ISBLANK([Average Approval Rate]),[Average Approval Rate])',pct)
add('Top Approval','''VAR who = SELECTEDVALUE(Dim_Bank[bank_id])
VAR leaders = TOPN(10, FILTER(ALLSELECTED(Dim_Bank), NOT ISBLANK([Average Approval Rate])), [Average Approval Rate], DESC, Dim_Bank[bank_id], ASC)
RETURN IF(CONTAINS(leaders, Dim_Bank[bank_id], who), [Average Approval Rate])''',pct)
add('Top Months','IF(NOT ISBLANK([Top Approval]), [Eligible Months])',num)
folder='03 Expanded panel'
for n,k,t,a in [('Average Bank Approval','approval_rate','AVERAGE',pct),('Panel BD','bd_rate','AVERAGE',pct),('Panel TD','td_rate','AVERAGE',pct),('Panel Months','reporting_month','DISTINCTCOUNT',num),('Balanced Banks','bank_id','DISTINCTCOUNT',num)]:
    add(n,f'CALCULATE({t}(Fact_Execution[{k}]), Fact_Execution[in_balanced_cohort] = 1)',a,'Fixed expanded cohort membership, selected reporting dates. Independent of the Overview cohort switch.')
add('Approval Volatility','''IF(HASONEVALUE(Dim_Bank[bank_id]) && [Panel Months] >= 2,
    100 * CALCULATE(STDEVX.P(Fact_Execution, Fact_Execution[approval_rate]), Fact_Execution[in_balanced_cohort] = 1))''',sd,'Population SD in points for a single expanded bank. Requires two or more observed dates.')
for n,measure,fmt in [('Peer Approval Benchmark','Average Bank Approval',pct),('Peer Volatility Benchmark','Approval Volatility',sd)]:
    add(n,f'CALCULATE(AVERAGEX(VALUES(Dim_Bank[bank_id]), [{measure}]), REMOVEFILTERS(Dim_Bank))',fmt,'Equally weighted mean of expanded bank statistics. Removes the bank selection and preserves date context.')
add('Performance Gap','IF(NOT ISBLANK([Average Bank Approval]), 100 * ([Average Bank Approval] - [Peer Approval Benchmark]))',pp,'Inclusive expanded mean reference, distinct from the leave-one-out SQL peer gap.')
add('Performance Quadrant','''VAR a = [Average Bank Approval]
VAR v = [Approval Volatility]
VAR strong = a >= [Peer Approval Benchmark]
VAR steady = v <= [Peer Volatility Benchmark]
RETURN IF(NOT ISBLANK(a) && NOT ISBLANK(v),
    SWITCH(TRUE(), strong && steady, "Strong and Consistent",
        strong, "Strong but Inconsistent", steady, "Consistently Underperforming", "Weak and Inconsistent"))''',desc='Descriptive mean thresholds. Equality counts as strong or steady. No rating for a single month.')
add('Quadrant Colour','SWITCH([Performance Quadrant], "Strong and Consistent", "#34D399", "Strong but Inconsistent", "#FBBF24", "Consistently Underperforming", "#F59E0B", "Weak and Inconsistent", "#F87171", "#CBD5E1")')
for n,g in [('Strong and Consistent Banks',groups[0]),('Banks Under Investigation',groups[3]),('Segment Banks',None)]:
    filt='"'+g+'"' if g else 'SELECTEDVALUE(Segments[Segment])'
    add(n,f'''VAR targetGroup = {filt}
RETURN IF([Panel Months] >= 2 && NOT ISBLANK(targetGroup),
    COUNTROWS(FILTER(VALUES(Dim_Bank[bank_id]), [Performance Quadrant] = targetGroup)) + 0)''',num,'Count of selected expanded banks relative to the full peer reference. Priority means weak and inconsistent, an exploratory screen.')
add('Segment Colour','SWITCH(SELECTEDVALUE(Segments[Segment]), "Strong and Consistent", "#34D399", "Strong but Inconsistent", "#FBBF24", "Consistently Underperforming", "#F59E0B", "Weak and Inconsistent", "#F87171")')
add('Bank Approval Rank','''VAR a = [Average Bank Approval]
RETURN IF(HASONEVALUE(Dim_Bank[bank_id]) && NOT ISBLANK(a),
    RANKX(FILTER(ALL(Dim_Bank), NOT ISBLANK([Average Bank Approval])), [Average Bank Approval], a, DESC, SKIP))''',num,'Bank filters cleared for ranking peers. The date filter stays in force.')
for n,metric,direction,fmt in [('Leaders','Average Bank Approval','DESC',pct),('Laggards','Average Bank Approval','ASC',pct),('Most Stable','Approval Volatility','ASC',sd),('High BD','Average Business Decline Rate','DESC',pct),('High TD','Average Technical Decline Rate','DESC',pct)]:
    add(n,f'''VAR who = SELECTEDVALUE(Dim_Bank[bank_id])
VAR shortlist = TOPN(10, FILTER(ALLSELECTED(Dim_Bank), NOT ISBLANK([{metric}])), [{metric}], {direction}, Dim_Bank[bank_id], ASC)
RETURN IF(CONTAINS(shortlist, Dim_Bank[bank_id], who), [{metric}])''',fmt)
folder='04 Calendar movement'
add('Previous Month Approval','''VAR currentDate = SELECTEDVALUE(Dim_Date[month_start])
RETURN IF(NOT ISBLANK(currentDate) && NOT ISBLANK([Average Approval Rate]),
    CALCULATE([Average Approval Rate], REMOVEFILTERS(Dim_Date), Dim_Date[date] = EDATE(currentDate,-1)))''',pct,'Exact prior calendar month, including just outside the visible window. Blank if no current or preceding observation.')
add('MoM Approval Change in pp','''VAR priorRate = [Previous Month Approval]
RETURN IF(NOT ISBLANK(priorRate), 100 * ([Average Approval Rate] - priorRate))''',pp,'Single month only. Calendar adjacency is required.')
for n,result,fmt in [('Matched-Bank Approval Change','AVERAGEX(matched,[MoM Approval Change in pp])',pp),('Up in Month','COUNTROWS(FILTER(matched, [MoM Approval Change in pp] > 0)) + 0',num),('Down in Month','COUNTROWS(FILTER(matched, [MoM Approval Change in pp] < 0)) + 0',num),('Matched Banks','COUNTROWS(matched)',num)]:
    add(n,f'''VAR matched = FILTER(VALUES(Dim_Bank[bank_id]), NOT ISBLANK([MoM Approval Change in pp]))
RETURN IF(HASONEVALUE(Dim_Date[month_start]) && COUNTROWS(matched)>0, {result})''',fmt,'Only banks with observations at both exact calendar endpoints. Flat pairs count in neither direction.')
add('Latest Pair Date','''VAR datesWithPairs = FILTER(VALUES(Dim_Date[month_start]), NOT ISBLANK([Matched-Bank Approval Change]))
RETURN MAXX(datesWithPairs, Dim_Date[month_start])''','mmm yyyy','Latest selected end date with an actual adjacent pair. Prior endpoint can precede the visible period.')
for n,metric,fmt in [('Latest Valid MoM','Matched-Bank Approval Change',pp),('Banks Recording an Increase','Up in Month',num),('Banks Recording a Decrease','Down in Month',num)]:
    add(n,f'''VAR lastPair = [Latest Pair Date]
RETURN IF(NOT ISBLANK(lastPair), CALCULATE([{metric}], Dim_Date[month_start] = lastPair))''',fmt)
add('Pair Caption','IF(ISBLANK([Latest Pair Date]), "No adjacent pair", "Matched change  /  " & FORMAT([Latest Pair Date], "MMM yyyy"))')
add('Movement Colour','IF([MoM Approval Change in pp] >= 0, "#34D399", "#FB7185")')
add('Latest Colour','IF([Latest Valid MoM] >= 0, "#34D399", "#FB7185")')
add('All Reporting Change','CALCULATE([MoM Approval Change in pp], REMOVEFILTERS(Dim_Bank), REMOVEFILTERS(Cohort))',pp)
add('All Matched Change','CALCULATE([Matched-Bank Approval Change], REMOVEFILTERS(Dim_Bank), REMOVEFILTERS(Cohort))',pp)
folder='05 Historical investigation'
for n,metric in [('April All','All Reporting Change'),('April Matched','All Matched Change')]:
    add(n,f'CALCULATE([{metric}], REMOVEFILTERS(Dim_Date), Dim_Date[date] = DATE(2025,4,1))',pp)
for n,metric,month,scope,fmt in [
    ('April Original','Average Approval Rate',4,'Original 39',pct),('May Original','Average Approval Rate',5,'Original 39',pct),
    ('May Original Change','Matched-Bank Approval Change',5,'Original 39',pp),('May Increases','Up in Month',5,'Original 39',num),
    ('May Pairs','Matched Banks',5,'Original 39',num),('May Expanded Change','Matched-Bank Approval Change',5,'Expanded 34',pp)]:
    add(n,f'''CALCULATE([{metric}], REMOVEFILTERS(Dim_Date), REMOVEFILTERS(Dim_Bank),
    REMOVEFILTERS(Cohort), Dim_Date[date] = DATE(2025,{month},1), Cohort[Population] = "{scope}")''',fmt,'Locked release comparison, immune to bank, population and period slicers.')
for n,metric in [('May BD Reduction','Average Business Decline Rate'),('May TD Reduction','Average Technical Decline Rate')]:
    add(n,f'''VAR aprilValue = CALCULATE([{metric}], REMOVEFILTERS(Dim_Date), REMOVEFILTERS(Dim_Bank), REMOVEFILTERS(Cohort), Dim_Date[date]=DATE(2025,4,1), Cohort[Population]="Original 39")
VAR mayValue = CALCULATE([{metric}], REMOVEFILTERS(Dim_Date), REMOVEFILTERS(Dim_Bank), REMOVEFILTERS(Cohort), Dim_Date[date]=DATE(2025,5,1), Cohort[Population]="Original 39")
RETURN IF(NOT ISBLANK(aprilValue) && NOT ISBLANK(mayValue),100*(aprilValue-mayValue))''',sd)
add('May Evidence','''"Original   " & FORMAT([April Original],"0.00%") & "  →  " & FORMAT([May Original],"0.00%")
 & "    |    " & FORMAT([May Original Change],"+0.00") & " pp    |    " & [May Increases] & "/" & [May Pairs] & " up"''')
add('May Composition','''"BD down " & FORMAT([May BD Reduction],"0.00") & " pp    ·    TD down " & FORMAT([May TD Reduction],"0.00") & " pp    ·    Expanded " & FORMAT([May Expanded Change],"+0.00") & " pp"''')
add('Bias Evidence','''"Apr 2025    List " & FORMAT([April All],"+0.000;-0.000") & " pp    /    Paired " & FORMAT([April Matched],"+0.000;-0.000") & " pp"''')
folder='06 Calendar display'
add('Calendar Anchor','''VAR ym = SELECTEDVALUE(Dim_Date[year_month])
RETURN IF(NOT ISBLANK(ym) && CONTAINS(ALL(QualityCoverage),QualityCoverage[filename_month],ym),
    IF(ISBLANK([Average Approval Rate]),"No eligible data","Observed"))''',desc='Keeps the inventory calendar visible, including gaps, with no imputed performance.')
# Separate measure series for each run.
runs=[('2025-01','2025-05'),('2025-08','2025-12'),('2026-03','2026-03'),('2026-06','2026-06'),('2026-08','2026-10')]
for short,metric in [('Approval','Average Approval Rate'),('BD','Average Business Decline Rate'),('TD','Average Technical Decline Rate')]:
    for i,(first,last) in enumerate(runs,1):
        add(f'{short} run {i}',f'''VAR ym = SELECTEDVALUE(Dim_Date[year_month])
RETURN IF(ym >= "{first}" && ym <= "{last}", [{metric}])''',pct,'One verified calendar run per line series. Endpoint markers keep isolated months visible.',True)
tables[-1]['measures']=measures
model=dict(culture='en-US',sourceQueryCulture='en-US',defaultPowerBIDataSourceVersion='powerBI_V3',
           dataAccessOptions={'legacyRedirects':True,'returnErrorValuesAsNull':False},
           expressions=[{'name':'ExportFolder','kind':'m','expression':param,'lineageTag':guid('ExportFolder')}],
           tables=tables,relationships=rels,annotations=[{'name':'__PBI_TimeIntelligenceEnabled','value':'0'}])
save(S/'model.bim',dict(name='AutoPay_Radar',compatibilityLevel=1600,model=model))
save(P/'dax/Measures.dax','DEFINE\n'+'\n\n'.join("// "+m['description']+"\nMEASURE 'Radar Measures'["+m['name']+"] =\n"+'\n'.join(m['expression']) for m in measures)+'\n\nEVALUATE ROW("Eligible",[Eligible Records],"Coverage",[Analytical Coverage %],"Mean",[Peer Approval Benchmark],"SD",[Peer Volatility Benchmark])\n')
save(P/'documentation/Measure_catalogue.md','# DAX inventory\n\nSee [formulas](../dax/Measures.dax). Display formats are defined in model.bim. Measures with no numeric format return text or colour values.\n\n|Folder|Measure|Format|Context|\n|---|---|---|---|\n'+'\n'.join('|'+m['displayFolder']+'|'+m['name']+'|'+m.get('formatString','Text')+'|'+m['description']+'|' for m in measures))
print(len(tables),'tables',len(rels),'relationships',len(measures),'measures')
