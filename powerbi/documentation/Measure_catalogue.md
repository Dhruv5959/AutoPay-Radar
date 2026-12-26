# DAX inventory

See [formulas](../dax/Measures.dax). Display formats are defined in model.bim. Measures with no numeric format return text or colour values.

|Folder|Measure|Format|Context|
|---|---|---|---|
|01 Inventory|Total Active Records|#,0|File-month inventory only. Independent of bank, reporting date and disposition.|
|01 Inventory|Eligible Records|#,0|File-month inventory only. Independent of bank, reporting date and disposition.|
|01 Inventory|Provisional Records|#,0|File-month inventory only. Independent of bank, reporting date and disposition.|
|01 Inventory|Quarantined Records|#,0|File-month inventory only. Independent of bank, reporting date and disposition.|
|01 Inventory|Volume Eligible|#,0|File-month inventory only. Independent of bank, reporting date and disposition.|
|01 Inventory|Unresolved Rows|#,0|File-month inventory only. Independent of bank, reporting date and disposition.|
|01 Inventory|Analytical Coverage %|0.00%;-0.00%;0.00%|Ratio of sums. All active records in the file selection remain in the denominator.|
|01 Inventory|Held Records|#,0|01 Inventory / Held Records|
|01 Inventory|Status Rows|#,0|01 Inventory / Status Rows|
|01 Inventory|Issue Occurrences|#,0|Release-wide occurrences. Overlapping issues cannot be summed to count unique observations.|
|01 Inventory|Confirmed Months|#,0|01 Inventory / Confirmed Months|
|01 Inventory|File Months|#,0|01 Inventory / File Months|
|01 Inventory|Month Availability|Text|File month is applied to the calendar only for this availability lookup. ? unresolved, dot eligible, dash missing or held.|
|01 Inventory|Availability Colour|Text|01 Inventory / Availability Colour|
|01 Inventory|Coverage Colour|Text|01 Inventory / Coverage Colour|
|02 Performance|Population Label|Text|02 Performance / Population Label|
|02 Performance|Average Approval Rate|0.00%;-0.00%;0.00%|Arithmetic mean per eligible bank-month, scoped by reporting period, bank and population. No volume weights.|
|02 Performance|Average Business Decline Rate|0.00%;-0.00%;0.00%|Arithmetic mean per eligible bank-month, scoped by reporting period, bank and population. No volume weights.|
|02 Performance|Average Technical Decline Rate|0.00%;-0.00%;0.00%|Arithmetic mean per eligible bank-month, scoped by reporting period, bank and population. No volume weights.|
|02 Performance|Eligible Banks|#,0|02 Performance / Eligible Banks|
|02 Performance|Eligible Months|#,0|02 Performance / Eligible Months|
|02 Performance|Latest Observed|mmm yyyy|02 Performance / Latest Observed|
|02 Performance|Period Caption|Text|02 Performance / Period Caption|
|02 Performance|Trend Title|Text|02 Performance / Trend Title|
|02 Performance|Period Approval|0.00%;-0.00%;0.00%|02 Performance / Period Approval|
|02 Performance|Top Approval|0.00%;-0.00%;0.00%|02 Performance / Top Approval|
|02 Performance|Top Months|#,0|02 Performance / Top Months|
|03 Expanded panel|Average Bank Approval|0.00%;-0.00%;0.00%|Fixed expanded cohort membership, selected reporting dates. Independent of the Overview cohort switch.|
|03 Expanded panel|Panel BD|0.00%;-0.00%;0.00%|Fixed expanded cohort membership, selected reporting dates. Independent of the Overview cohort switch.|
|03 Expanded panel|Panel TD|0.00%;-0.00%;0.00%|Fixed expanded cohort membership, selected reporting dates. Independent of the Overview cohort switch.|
|03 Expanded panel|Panel Months|#,0|Fixed expanded cohort membership, selected reporting dates. Independent of the Overview cohort switch.|
|03 Expanded panel|Balanced Banks|#,0|Fixed expanded cohort membership, selected reporting dates. Independent of the Overview cohort switch.|
|03 Expanded panel|Approval Volatility|0.00" pp"|Population SD in points for a single expanded bank. Requires two or more observed dates.|
|03 Expanded panel|Peer Approval Benchmark|0.00%;-0.00%;0.00%|Equally weighted mean of expanded bank statistics. Removes the bank selection and preserves date context.|
|03 Expanded panel|Peer Volatility Benchmark|0.00" pp"|Equally weighted mean of expanded bank statistics. Removes the bank selection and preserves date context.|
|03 Expanded panel|Performance Gap|+0.000" pp";-0.000" pp";0.000" pp"|Inclusive expanded mean reference, distinct from the leave-one-out SQL peer gap.|
|03 Expanded panel|Performance Quadrant|Text|Descriptive mean thresholds. Equality counts as strong or steady. No rating for a single month.|
|03 Expanded panel|Quadrant Colour|Text|03 Expanded panel / Quadrant Colour|
|03 Expanded panel|Strong and Consistent Banks|#,0|Count of selected expanded banks relative to the full peer reference. Priority means weak and inconsistent, an exploratory screen.|
|03 Expanded panel|Banks Under Investigation|#,0|Count of selected expanded banks relative to the full peer reference. Priority means weak and inconsistent, an exploratory screen.|
|03 Expanded panel|Segment Banks|#,0|Count of selected expanded banks relative to the full peer reference. Priority means weak and inconsistent, an exploratory screen.|
|03 Expanded panel|Segment Colour|Text|03 Expanded panel / Segment Colour|
|03 Expanded panel|Bank Approval Rank|#,0|Bank filters cleared for ranking peers. The date filter stays in force.|
|03 Expanded panel|Leaders|0.00%;-0.00%;0.00%|03 Expanded panel / Leaders|
|03 Expanded panel|Laggards|0.00%;-0.00%;0.00%|03 Expanded panel / Laggards|
|03 Expanded panel|Most Stable|0.00" pp"|03 Expanded panel / Most Stable|
|03 Expanded panel|High BD|0.00%;-0.00%;0.00%|03 Expanded panel / High BD|
|03 Expanded panel|High TD|0.00%;-0.00%;0.00%|03 Expanded panel / High TD|
|04 Calendar movement|Previous Month Approval|0.00%;-0.00%;0.00%|Exact prior calendar month, including just outside the visible window. Blank if no current or preceding observation.|
|04 Calendar movement|MoM Approval Change in pp|+0.000" pp";-0.000" pp";0.000" pp"|Single month only. Calendar adjacency is required.|
|04 Calendar movement|Matched-Bank Approval Change|+0.000" pp";-0.000" pp";0.000" pp"|Only banks with observations at both exact calendar endpoints. Flat pairs count in neither direction.|
|04 Calendar movement|Up in Month|#,0|Only banks with observations at both exact calendar endpoints. Flat pairs count in neither direction.|
|04 Calendar movement|Down in Month|#,0|Only banks with observations at both exact calendar endpoints. Flat pairs count in neither direction.|
|04 Calendar movement|Matched Banks|#,0|Only banks with observations at both exact calendar endpoints. Flat pairs count in neither direction.|
|04 Calendar movement|Latest Pair Date|mmm yyyy|Latest selected end date with an actual adjacent pair. Prior endpoint can precede the visible period.|
|04 Calendar movement|Latest Valid MoM|+0.000" pp";-0.000" pp";0.000" pp"|04 Calendar movement / Latest Valid MoM|
|04 Calendar movement|Banks Recording an Increase|#,0|04 Calendar movement / Banks Recording an Increase|
|04 Calendar movement|Banks Recording a Decrease|#,0|04 Calendar movement / Banks Recording a Decrease|
|04 Calendar movement|Pair Caption|Text|04 Calendar movement / Pair Caption|
|04 Calendar movement|Movement Colour|Text|04 Calendar movement / Movement Colour|
|04 Calendar movement|Latest Colour|Text|04 Calendar movement / Latest Colour|
|04 Calendar movement|All Reporting Change|+0.000" pp";-0.000" pp";0.000" pp"|04 Calendar movement / All Reporting Change|
|04 Calendar movement|All Matched Change|+0.000" pp";-0.000" pp";0.000" pp"|04 Calendar movement / All Matched Change|
|05 Historical investigation|April All|+0.000" pp";-0.000" pp";0.000" pp"|05 Historical investigation / April All|
|05 Historical investigation|April Matched|+0.000" pp";-0.000" pp";0.000" pp"|05 Historical investigation / April Matched|
|05 Historical investigation|April Original|0.00%;-0.00%;0.00%|Locked release comparison, immune to bank, population and period slicers.|
|05 Historical investigation|May Original|0.00%;-0.00%;0.00%|Locked release comparison, immune to bank, population and period slicers.|
|05 Historical investigation|May Original Change|+0.000" pp";-0.000" pp";0.000" pp"|Locked release comparison, immune to bank, population and period slicers.|
|05 Historical investigation|May Increases|#,0|Locked release comparison, immune to bank, population and period slicers.|
|05 Historical investigation|May Pairs|#,0|Locked release comparison, immune to bank, population and period slicers.|
|05 Historical investigation|May Expanded Change|+0.000" pp";-0.000" pp";0.000" pp"|Locked release comparison, immune to bank, population and period slicers.|
|05 Historical investigation|May BD Reduction|0.00" pp"|05 Historical investigation / May BD Reduction|
|05 Historical investigation|May TD Reduction|0.00" pp"|05 Historical investigation / May TD Reduction|
|05 Historical investigation|May Evidence|Text|05 Historical investigation / May Evidence|
|05 Historical investigation|May Composition|Text|05 Historical investigation / May Composition|
|05 Historical investigation|Bias Evidence|Text|05 Historical investigation / Bias Evidence|
|06 Calendar display|Calendar Anchor|Text|Keeps the inventory calendar visible, including gaps, with no imputed performance.|
|06 Calendar display|Approval run 1|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|Approval run 2|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|Approval run 3|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|Approval run 4|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|Approval run 5|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|BD run 1|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|BD run 2|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|BD run 3|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|BD run 4|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|BD run 5|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|TD run 1|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|TD run 2|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|TD run 3|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|TD run 4|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|
|06 Calendar display|TD run 5|0.00%;-0.00%;0.00%|One verified calendar run per line series. Endpoint markers keep isolated months visible.|