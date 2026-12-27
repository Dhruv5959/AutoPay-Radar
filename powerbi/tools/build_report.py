"""Build the Enhanced Power BI Report (PBIR) from local metadata. No data is embedded."""
import json,hashlib,csv,io
from pathlib import Path
P=Path(__file__).resolve().parents[1]
R=P/'AutoPay_Radar.Report'
D=R/'definition'
model=json.loads((P/'AutoPay_Radar.SemanticModel/model.bim').read_text(encoding='utf-8-sig'))['model']
measures={m['name'] for t in model['tables'] for m in t.get('measures',[])}
columns={t['name']+'.'+c['name'] for t in model['tables'] for c in t['columns']}
BG,CARD,NAV,TEAL,BD,TD,BLUE,FG,MUTED,GRID,GREEN,ORANGE,PINK='#111827 #1E293B #0F172A #2DD4BF #FBBF24 #F87171 #60A5FA #F8FAFC #CBD5E1 #334155 #34D399 #F59E0B #FB7185'.split()
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(value if type(value)==str else json.dumps(value,indent=2,ensure_ascii=False),encoding='utf8')
def schema(name,ver):
    return {'$schema':f'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/{name}/{ver}/schema.json'}
def uid(name):return hashlib.sha256(('APR.'+name).encode()).hexdigest()[:20]
def lit(value):
    if type(value)==dict:return value
    if type(value)==bool:value=str(value).lower()
    elif type(value)==str:value="'"+value.replace("'","''")+"'"
    else:value=str(value)+'D'
    return {'expr':{'Literal':{'Value':value}}}
def color(value):return dict(solid=dict(color=lit(value)))
def obj(sel=None,**props):
    item={'properties':{k:lit(v) for k,v in props.items()}}
    if sel is not None:item['selector']=sel
    return [item]
def field(k):
    if k in measures:tbl,key,kind='Radar Measures',k,'Measure'
    else:
        assert k in columns,k
        tbl,key=k.split('.')
        kind='Column'
    return {kind:{'Expression':{'SourceRef':{'Entity':tbl}},'Property':key}}
def dyn(k):return {'expr':field(k)}
def ref(k):return ('Radar Measures.' if k in measures else '')+k
def proj(k,role):
    z=dict(field=field(k),queryRef=ref(k),nativeQueryRef=k.split('.')[-1],displayName=aliases.get(k,k.split('.')[-1].replace('_',' ').title() if '.' in k else k))
    if role in ('Category','Rows','Columns') and k not in measures:z['active']=True
    if ' run ' in k:z['displayName']=k.split(' run ')[0]
    return z
def fill(c):return {'solid':{'color':c}}
theme=dict(name='AutoPay Radar • Night Ledger',dataColors=[TEAL,BD,TD,BLUE,GREEN,ORANGE,PINK,'#A78BFA'],
    background=BG,foreground=FG,tableAccent=TEAL,good=GREEN,neutral=ORANGE,bad=PINK,
    foregroundNeutralSecondary=MUTED,foregroundNeutralTertiary=MUTED,backgroundLight=GRID,backgroundNeutral=CARD,
    textClasses={n:dict(fontFace='Segoe UI',fontSize=s,color=c) for n,s,c in [('callout',28,FG),('title',14,FG),('header',12,FG),('label',10,MUTED)]},
    visualStyles={'*':{'*':{'background':[dict(show=True,color=fill(CARD),transparency=0)],
    'border':[dict(show=True,color=fill(GRID),radius=10)],'title':[dict(fontSize=14,fontColor=fill(FG),fontFamily='Segoe UI Semibold')],
    'visualHeader':[dict(show=False)],'dropShadow':[dict(show=False)]}},
    'page':{'*':{'background':[dict(color=fill(BG),transparency=0)],'outspace':[dict(color=fill(NAV))]}}})
save(P/'AutoPay_Radar_Theme.json',theme)
save(R/'StaticResources/RegisteredResources/Radar.json',theme)
vers={'visual':'2.4.0','page':'2.0.0','report':'3.0.0'}
save(D/'version.json',dict(schema('versionMetadata','1.0.0'),version='2.0.0'))
save(D/'report.json',dict(schema('report','3.0.0'),themeCollection=dict(customTheme=dict(name='Radar.json',reportVersionAtImport=vers,type='RegisteredResources')),
    resourcePackages=[dict(name='RegisteredResources',type='RegisteredResources',items=[dict(name='Radar.json',path='Radar.json',type='CustomTheme')])],
    settings=dict(exportDataMode='None',useEnhancedTooltips=True,defaultFilterActionIsDataFilter=True,isPersistentUserStateDisabled=True,allowAutomatedInsightsNotification=False)))
titles=['Overview','Bank Benchmark','Decline Intelligence','Data Quality','Bank detail','Bank snapshot','Peer methodology','Monthly comparison','Governance methodology']
ids=[uid(x) for x in titles]
save(D/'pages/pages.json',dict(schema('pagesMetadata','1.0.0'),pageOrder=ids,activePageName=ids[0]))
bank='Dim_Bank.bank_name'
date='Dim_Date.month_start'
cohort='Cohort.Population'
file='QualityCoverage.File period'
status='DimDataQuality.validation_status'
segment='Segments.Segment'
aliases={'MoM Approval Change in pp':'Approval change (pp)','Matched-Bank Approval Change':'Matched banks',bank:'Bank',date:'Reporting month',cohort:'Population',file:'File month',status:'Status','QualityCoverage.source_state':'Verification','QualityIssues.issue_code':'Issue',
'Average Bank Approval':'Approval','Panel BD':'BD','Panel TD':'TD','Approval Volatility':'SD (pp)','Panel Months':'Months','Performance Gap':'Gap','Bank Approval Rank':'Rank','Performance Quadrant':'Classification','Total Active Records':'Active','Eligible Records':'Eligible','Provisional Records':'Provisional','Quarantined Records':'Quarantine','Analytical Coverage %':'Coverage','Month Availability':'Available','All Matched Change':'Matched','All Reporting Change':'Changing list','Top Months':'Eligible months','Calendar Anchor':'Availability'}
maps=[]
slicers={}
def start(i):
    global pg,items,names,idx
    idx=i
    items={}
    names={}
    pg=dict(schema('page','2.0.0'),name=ids[i],displayName=titles[i],width=1600,height=900,displayOption='FitToPage',objects=dict(background=obj(color=color(BG),transparency=0)))
    if i>=4:
        bind=uid('bind'+str(i))
        par=dict(name=uid('param'+str(i)),fieldExpr=field(bank))
        if i==4:
            par['boundFilter']=bind
            pg['filterConfig']=dict(filters=[dict(name=bind,field=field(bank),type='Categorical',howCreated='Drillthrough')])
        elif i==5:pg.update(width=466,height=488)
        elif i==6:pg.update(width=454,height=228)
        elif i==7:pg.update(width=442,height=312)
        else:pg.update(width=490,height=414)
        pg.update(visibility='HiddenInViewMode',type='Tooltip' if i>=5 else 'Drillthrough',
          pageBinding=dict(name=uid('binding'+str(i)),type='Tooltip' if i>=5 else 'Drillthrough',parameters=[par] if i<6 else [],acceptsFilterContext='Default'))
def add(key,kind,pos,title='',roles=None,objects=None,sort=None,asc=False,back=CARD,stroke=True,tt=False):
    x,y,w,h=pos
    assert x>=0 and y>=0 and x+w<=pg['width'] and y+h<=pg['height'],key
    assert key not in names,key
    name=uid(titles[idx]+'/'+key)
    names[key]=name
    layer=len(items)+1
    vc=dict(background=obj(show=True,color=color(back),transparency=0),border=obj(show=stroke,color=color(GRID),radius=10,width=1),visualHeader=obj(show=False))
    label=title if isinstance(title,str) and title else key
    description={'Quadrants':'Bank Performance vs Volatility. Each point represents a balanced bank. Refer to the comparison table for values and classifications.',
        'Period comparison':'Monthly approval changes for the reporting list and the subset present in both months, in percentage points.',
        'Monthly performance':'Unweighted approval, business decline and technical decline by calendar month. Breaks mark unavailable periods.',
        'Availability':'Availability by file month. Dots indicate eligible data, dashes missing or held records, question marks unresolved sources.',
        'Segmentation':'Counts by performance classification using mean approval and mean volatility across balanced banks.'}
    vc['general']=obj(altText=description.get(key,label))
    if title:vc['title']=obj(show=True,text=title,fontColor=color(FG),fontSize=13 if kind=='card' else 14,fontFamily='Segoe UI Semibold',alignment='left')
    else:vc['title']=obj(show=False)
    if tt:vc['visualTooltip']=obj(show=True,type='Canvas',section=ids[5])
    visual={'visualType':kind,'visualContainerObjects':vc,'objects':objects or {}}
    if roles:
        qs={r:dict(projections=[proj(k,r) for k in fields]) for r,fields in roles.items()}
        if kind=='lineChart':qs['Category']['showAll']=False
        query=dict(queryState=qs)
        if sort:query['sortDefinition']=dict(sort=[dict(field=field(sort),direction='Ascending' if asc else 'Descending')])
        visual['query']=query
    items[name]=dict(schema('visualContainer','2.4.0'),name=name,position=dict(x=x,y=y,width=w,height=h,z=layer*1000,tabOrder=layer*1000),visual=visual)
    maps.append([titles[idx],key,kind,*pos,title if type(title)==str else key,' | '.join(k+' = '+', '.join(v) for k,v in (roles or {}).items())])
    return visual
def text(key,pos,content,size=11,ink=MUTED,back=BG,bold=False):
    style={'fontFamily':'Segoe UI','fontSize':str(size)+'pt','color':ink,'fontWeight':'bold' if bold else 'normal'}
    runs=[dict(value=content,textStyle=style)]
    if key=='Context' and idx in (0,2):
        labels=[('\u25cf  Approval    ', TEAL),('\u25cf  Business decline    ', BD),('\u25cf  Technical decline    ', TD)] if idx==0 else [('\u25cf  Business decline     ',BD),('\u25cf  Technical decline     ',TD)]
        runs=[dict(value=label,textStyle=dict(style,color=col,fontWeight='bold')) for label,col in labels]
        runs.append(dict(value='   ·   Unweighted rates' if idx==0 else '   ·   Unweighted rates      |      Gaps show unavailable months',textStyle=style))
    if key=='Outcome legend':
        runs=[dict(value='●  '+label+'     ',textStyle=dict(style,color=c,fontWeight='bold'))
              for label,c in [('Approval',TEAL),('Business decline',BD),('Technical decline',TD)]]
    if key=='Context' and idx==1:
        runs=[dict(value='●  '+label+'     ',textStyle=dict(style,color=c,fontWeight='bold')) for label,c in groups]
    if key=='Logo':
        runs=[dict(value='◎  ',textStyle=dict(style,color=TEAL)),dict(value='AutoPay ',textStyle=style),dict(value='Radar',textStyle=dict(style,color=TEAL))]
    add(key,'textbox',pos,objects={'general':[{'properties':{'paragraphs':[dict(textRuns=runs)]}}]},back=back,stroke=False)
def button(key,pos,label,action,arg=None,active=False):
    sel=dict(id='default')
    v=add(key,'actionButton',pos,objects=dict(
        text=obj(show=True)+obj(sel,text=label,fontSize=12,bold=True,fontColor=color(TEAL if active else FG),fontFamily='Segoe UI'),
        icon=obj(show=False),fill=obj(show=True)+obj(sel,fillColor=color('#103B43' if active else NAV),transparency=0),
        outline=obj(show=True)+obj(sel,lineColor=color(TEAL if active else GRID),weight=1),
        shape=obj(tileShape='rectangleRoundedByPixel',rectangleRoundedCurve=8)),back=NAV,stroke=False)
    v['visualContainerObjects']['general']=obj(altText=label)
    prop={'show':True,'type':action}
    if arg:prop['bookmark' if action=='Bookmark' else 'navigationSection']=arg
    v['visualContainerObjects']['visualLink']=obj(**prop)
def slicer(key,pos,k,label,sync=None):
    v=add(key,'slicer',pos,roles={'Values':[k]},objects=dict(data=obj(mode='Dropdown'),
        header=obj(show=True,text=label,fontColor=color(MUTED),textSize=10,bold=True),
        items=obj(fontColor=color(BLUE),background=color(CARD),textSize=11),
        selection=obj(singleSelect=k==cohort,selectAllCheckboxEnabled=k!=cohort)))
    if sync:v['syncGroup']=dict(groupName=sync,fieldChanges=True,filterChanges=True)
    slicers.setdefault(ids[idx],[]).append(names[key])
def card(key,pos,k,title='',ink=FG,size=28,back=CARD,border=True):
    if 'Card '+k in measures:k='Card '+k
    add(key,'card',pos,title,{'Values':[k]},dict(categoryLabels=obj(show=False),
        labels=obj(color=color(ink),fontSize=size,fontFamily='Segoe UI Semibold',labelDisplayUnits=1),
        wordWrap=obj(show=True)),back=back,stroke=border)
groups=[('Strong and Consistent',GREEN),('Strong but Inconsistent','#FDE047'),
        ('Consistently Underperforming','#FB923C'),('Weak and Inconsistent',TD)]
def chrome(i,metrics):
    start(i)
    text('Band',(0,0,1600,80),' ',10,FG,NAV)
    text('Logo',(24,10,316,60),'AutoPay Radar',25,FG,NAV,True)
    for j,(x,w) in enumerate([(354,146),(510,187),(707,222),(939,153)]):
        button('Go '+titles[j],(x,17,w,46),titles[j],'PageNavigation',ids[j],i==j)
    button('Reset',(1410,17,166,46),'↺   Reset filters','Bookmark',uid('reset'))
    if i==3:
        card('Period',(1094,15,306,50),'File Caption','',MUTED,11,NAV,False)
        slicer('File period',(24,92,296,68),file,'Source file month')
        text('Context',(340,98,1236,50),'The file filter changes the cards and monthly charts. Issues and governance cover all file months.',12)
    else:
        card('Period',(1094,15,306,50),'Period Caption','',MUTED,11,NAV,False)
        slicer('Reporting period',(24,92,266,68),date,'Reporting period','period')
        slicer('Select bank',(302,92,340,68),bank,'Bank','bank')
        if i==0:
            slicer('Cohort',(654,92,252,68),cohort,'Cohort  ·  Default is all eligible')
            text('Context',(920,100,656,54),'Equal bank-month weights    •    Coverage uses all active rows',11)
        elif i==1:
            text('Context',(654,93,922,68),'Performance groups',11)
        else:
            text('Context',(656,94,918,60),'Eligible bank-months   /   Movement cards compare the latest valid matched pair. Fixed investigations ignore slicers.',11)
    for j,(label,k,c) in enumerate(metrics):
        card('KPI '+str(j+1),(24+313*j,172,300,102),k,label,c,28)
        if i==1:
            items[names['KPI '+str(j+1)]]['visual']['visualContainerObjects']['visualTooltip']=obj(show=True,type='Canvas',section=ids[6])
def data_colours(fields,colours):
    return sum([obj(dict(metadata=ref(k)),fill=color(c)) for k,c in zip(fields,colours)],[])
def chart(key,kind,pos,title,category,values,colours,sort=None,asc=False,tips=None,tt=False):
    roles={'Category':[category],'Y':values}
    if tips:roles['Tooltips']=tips
    o=dict(legend=obj(show=len(values)>1 and kind!='lineChart',position='Top',labelColor=color(MUTED),fontSize=10),
           categoryAxis=obj(show=True,showAxisTitle=False,labelColor=color(MUTED),fontSize=10),
           valueAxis=obj(show=True,showAxisTitle=False,labelColor=color(MUTED),fontSize=10,gridlineColor=color(GRID),gridlineShow=True),
           dataPoint=data_colours(values,colours),labels=obj(show=False))
    if kind=='lineChart':
        o['lineStyles']=obj(showMarker=True,markerSize=6,strokeWidth=3)
        o['categoryAxis']=obj(show=True,axisType='Categorical',labelColor=color(MUTED),fontSize=10,showAxisTitle=False)
    if category==date and kind in ('lineChart','clusteredColumnChart','columnChart'):
        o['categoryAxis']=obj(show=True,axisType='Scalar',labelColor=color(MUTED),fontSize=10,showAxisTitle=False)
    if kind=='clusteredBarChart':
        o['categoryAxis']=obj(show=True,maxMarginFactor=60,showAxisTitle=False,labelColor=color(MUTED),fontSize=10)
        o['labels']=obj(show=True,fontSize=10,color=color(FG),labelDisplayUnits=1)
        o['valueAxis']=obj(show=False,showAxisTitle=False,start=0)
    if len(values)==1:
        o['dataPoint']=obj(defaultColor=color(colours[0]))
        if isinstance(colours[0],dict):
            o['dataPoint']+=obj(dict(data=[{'dataViewWildcard':{'matchingOption':1}}]),fill=color(colours[0]))
    if key=='Change':
        o['legend']=obj(show=False)
    if category==segment:
        o['dataPoint']=[]
        for label,ink in groups:
            expr={'Comparison':{'ComparisonKind':0,'Left':field(segment),'Right':lit(label)['expr']}}
            o['dataPoint']+=obj(dict(data=[dict(scopeId=expr)]),fill=color(ink))
    return add(key,kind,pos,title,roles,o,sort or category,asc if sort else True,tt=tt)
def ranked(key,pos,title,m,c,asc=False,tips=None):
    return chart(key,'clusteredBarChart',pos,title,bank,[m],[c],m,asc,tips,True)
def trend(key,pos,title,series):
    values=[s+' run '+str(i) for s,c in series for i in range(1,12)]
    colours=[c for s,c in series for i in range(11)]
    chart(key,'lineChart',pos,title,date,values,colours,tips=['Calendar Anchor'])
def donut(key,pos,title):
    # Legend is tied to disposition, never use the changing performance population here.
    colours=[]
    for s,c in [('validated',TEAL),('provisional',BD),('quarantined',TD)]:
        expr={'Comparison':{'ComparisonKind':0,'Left':field(status),'Right':lit(s)['expr']}}
        colours+=obj(dict(data=[dict(scopeId=expr)]),fill=color(c))
    add(key,'donutChart',pos,title,{'Category':[status],'Y':['Status Rows']},
        dict(dataPoint=colours,legend=obj(show=True,position='Bottom',showTitle=False,labelColor=color(MUTED),fontSize=10),
             labels=obj(show=False),slices=obj(innerRadiusRatio=72)))
    x,y,w,h=pos
    card(key+' percent',(x+w//2-58,y+h//2-18,116,44),'Analytical Coverage %','',FG,16,CARD,False)
    items[names[key+' percent']]['visual']['visualContainerObjects']['background']=obj(show=False)
def table(key,pos,title,cols,heat=False,style=None):
    h=dict(fontColor=color(FG),backColor=color(GRID),fontSize=10,bold=True,wordWrap=True)
    o=dict(columnHeaders=obj(**h),values=obj(fontColorPrimary=color(FG),fontColorSecondary=color(MUTED),backColorPrimary=color(CARD),backColorSecondary=color('#213148'),fontSize=10,wordWrap=False),
           grid=obj(gridVertical=False,gridHorizontal=True,gridHorizontalColor=color(GRID),rowPadding=4),total=obj(totals=False))
    fields={'Values':cols}
    if key=='Peer matrix':
        widths=[274,138,130,118,138,118,146,96,312]
        o['columnWidth']=sum([obj(dict(metadata=ref(k)),value=w) for k,w in zip(cols,widths)],[])
        o['columnHeaders'][0]['properties']['autoSizeColumnWidth']=lit(False)
    if key in ('Bank context','History'):
        labels=['Bank','Approval','Months','Business decline','Technical decline','Volatility','Peer gap','Classification'] if key=='Bank context' else ['Month','Approval','Business decline','Technical decline','Prior approval','Approval change']
        widths=[290,126,104,178,180,142,144,336] if key=='Bank context' else [180,200,280,280,240,304]
        o['columnWidth']=sum([obj(dict(metadata=ref(k)),value=w) for k,w in zip(cols,widths)],[])
        o['columnHeaders'][0]['properties']['autoSizeColumnWidth']=lit(False)
        o['values'][0]['properties']['fontSize']=lit(11)
        o['columnHeaders'][0]['properties']['fontSize']=lit(11)
    if key=='Sources':
        o['columnWidth']=sum([obj(dict(metadata=ref(k)),value=w) for k,w in zip(cols,[110,136,76,86,116])],[])
    if heat:
        fields.update(Rows=[bank],Columns=[file])
        o.update(rowHeaders=obj(**h),subTotals=obj(rowSubtotals=False,columnSubtotals=False))
        o.pop('total')
    if style:
        for target,measure in style.items():
            o['values']+=obj(dict(metadata=ref(target),data=[{'dataViewWildcard':{'matchingOption':1}}]),fontColor=color(dyn(measure)))
    visual=add(key,'pivotTable' if heat else 'tableEx',pos,title,fields,o,None if heat else cols[0],True)
    if key in ('Bank context','History'):
        for col,label in zip(visual['query']['queryState']['Values']['projections'],labels):
            col['displayName']=label
def finish(protect=()):
    interactions=[]
    for src in protect:
        for k in protect[src]:
            interactions.append(dict(source=names[src],target=names[k],type='NoFilter'))
    if interactions:pg['visualInteractions']=interactions
    folder=D/'pages'/pg['name']
    save(folder/'page.json',pg)
    for name,v in items.items():save(folder/'visuals'/name/'visual.json',v)

chrome(0,[('Avg. Approval Rate','Average Approval Rate',TEAL),('Business Decline Rate','Average Business Decline Rate',BD),('Technical Decline Rate','Average Technical Decline Rate',TD),('Eligible Banks','Eligible Banks',BLUE),('Data Coverage','Analytical Coverage %',FG)])
trend('Monthly performance',(24,288,946,312),dyn('Trend Title'),[('Approval',TEAL),('BD',BD),('TD',TD)])
ranked('Top banks',(984,288,592,312),'Top 10 Banks by Approval Rate','Top Approval',TEAL,tips=['Top Months'])
comparison=chart('Period comparison','clusteredColumnChart',(24,614,608,262),'Monthly Approval Change (pp)',date,['MoM Approval Change in pp','Matched-Bank Approval Change'],[BLUE,TEAL])
comparison['query']['queryState']['Y']['projections'][0]['displayName']='Changing list'
comparison['visualContainerObjects']['visualTooltip']=obj(show=True,type='Canvas',section=ids[7])
chart('Segmentation','clusteredBarChart',(646,614,494,262),'Performance Groups  ·  Balanced Banks',segment,['Segment Banks'],[dyn('Segment Colour')],'Segment Banks')
donut('Coverage',(1154,614,422,262),'Data Coverage')
finish({'Coverage':['KPI 5'],'Cohort':['Segmentation']})

chrome(1,[('Balanced Banks','Balanced Banks',BLUE),('Peer Approval Rate','Peer Approval Benchmark',TEAL),('Mean Volatility','Peer Volatility Benchmark',FG),('Strong and Consistent','Strong and Consistent Banks',GREEN),('Priority Review','Banks Under Investigation',TD)])
axes=dict(show=True,showAxisTitle=True,labelColor=color(MUTED),gridlineColor=color(GRID),gridlineShow=True,fontSize=10)
def axisline(metric):
    return obj(dict(id='0'),show=True,value=dyn(metric),lineColor=color(BLUE),style='dashed',transparency=12,dataLabelShow=False)
add('Quadrants','scatterChart',(24,288,928,374),dyn('Scatter Heading'),
    {'Category':[bank],'X':['Average Bank Approval'],'Y':['Approval Volatility'],'Tooltips':['Performance Quadrant','Performance Gap','Panel Months']},
    dict(categoryAxis=obj(**axes),valueAxis=obj(**axes),legend=obj(show=False),fillPoint=obj(show=True),
         dataPoint=obj(defaultColor=color(dyn('Quadrant Colour')))+obj(dict(data=[{'dataViewWildcard':{'matchingOption':1}}]),fill=color(dyn('Quadrant Colour'))),
         xAxisReferenceLine=axisline('Peer Approval Benchmark'),y1AxisReferenceLine=axisline('Peer Volatility Benchmark')),tt=True)
for i,(lab,m,c,asc) in enumerate([('Top 10  /  Approval','Leaders',TEAL,False),('Bottom 10  /  Approval','Laggards',TD,True),('Lowest SD  /  pp','Most Stable',BLUE,True)]):
    button('View '+lab,(966+i*206,288,198,44),['Top 10','Bottom 10','Most Stable'][i],'Bookmark',uid('ranking'+str(i)))
    ranked(lab,(966,340,610,322),['Highest Approval Rates','Lowest Approval Rates','Lowest Volatility (pp)'][i],m,c,asc)
    if i:items[names[lab]]['isHidden']=True
rank_ids=[names[name] for name in ['Top 10  /  Approval','Bottom 10  /  Approval','Lowest SD  /  pp']]
rank_bookmarks=[]
for i,label in enumerate(['Top 10','Bottom 10','Most stable']):
    bm=uid('ranking'+str(i))
    rank_bookmarks.append(dict(name=bm))
    containers={vn:dict(singleVisual=dict(visualType='clusteredBarChart',**({} if vn==rank_ids[i] else dict(display=dict(mode='hidden'))))) for vn in rank_ids}
    save(D/'bookmarks'/(bm+'.bookmark.json'),dict(schema('bookmark','2.0.0'),name=bm,displayName=label,
         options=dict(applyOnlyToTargetVisuals=True,targetVisualNames=rank_ids,suppressActiveSection=True,suppressDisplay=False,suppressData=True),
         explorationState=dict(version='1.3',activeSection=ids[1],sections={ids[1]:dict(visualContainers=containers)})))
table('Peer matrix',(24,676,1552,200),'Balanced Bank Comparison',
      [bank,'Average Bank Approval','Panel BD','Panel TD','Approval Volatility','Panel Months','Performance Gap','Bank Approval Rank','Performance Quadrant'],
      style={'Performance Quadrant':'Quadrant Colour','Performance Gap':'Quadrant Colour'})
finish()

chrome(2,[('Business Decline Rate','Average Business Decline Rate',BD),('Technical Decline Rate','Average Technical Decline Rate',TD),(dyn('Pair Caption'),'Latest Valid MoM',dyn('Latest Colour')),('Approval Increased','Banks Recording an Increase',GREEN),('Approval Decreased','Banks Recording a Decrease',PINK)])
trend('Decline trends',(24,288,532,304),'Monthly Decline Rates',[('BD',BD),('TD',TD)])
ranked('Highest BD',(570,288,496,304),'Top 10 by Business Decline Rate','High BD',BD)
ranked('Highest TD',(1080,288,496,304),'Top 10 by Technical Decline Rate','High TD',TD)
chart('Change','columnChart',(24,606,440,270),'Monthly Approval Change (pp)',date,['Approval Increase','Approval Decrease'],[GREEN,PINK])
chart('Bias','clusteredColumnChart',(478,606,502,206),'Changing List vs Matched Banks',date,['All Reporting Change','All Matched Change'],[BLUE,TEAL])
card('April comparison',(478,814,502,35),'Bias Evidence','',FG,11,CARD,False)
text('Bias note',(478,849,502,27),'Roster changes reverse the April direction.',10,MUTED,CARD)
text('May headline',(994,606,582,76),'May 2025 — Unusual increase under investigation',15,BD,CARD,True)
card('Fixed may',(994,682,582,55),'May Evidence','',FG,13,CARD,False)
card('Offset',(994,737,582,52),'May Composition','',TEAL,11,CARD,False)
text('Interpretation',(994,789,582,87),'The increase appears in both cohorts. Reporting comparability remains under review. No operational cause has been established.',11,MUTED,CARD)
finish({'Select bank':['Bias','April comparison','Fixed may','Offset'],'Reporting period':['April comparison','Fixed may','Offset']})

chrome(3,[('Active Records','Total Active Records',FG),('Rate Eligible','Eligible Records',TEAL),('Provisional','Provisional Records',BD),('Quarantined','Quarantined Records',TD),('Data Coverage','Analytical Coverage %',BLUE)])
donut('Disposition',(24,288,402,224),'Validation Status')
chart('Coverage by file','clusteredColumnChart',(440,288,556,224),'Data Coverage by File Month',file,['Analytical Coverage %'],[TEAL])
chart('Eligible vs held','columnChart',(1010,288,566,224),'Eligible and Held Records',file,['Eligible Records','Held Records'],[TEAL,TD])
table('Availability',(24,526,564,168),'Availability  ·  ● eligible   – absent or held   ? unresolved',['Month Availability'],True,{'Month Availability':'Availability Colour'})
table('Sources',(24,708,564,168),'Source Verification by File Month',[file,'QualityCoverage.source_state','Total Active Records','Eligible Records','Analytical Coverage %'],style={'Analytical Coverage %':'Coverage Colour'})
issues=chart('Issues','clusteredBarChart',(602,526,446,350),'Issues on Held Records','QualityIssues.issue_code',['Issue Occurrences'],[ORANGE],'Issue Occurrences')
scope_note='Provisional and quarantined observations only. Issue categories may overlap.'
issues['visualContainerObjects']['subTitle']=obj(show=True,text=scope_note,titleWrap=True,fontColor=color(MUTED),fontSize=11,alignment='left')
issues['visualContainerObjects']['general']=obj(altText='Issues on Held Records. '+scope_note)
text('Governance heading',(1062,526,514,48),'Release Governance    ·    All file months',14,FG,NAV,True)
indicators=[
    ('Source-confirmed reporting months','Release Confirmed Months',BLUE),
    ('Rate-eligible records','Release Rate Status',TEAL),
    ('Volume-eligible records','Release Volume Status',FG),
    ('Publication-ready records','Release Publication Status',FG),
    ('Unknown volume units','Release Unknown Units',BD),
    ('Reuse authorization pending','Release Reuse Pending',BD)]
for i,(label,measure,ink) in enumerate(indicators):
    y=574+i*45
    background=CARD if i%2==0 else '#243349'
    text('Label '+measure,(1062,y,326,45),label,12,FG,background)
    card(measure,(1388,y,188,45),measure,'',ink,14,background,False)
    props=items[names[measure]]['visual']['visualContainerObjects']
    props['visualTooltip']=obj(show=True,type='Canvas',section=ids[8])
    props['general']=obj(altText='Release governance. '+label+'. All file months.')
text('Governance hint',(1062,844,514,32),'Hover over either of the last two counts for definitions.',10,MUTED,NAV)
fixed=['Issues']+[measure for _,measure,_ in indicators]
finish({'File period':fixed,'Disposition':fixed+['KPI 1','KPI 2','KPI 3','KPI 4','KPI 5']})

start(4)
button('Back',(24,18,142,48),'‹   Back','Back')
text('Detail title',(188,12,680,64),'Bank Performance History',24,FG,BG,True)
text('Outcome legend',(886,21,690,48),'Rate legend',12,MUTED,BG,True)
table('Bank context',(24,92,1552,134),'Selected Bank',
      [bank,'Average Approval Rate','Eligible Months','Average Business Decline Rate','Average Technical Decline Rate','Approval Volatility','Performance Gap','Performance Quadrant'])
trend('Full history',(24,240,1552,328),'Monthly Rates',[('Approval',TEAL),('BD',BD),('TD',TD)])
table('History',(24,582,1552,294),'Monthly Rate Comparison',[date,'Average Approval Rate','Average Business Decline Rate','Average Technical Decline Rate','Previous Month Approval','MoM Approval Change in pp'])
finish()
start(5)
card('Bank',(8,4,450,54),'Bank Label','',FG,15,NAV,False)
for i,(title,k,col) in enumerate([('Mean approval','Average Approval Rate',TEAL),('Eligible months','Eligible Months',FG),('Peer reference','Peer Approval Benchmark',BLUE),('Panel gap','Performance Gap',FG),('Business decline','Average Business Decline Rate',BD),('Technical decline','Average Technical Decline Rate',TD)]):
    card('Detail '+str(i),(8+(i%2)*229,64+int(i/2)*109,221,101),k,title,col,18)
card('Class',(8,391,450,86),'Performance Quadrant','Expanded group',FG,13)
finish()
start(6)
text('Peer guide',(10,8,434,48),'How to read the benchmark',16,TEAL,NAV,True)
text('Peer description',(10,60,434,156),'Each dot is a balanced bank. Lines show the mean approval rate and mean population standard deviation across peers. Bank selections keep these cutoffs fixed. Volatility needs two months. Priority review flags low approval with high volatility.',12,FG,CARD)
finish()
start(7)
card('Comparison title',(8,6,426,48),'Comparison Month','',FG,16,NAV,False)
for i,(label,measure,ink) in enumerate([('Changing list','MoM Approval Change in pp',BLUE),('Matched banks','Matched-Bank Approval Change',TEAL)]):
    card(label,(8+216*i,62,210,90),measure,label,ink,17)
card('Pairs',(8,160,426,70),'Matched Banks','Banks in both months',FG,14)
text('Interpretation',(8,236,426,70),'The changing list includes every reporting bank in the selection. The matched list keeps banks present in both adjacent months.',11,MUTED,CARD)
finish()
start(8)
text('Method title',(10,10,470,48),'How to read release governance',16,TEAL,NAV,True)
for i,(title,description) in enumerate([
    ('Source verification','The workbook evidence confirms the reporting month.'),
    ('Rate eligibility','Source, identity, structure and numeric checks pass without a blocking conflict.'),
    ('Volume eligibility','The record passes the rate checks and has a verified volume unit.'),
    ('Publication readiness','Volume eligibility and recorded reuse evidence are both required.')]):
    text('Definition '+str(i),(10,62+i*64,470,62),title+'  ·  '+description,11,FG,CARD)
text('Limitation',(10,322,470,82),'Performance metrics use unweighted eligible observations. Transaction volume units and publication authorization remain unverified.',12,BD,NAV,True)
finish()
save(D/'bookmarks/bookmarks.json',dict(schema('bookmarksMetadata','1.0.0'),items=[dict(name=uid('reset'))]+rank_bookmarks))
sections={}
for page,vis in slicers.items():
    sections[page]=dict(visualContainers={name:dict(singleVisual=dict(visualType='slicer',objects=dict(remove=[dict(object='general',property='filter')]))) for name in vis})
save(D/'bookmarks'/(uid('reset')+'.bookmark.json'),dict(schema('bookmark','2.0.0'),name=uid('reset'),displayName='Reset filters',options=dict(applyOnlyToTargetVisuals=True,targetVisualNames=[v for group in slicers.values() for v in group],suppressActiveSection=True,suppressDisplay=True,suppressData=False),explorationState=dict(version='1.3',activeSection=ids[0],sections=sections)))
buffer=io.StringIO()
writer=csv.writer(buffer,lineterminator='\n')
writer.writerow(['Page','Panel','Native visual','x','y','width','height','Title','Fields'])
writer.writerows(maps)
save(P/'design/Field_map.csv',buffer.getvalue())
print(len(maps),'visuals')
