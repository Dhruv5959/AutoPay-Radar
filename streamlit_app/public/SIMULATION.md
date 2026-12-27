# Simulation and disclosure

This portfolio demonstration is independent of the restricted research that inspired the workflow. Names are assembled from invented combinations of word fragments. Any resemblance to an actual institution is coincidental. No real observations, renamed institutions, sampled source rows, private thresholds or historical events are used. All validation and governance categories here are simulated.

The [generator](radar/demo.py) uses NumPy default_rng with seed 80317. It forms 56 names and 24 monthly periods beginning January 2023. A core of 32 reports in every verified month. Each month also draws 12–20 rotating names without replacement. Two complete dates are simulated source holds. A subset of rotating records has simulated identity or source issues.

A bank-specific baseline, drift and random variation combine with a shared sinusoidal movement and temporary level shift. Technical decline has its own level, noise and one common shock. Values are clipped and rounded to integer basis points. The simulated remaining category is assigned the balance of 10,000 basis points. This is a generation constraint, never a repair for missing source rates.

All percentages are unweighted. Standard deviation uses the population convention and requires two observations. The default peer cutoffs average the individual approval means and standard deviations of complete banks. Scores on the approval boundary count as strong. Scores on the volatility boundary count as consistent. No composite winner or financial risk rating is calculated.

Coverage measures eligible rows divided by collected rows. A missing bank contributes no row. A held record contributes to coverage's denominator only. A month with no qualified performance appears as a calendar gap. Downloaded CSVs contain only synthetic analytics. No publication or volume-use clearance is implied for any underlying research.
