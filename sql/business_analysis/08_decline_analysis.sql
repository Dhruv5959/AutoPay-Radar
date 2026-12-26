-- Q17 | How is each bank’s reported decline rate split?
-- Stakeholder | Operations review
-- Input | v_rate_eligible_05d
-- Eligibility | Eligible bank-months
-- Method | Divide each component by total declines. Flag TD above the inclusive monthly mean.
-- Limit | The mean is a screening reference. Decline types do not identify causes.
SELECT reporting_month, bank_id, bank_name, bd_rate, td_rate,
       bd_rate / NULLIF(bd_rate + td_rate, 0) AS bd_share,
       td_rate / NULLIF(bd_rate + td_rate, 0) AS td_share,
       COUNT(*) OVER w AS banks, AVG(td_rate) OVER w AS mean_td,
       (td_rate > AVG(td_rate) OVER w) AS above_mean_td
FROM v_rate_eligible_05d WINDOW w AS (PARTITION BY reporting_month)
ORDER BY reporting_month, td_rate DESC, bank_id;

-- Q18 | How does the average decline mix move within the panel?
-- Stakeholder | Decline monitoring
-- Input | v_balanced_cohort_05d
-- Eligibility | Complete cohort, nonzero declines for shares
-- Method | Average bank-level decline shares. Subtract preceding month only for adjacent dates.
-- Limit | Equal bank weights. These shares have a different denominator from TD rates.
WITH mix AS (
    SELECT reporting_month, COUNT(NULLIF(bd_rate + td_rate, 0)) AS contributing,
           AVG(bd_rate / NULLIF(bd_rate + td_rate, 0)) AS bd_share,
           AVG(td_rate / NULLIF(bd_rate + td_rate, 0)) AS td_share
    FROM v_balanced_cohort_05d GROUP BY reporting_month
)
SELECT mix.*, IF(TIMESTAMPDIFF(MONTH, LAG(reporting_month) OVER w, reporting_month) = 1,
                 100 * (td_share - LAG(td_share) OVER w), NULL) AS td_mix_change_pp
FROM mix WINDOW w AS (ORDER BY reporting_month) ORDER BY reporting_month;

-- Q19 | How closely do approval and decline rates co-vary each month?
-- Stakeholder | Methods review
-- Input | v_balanced_cohort_05d
-- Eligibility | Matched monthly panel with nonzero standard deviations
-- Method | Compute population covariance from moments divided by population deviations.
-- Limit | The triplet sums to about one. Correlations reflect this identity and cannot explain causes.
SELECT reporting_month, COUNT(*) AS banks,
       (AVG(approval_rate * bd_rate) - AVG(approval_rate) * AVG(bd_rate)) /
           NULLIF(STDDEV_POP(approval_rate) * STDDEV_POP(bd_rate), 0) AS corr_bd,
       (AVG(approval_rate * td_rate) - AVG(approval_rate) * AVG(td_rate)) /
           NULLIF(STDDEV_POP(approval_rate) * STDDEV_POP(td_rate), 0) AS corr_td
FROM v_balanced_cohort_05d GROUP BY reporting_month ORDER BY reporting_month;
