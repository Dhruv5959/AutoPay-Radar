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
if not (P/'AutoPay_Radar.pbip').exists():save(P/'AutoPay_Radar.pbip',{'$schema':base+'pbip/pbipProperties/1.0.0/schema.json','version':'1.0','artifacts':[{'report':{'path':R.name}}],'settings':{'enableAutoRecovery':True}})
if not (R/'definition.pbir').exists():save(R/'definition.pbir',{'$schema':base+'item/report/definitionProperties/2.0.0/schema.json','version':'4.0','datasetReference':{'byPath':{'path':'../'+S.name}}})
if not (S/'definition.pbism').exists():save(S/'definition.pbism',{'$schema':base+'item/semanticModel/definitionProperties/1.0.0/schema.json','version':'1.0','settings':{}})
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
# Scope is all active physical IDs. Import only the missing release-wide totals.
governance = r'''let
    File = ExportFolder & "\..\..\..\data\processed\AutoPay_Radar_Master_2025_2026.csv",
    Source = Csv.Document(File.Contents(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Selected = Table.SelectColumns(Headers, {"record_id","validation_status","volume_unit","publication_ready","quality_issue_codes"}),
    Rows = Table.Buffer(Table.TransformColumnTypes(Selected, {{"publication_ready", type logical}}, "en-US")),
    Active = Table.RowCount(Rows),
    Checked = if Active = 0 or List.Count(List.Distinct(Rows[record_id])) <> Active
        or Table.RowCount(Table.SelectRows(Rows, each [record_id] = null or Text.Trim([record_id]) = ""
        or not List.Contains({"validated","provisional","quarantined"},[validation_status])
        or [publication_ready] = null or [quality_issue_codes] = null or [volume_unit] = null)) > 0
        then error "Expected unique active master records with governance fields." else Rows,
    HasCode = (row as record, code as text) as logical =>
        List.Contains(Text.Split(row[quality_issue_codes], "|"), code),
    CheckedUnits = if Table.RowCount(Table.SelectRows(Checked, each
        ([volume_unit] = "unknown") <> HasCode(_, "UNKNOWN_UNIT"))) > 0
        then error "Unit and issue flag disagree." else Checked,
    Summary = #table(type table [active_ids=Int64.Type, publication_ready=Int64.Type,
        unknown_units=Int64.Type, reuse_pending=Int64.Type], {{
        Active,
        Table.RowCount(Table.SelectRows(Checked, each [publication_ready])),
        Table.RowCount(Table.SelectRows(CheckedUnits, each HasCode(_, "UNKNOWN_UNIT"))),
        Table.RowCount(Table.SelectRows(Checked, each HasCode(_, "REUSE_PENDING")))
    }})
in
    Summary'''
table('ReleaseGovernance', {k:'int64' for k in ('active_ids','publication_ready','unknown_units','reuse_pending')},
      governance, hidden=True)
groups=['Strong and Consistent','Strong but Inconsistent','Consistently Underperforming','Weak and Inconsistent']
for name,key,values in [('Cohort','Population',['All eligible','Expanded 34','Original 39']),('Segments','Segment',groups),('Radar Measures','Anchor',['Local'])]:
    table(name,{key:'string'},'#table(type table ['+key+'=text], {'+', '.join('{"'+s+'"}' for s in values)+'})')
tables[-1]['columns'][0]['isHidden']=True
M='Radar Measures'
measures=[]
pct='0.00%;-0.00%;0.00%'
pp='+0.00" pp";-0.00" pp";0.00" pp"'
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
add('Issue Occurrences','SUM(QualityIssues[affected_rows])',num,'Provisional and quarantined records only, across all file months. Overlapping issues cannot be summed to count unique observations.')
add('Confirmed Months','CALCULATE(COUNTROWS(QualityCoverage), QualityCoverage[source_state] = "Confirmed") + 0',num)
add('File Months','COUNTROWS(QualityCoverage)',num)
add('Month Availability','''VAR fileKey = SELECTEDVALUE(QualityCoverage[filename_month])
VAR n = CALCULATE(COUNTROWS(Fact_Execution), TREATAS({fileKey}, Dim_Date[year_month]))
RETURN IF(HASONEVALUE(Dim_Bank[bank_name]) && NOT ISBLANK(fileKey),
    SWITCH(TRUE(), [Unresolved Rows] > 0, "?", n > 0, "●", "–"))''',desc='File month is applied to the calendar only for this availability lookup. ? unresolved, dot eligible, dash missing or held.')
add('Availability Colour','SWITCH([Month Availability], "●", "#2DD4BF", "?", "#F59E0B", "#A5B4C8")')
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
add('First Observed',scoped('MIN(Fact_Execution[reporting_month])'),'mmm yyyy')
add('Period Caption','''VAR n = [Eligible Months]
VAR firstLabel = FORMAT([First Observed],"MMM yy")
RETURN SWITCH(TRUE(),ISBLANK(n),"No eligible months",n=1,firstLabel,
    firstLabel & " – " & FORMAT([Latest Observed],"MMM yy") & "   ·   " & FORMAT(n,"0") & " observed")''')
add('Trend Title','"Monthly Performance    ·    " & IF([Population Label]="All eligible","All eligible banks",[Population Label])')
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
add('Quadrant Colour','SWITCH([Performance Quadrant], "Strong and Consistent", "#34D399", "Strong but Inconsistent", "#FDE047", "Consistently Underperforming", "#FB923C", "Weak and Inconsistent", "#F87171", "#CBD5E1")')
for n,g in [('Strong and Consistent Banks',groups[0]),('Banks Under Investigation',groups[3]),('Segment Banks',None)]:
    filt='"'+g+'"' if g else 'SELECTEDVALUE(Segments[Segment])'
    add(n,f'''VAR targetGroup = {filt}
RETURN IF([Panel Months] >= 2 && NOT ISBLANK(targetGroup),
    COUNTROWS(FILTER(VALUES(Dim_Bank[bank_id]), [Performance Quadrant] = targetGroup)) + 0)''',num,'Count of selected expanded banks relative to the full peer reference. Priority means weak and inconsistent, an exploratory screen.')
add('Segment Colour','SWITCH(SELECTEDVALUE(Segments[Segment]), "Strong and Consistent", "#34D399", "Strong but Inconsistent", "#FDE047", "Consistently Underperforming", "#FB923C", "Weak and Inconsistent", "#F87171")')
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
add('Pair Caption','IF(ISBLANK([Latest Pair Date]), "No adjacent pair", "Matched Change  ·  " & FORMAT([Latest Pair Date], "MMM yy"))')
add('Movement Colour','SWITCH(TRUE(), [MoM Approval Change in pp]>0, "#34D399", [MoM Approval Change in pp]<0, "#FB7185", "#CBD5E1")')
add('Latest Colour','SWITCH(TRUE(), [Latest Valid MoM]>0, "#34D399", [Latest Valid MoM]<0, "#FB7185", "#CBD5E1")')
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
add('Bias Evidence','''"Apr 2025    List " & FORMAT([April All],"+0.00;-0.00") & " pp    /    Paired " & FORMAT(ROUND(ROUND([April Matched],9),2),"+0.00;-0.00") & " pp"''')
folder='06 Calendar display'
add('Calendar Anchor','''VAR ym = SELECTEDVALUE(Dim_Date[year_month])
RETURN IF(NOT ISBLANK(ym) && CONTAINS(ALL(QualityCoverage),QualityCoverage[filename_month],ym),
    IF(ISBLANK([Average Approval Rate]),"No eligible data","Observed"))''',desc='Keeps the inventory calendar visible, including gaps, with no imputed performance.')
# The release has 22 calendar slots, at most 11 non-adjacent runs.
add('Line Segment','''VAR ym = SELECTEDVALUE(Dim_Date[year_month])
VAR observed = FILTER(ALLSELECTED(Dim_Date[year_month], Dim_Date[month_start]),
    Dim_Date[year_month] <= ym && NOT ISBLANK([Average Approval Rate]))
VAR starts = FILTER(observed,
    VAR itemMonth = Dim_Date[year_month]
    VAR monthDate = DATE(VALUE(LEFT(itemMonth,4)),VALUE(RIGHT(itemMonth,2)),1)
    VAR priorKey = FORMAT(EDATE(monthDate,-1),"yyyy-MM")
    RETURN NOT CONTAINS(observed, Dim_Date[year_month], priorKey))
RETURN IF(NOT ISBLANK(ym) && NOT ISBLANK([Average Approval Rate]),COUNTROWS(starts))''',num,'Count consecutive runs up to this month after bank, cohort and calendar selection.',True)
add('File Caption','''VAR firstKey = MIN(QualityCoverage[filename_month])
VAR lastKey = MAX(QualityCoverage[filename_month])
VAR firstLabel = FORMAT(DATE(VALUE(LEFT(firstKey,4)),VALUE(RIGHT(firstKey,2)),1),"MMM yy")
VAR lastLabel = FORMAT(DATE(VALUE(LEFT(lastKey,4)),VALUE(RIGHT(lastKey,2)),1),"MMM yy")
RETURN IF(NOT ISBLANK(firstKey),firstLabel & IF(firstKey<>lastKey," – " & lastLabel) & "   ·   " & [File Months] & IF([File Months]=1," file"," files"))''')
add('Bank Label','SELECTEDVALUE(Dim_Bank[bank_name],"Bank snapshot")')
for short,metric in [('Approval','Average Approval Rate'),('BD','Average Business Decline Rate'),('TD','Average Technical Decline Rate')]:
    for i in range(1,12):
        add(f'{short} run {i}',f'IF([Line Segment] = {i}, [{metric}])',pct,'A separate line for each uninterrupted sequence in the current selection.',True)
folder='07 Display'
# Keep decimal measures available for charts and calculations. Only cards render missing values as dashes.
for metric,mask in [
    ('Average Approval Rate',pct),('Average Business Decline Rate',pct),('Average Technical Decline Rate',pct),
    ('Eligible Banks',num),('Balanced Banks',num),('Peer Approval Benchmark',pct),('Peer Volatility Benchmark',sd),
    ('Strong and Consistent Banks',num),('Banks Under Investigation',num),('Latest Valid MoM',pp),
    ('Banks Recording an Increase',num),('Banks Recording a Decrease',num),('Eligible Months',num),
    ('Performance Gap',pp),('Matched-Bank Approval Change',pp),('MoM Approval Change in pp',pp),('Matched Banks',num)]:
    fmt=mask.replace('"','""')
    value='ROUND(ROUND(result,9),2)' if mask==pp else 'result'
    add('Card '+metric,f'VAR result = [{metric}]\nRETURN IF(ISBLANK(result), "—", FORMAT({value}, "{fmt}"))',
        desc='Card text only. A dash means unavailable. Zero remains numeric in the underlying measure.',hidden=True)
add('Card Performance Quadrant','COALESCE([Performance Quadrant],"Unclassified")',hidden=True)
add('Scatter Heading','''"Bank Performance vs Volatility" & SWITCH(TRUE(),
    ISBLANK([Balanced Banks]),"    ·    No balanced bank in selection",
    ISBLANK([Peer Volatility Benchmark]),"    ·    Select at least two observed months","")''',hidden=True)
add('Comparison Month','IF(HASONEVALUE(Dim_Date[month_start]),FORMAT(SELECTEDVALUE(Dim_Date[month_start]),"MMMM yyyy"),"Monthly comparison")',hidden=True)
add('Approval Increase','VAR d = [MoM Approval Change in pp] RETURN IF(NOT ISBLANK(d) && d >= 0, d)',pp,'Nonnegative monthly approval change only.',True)
add('Approval Decrease','VAR d = [MoM Approval Change in pp] RETURN IF(d < 0, d)',pp,'Negative monthly approval change only.',True)
folder='08 Release governance'
add('Release Records','''VAR inventory = CALCULATE([Total Active Records], REMOVEFILTERS())
VAR ids = CALCULATE(SUM(ReleaseGovernance[active_ids]), REMOVEFILTERS())
RETURN IF(inventory = ids && ids > 0, ids, ERROR("Master and file inventory disagree. Refresh both sources."))''',num,
    'All active master IDs, cross-checked against the unfiltered release inventory.')
for name,col in [('Release Publication Ready','publication_ready'),('Release Unknown Units','unknown_units'),
                 ('Release Reuse Pending','reuse_pending')]:
    add(name,f'''VAR n = CALCULATE(SUM(ReleaseGovernance[{col}]), REMOVEFILTERS())
RETURN IF(NOT ISBLANK(n) && n <= [Release Records], n, ERROR("Invalid governance summary."))''',num,
        'Counts active IDs across the release including validated records, independent of slicers.')
add('Release Confirmed Months','''VAR n = CALCULATE([Confirmed Months], REMOVEFILTERS())
VAR total = CALCULATE([File Months], REMOVEFILTERS())
RETURN FORMAT(n,"#,0") & " of " & FORMAT(total,"#,0")''',desc='Confirmed source months across the full file inventory.')
for name,expr in [('Release Rate Status','CALCULATE([Eligible Records], REMOVEFILTERS())'),
                  ('Release Volume Status','CALCULATE([Volume Eligible], REMOVEFILTERS())'),
                  ('Release Publication Status','[Release Publication Ready]')]:
    add(name,f'''VAR n = {expr}
RETURN IF(ISBLANK(n), "—", FORMAT(n,"#,0") & " of " & FORMAT([Release Records],"#,0"))''',
        desc='Release-wide count and denominator. A reported zero remains visible.')
tables[-1]['measures']=measures
model=dict(culture='en-US',sourceQueryCulture='en-US',defaultPowerBIDataSourceVersion='powerBI_V3',
           dataAccessOptions={'legacyRedirects':True,'returnErrorValuesAsNull':False},
           expressions=[{'name':'ExportFolder','kind':'m','expression':param,'lineageTag':guid('ExportFolder')}],
           tables=tables,relationships=rels,annotations=[{'name':'__PBI_TimeIntelligenceEnabled','value':'0'}])
# Date display metadata only. Keep the ISO text keys for joins and eligibility.
def display_columns(target_model):
    lookup = {t['name']:t for t in target_model['tables']}
    month = next(c for c in lookup['Dim_Date']['columns'] if c['name']=='month_start')
    month['formatString']='MMM yy'
    qc = lookup['QualityCoverage']['columns']
    if not any(c['name']=='File period' for c in qc):
        qc.append(dict(name='File period',type='calculated',dataType='dateTime',
            expression='DATE(VALUE(LEFT(QualityCoverage[filename_month],4)), VALUE(RIGHT(QualityCoverage[filename_month],2)), 1)',
            formatString='MMM yy',summarizeBy='none',lineageTag=guid('QualityCoverage/File period'),
            annotations=[dict(name='UnderlyingDateTimeDataType',value='Date')]))

display_columns(model)
target=S/'model.bim'
if target.exists():
    # Keep Desktop's metadata, date annotations and saved import partitions intact.
    existing=json.loads(target.read_bytes())
    measure_table=next(t for t in existing['model']['tables'] if t['name']=='Radar Measures')
    measure_table['measures']=measures
    summary=next(t for t in tables if t['name']=='ReleaseGovernance')
    existing['model']['tables']=[t for t in existing['model']['tables'] if t['name']!='ReleaseGovernance']+[summary]
    display_columns(existing['model'])
    save(target,existing)
else:
    save(target,dict(name='AutoPay_Radar',compatibilityLevel=1600,model=model))
save(P/'dax/Measures.dax','DEFINE\n'+'\n\n'.join("// "+m['description']+"\nMEASURE 'Radar Measures'["+m['name']+"] =\n"+'\n'.join(m['expression']) for m in measures)+'\n\nEVALUATE ROW("Eligible",[Eligible Records],"Coverage",[Analytical Coverage %],"Mean",[Peer Approval Benchmark],"SD",[Peer Volatility Benchmark])\n')
save(P/'documentation/Measure_catalogue.md','# DAX inventory\n\nSee [formulas](../dax/Measures.dax). Display formats are defined in model.bim. Measures with no numeric format return text or colour values.\n\n|Folder|Measure|Format|Context|\n|---|---|---|---|\n'+'\n'.join('|'+m['displayFolder']+'|'+m['name']+'|'+m.get('formatString','Text')+'|'+m['description']+'|' for m in measures))
print(len(tables),'tables',len(rels),'relationships',len(measures),'measures')
