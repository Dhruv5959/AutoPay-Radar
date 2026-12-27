# Run against this report's local Desktop session, never a remote server.
param([Parameter(Mandatory=$true)][int]$Port)
$ErrorActionPreference='Stop'
$bin=(Get-AppxPackage Microsoft.MicrosoftPowerBIDesktop).InstallLocation+'\bin'
[void][System.Reflection.Assembly]::LoadFrom("$bin\Microsoft.PowerBI.AdomdClient.dll")
$c=[Microsoft.AnalysisServices.AdomdClient.AdomdConnection]::new("Data Source=localhost:$Port;Connect Timeout=8")
function Invoke-RadarRead([string]$Query) {
    $cmd=$c.CreateCommand()
    $cmd.CommandText=$Query
    $reader=$cmd.ExecuteReader()
    try {
        while ($reader.Read()) {
            $row=[ordered]@{}
            for ($i=0;$i -lt $reader.FieldCount;$i++) {
                $val=if ($reader.IsDBNull($i)) { $null } else { $reader.GetValue($i) }
                $row[$reader.GetName($i).Split('[')[-1].TrimEnd(']')]=$val
            }
            [PSCustomObject]$row
        }
    } finally { $reader.Close() }
}
$c.Open()
try {
    $tables=Invoke-RadarRead 'select [Name] from $SYSTEM.TMSCHEMA_TABLES'
    foreach ($name in @("Fact_Execution","Radar Measures","Dim_Bank","QualityCoverage","Segments","ReleaseGovernance")) {
        if ($name -notin $tables.Name) {throw "Wrong model. Check the local Desktop port."}
    }
    $results=[ordered]@{}
    $results.overall=Invoke-RadarRead @'
EVALUATE ROW("Active",[Total Active Records],"Eligible",[Eligible Records],"Provisional",[Provisional Records],
"Quarantined",[Quarantined Records],"Coverage",[Analytical Coverage %],"Banks",[Eligible Banks],"Months",[Confirmed Months],
"Balanced",[Balanced Banks],"PanelRows",CALCULATE(COUNTROWS(Fact_Execution),Fact_Execution[in_balanced_cohort]=1),
"HistoricalRows",CALCULATE(COUNTROWS(Fact_Execution),Fact_Execution[is_original]=TRUE()),
"Volume",[Volume Eligible],"Peer",[Peer Approval Benchmark],"SD",[Peer Volatility Benchmark],"Priority",[Banks Under Investigation],
"Strong",[Strong and Consistent Banks],"MayPairs",[May Pairs],"MayUp",[May Increases],"April",[April Original],
"May",[May Original],"MayChange",[May Original Change],"BDdrop",[May BD Reduction],"TDdrop",[May TD Reduction],
"ExpandedChange",[May Expanded Change],"AprilAll",[April All],"AprilMatched",[April Matched],
"Latest",FORMAT([Latest Pair Date],"yyyy-MM"),"up",[Banks Recording an Increase],"down",[Banks Recording a Decrease],
"MoM",[Latest Valid MoM],"Approval",[Average Approval Rate],"BD",[Average Business Decline Rate],"TD",[Average Technical Decline Rate])
'@
    $results.periods=Invoke-RadarRead @'
EVALUATE SUMMARIZECOLUMNS(Dim_Date[year_month],"Inventory",[Calendar Anchor],"MeanRate",[Average Approval Rate],
"BD",[Average Business Decline Rate],"TD",[Average Technical Decline Rate],"Panel",[Average Bank Approval],
"MoM",[MoM Approval Change in pp],"Matched",[Matched-Bank Approval Change],"Pairs",[Matched Banks],
"Volatility",[Peer Volatility Benchmark],"Strong",[Strong and Consistent Banks])
'@
    $results.banks=Invoke-RadarRead @'
EVALUATE SUMMARIZECOLUMNS(Dim_Bank[bank_id],Dim_Bank[bank_name],"Rate",[Average Bank Approval],"SD",[Approval Volatility],
"Classification",[Performance Quadrant],"Rank",[Bank Approval Rank],"Peer",[Peer Approval Benchmark],"PeerSD",[Peer Volatility Benchmark],
"Coverage",[Analytical Coverage %],"EligibleMonths",[Eligible Months],"Gap",[Performance Gap])
'@
    $results.groups=Invoke-RadarRead 'EVALUATE SUMMARIZECOLUMNS(Segments[Segment],"Banks",[Segment Banks])'
    $results.groupsByCohort=Invoke-RadarRead 'EVALUATE SUMMARIZECOLUMNS(Cohort[Population],"Banks",[Eligible Banks],"Months",[Eligible Months],"Coverage",[Analytical Coverage %])'
    $results.inventory=Invoke-RadarRead 'EVALUATE SUMMARIZECOLUMNS(QualityCoverage[filename_month],"Active",[Total Active Records],"Eligible",[Eligible Records],"Coverage",[Analytical Coverage %],"Statuses",[Status Rows])'
    $results.singleBank=Invoke-RadarRead 'EVALUATE CALCULATETABLE(ROW("Peer",[Peer Approval Benchmark],"PeerSD",[Peer Volatility Benchmark],"Coverage",[Analytical Coverage %],"Banks",[Eligible Banks]),Dim_Bank[bank_name]="ICICI Bank")'
    $results.singlePeriod=Invoke-RadarRead 'EVALUATE CALCULATETABLE(ROW("SD",[Peer Volatility Benchmark],"Strong",[Strong and Consistent Banks],"Latest",[Latest Valid MoM]),Dim_Date[year_month]="2025-08")'
    $results.runs=Invoke-RadarRead 'EVALUATE SUMMARIZECOLUMNS(Dim_Bank[bank_id],Dim_Date[year_month],"Series",[Line Segment],"Rate",[Average Approval Rate])'
    $results.skips=Invoke-RadarRead 'EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(Dim_Date[year_month],"Series",[Line Segment]),Dim_Date[year_month] IN {"2025-01","2025-03","2025-04"})'
    $results.axis=Invoke-RadarRead @'
EVALUATE SUMMARIZECOLUMNS(Dim_Date[month_start],
    "Label",FORMAT(SELECTEDVALUE(Dim_Date[month_start]),"yyyy-MM"),
    "Inventory",[Calendar Anchor],"Approval",[Average Approval Rate],"Series",[Line Segment],
    "List",[MoM Approval Change in pp],"Matched",[Matched-Bank Approval Change],
    "Up",[Approval Increase],"Down",[Approval Decrease],"Display",[Card Matched-Bank Approval Change])
'@
    $results.axisSkipped=Invoke-RadarRead 'EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(Dim_Date[month_start],"Label",FORMAT(SELECTEDVALUE(Dim_Date[month_start]),"yyyy-MM"),"Series",[Line Segment]),Dim_Date[month_start] IN {DATE(2025,1,1),DATE(2025,3,1),DATE(2025,4,1)})'
    $results.display=Invoke-RadarRead 'EVALUATE ROW("April",[Bias Evidence],"Period",[Period Caption],"Card",[Card Latest Valid MoM],"FileMonths",DISTINCTCOUNT(QualityCoverage[File period]),"Heading",[Scatter Heading],"SingleMonthSD",CALCULATE([Card Peer Volatility Benchmark], Dim_Date[month_start]=DATE(2025,1,1)),"ActualZero",CALCULATE([Card Banks Under Investigation],Dim_Bank[bank_name]="Airtel Payments Bank"))'
    $indicators=@'
"Source",[Release Confirmed Months],"Rate",[Release Rate Status],
"Volume",[Release Volume Status],"Publication",[Release Publication Status],
"Unknown",[Release Unknown Units],"Pending",[Release Reuse Pending],
"Publishable",[Release Publication Ready],"ActiveRelease",[Release Records]
'@
    $results.governance=Invoke-RadarRead "EVALUATE ROW($indicators)"
    $results.governanceByFile=Invoke-RadarRead "EVALUATE SUMMARIZECOLUMNS(QualityCoverage[filename_month],QualityCoverage[File period], ""LocalActive"",[Total Active Records],""LocalEligible"",[Eligible Records],$indicators)"
    $results.governanceFiltered=Invoke-RadarRead @"
EVALUATE CALCULATETABLE(ROW($indicators),
 Dim_Bank[bank_name]="ICICI Bank",Dim_Date[year_month]="2025-06",
 Cohort[Population]="Expanded 34", DimDataQuality[validation_status]="provisional",
 QualityCoverage[filename_month]="2025-06")
"@
    $results.heldIssues=Invoke-RadarRead 'EVALUATE SUMMARIZECOLUMNS(QualityIssues[issue_code],"Occurrences",[Issue Occurrences])'
    $results | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 -LiteralPath "$PSScriptRoot\..\documentation\Desktop_results.json"
    $results.overall | ConvertTo-Json
} finally { $c.Close() }
