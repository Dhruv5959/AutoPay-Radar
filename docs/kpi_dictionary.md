# KPI definitions for the local audit

## Phase 05B performance definitions

Use the [proposed measure inventory](proposed_dax_measures.md) for the reporting grain, denominators, filters and SQL checks for each metric. [Analytical methodology](analytical_methodology.md) defines panel selection, precision and missingness. The older October diagnostic remains outside the business analysis.

| Metric | Calculation and unit | Required population |
| --- | --- | --- |
| Usable share | Eligible rows divided by active rows, percent | Selected file inventory |
| Monthly outcome | Arithmetic mean of one fractional rate per bank, displayed as percent | Named cross-section or fixed panel |
| Peer gap | 100 times bank approval less the mean of other banks, in points | At least two eligible banks in one month |
| Matched movement | 100 times current minus prior fraction, averaged across matches, in points | Same key in adjacent calendar months |
| Relative movement | Fractional difference divided by prior rate, displayed as percent | Same pair, nonzero prior rate |
| Rolling mean | Arithmetic mean of three consecutive monthly fractions | Three complete observations per key |
| Variation and range | Population SD and maximum minus minimum, multiplied by 100 for points | All five panel observations |
| Adjusted score | Average approval minus one population SD, percent scale | Fixed panel, sensitivity only |
| TD share of declines | Mean of TD divided by BD plus TD per bank, percent | Exclude zero decline denominators |
| Selection gap | Changing-list change less matched change, in points | Same adjacent dates |

## Earlier audit checks

All rates are stored as decimal fractions. Multiply by 100 for display as percentages. Subtract two displayed percentages to obtain percentage points.

| Check | Calculation | Interpretation |
|---|---|---|
| Mean approval or TD | Sum the listed rates and divide by the number of rows | Gives each listed bank equal weight in the checked month |
| Volume-weighted approval | Sum of volume times approval, divided by sum of volume | Larger reported volumes receive more weight. Requires positive total weight and compatible scales. |
| Median approval | Middle sorted rate, averaging the middle pair for even counts | Less sensitive to extreme rates than the mean |
| Maximum or minimum | Extreme rate and all matching source labels | A tie needs review when comparing with a single named benchmark |
| Rate total | Approval + BD + TD | A row-level consistency check within 0.02 percentage points |
| Benchmark difference | Python percentage minus supplied percentage | Pass at absolute difference up to 0.01 percentage points and matching named bank, if specified |

The October check requires a single matching table of 50 complete, distinct listed labels without blocking exceptions. A common multiplier cancels from numerator and denominator. That permits an explicitly provisional same-month comparison. Absolute attempt estimates and cross-period weighting require verified units.

For internal comparisons filter rate_eligible first and report the period and distinct bank count. For changes over time compare a fixed intersection of verified IDs or disclose membership changes. Never bridge gaps in a rolling window. The eligible bank-month count is the number of unique verified ID and reporting-month pairs. The denominator for a named cohort is its defined banks times its required months. The wider ecosystem denominator is unknown.

Use verified_weighted_approval only with volume_eligible rows. It uses estimated attempts converted to a common scale and rejects missing, repeated or unverified inputs. No eligible volumes are currently available. Keep the October diagnostic separate from business metrics.

Execution statistics can include retries. They cannot measure unique customers, first-attempt collection, individual payment outcomes, permanent loss or revenue. Business decline does not establish customer responsibility. Technical decline does not locate the fault. These listed banks cannot be assumed to cover the ecosystem. Registration counts describe a separate process. Personal payment readiness would need separate user-entered data.
