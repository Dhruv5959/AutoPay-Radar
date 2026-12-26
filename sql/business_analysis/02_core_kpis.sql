-- Q07 | How do the monthly outcome distributions compare?
-- Stakeholder | Performance management
-- Input | v_rate_eligible_05d
-- Eligibility | One eligible bank per month
-- Method | Average equal-bank rates and take the middle one or two ordered observations.
-- Limit | Monthly membership varies. Rates are fractions.
WITH ordered AS (
    SELECT reporting_month, approval_rate, bd_rate, td_rate,
           ROW_NUMBER() OVER (PARTITION BY reporting_month ORDER BY approval_rate, bank_id) AS pos,
           COUNT(*) OVER (PARTITION BY reporting_month) AS n
    FROM v_rate_eligible_05d
)
SELECT reporting_month, COUNT(*) AS banks, AVG(approval_rate) AS mean_approval,
       AVG(CASE WHEN pos IN (FLOOR((n+1)/2), FLOOR((n+2)/2)) THEN approval_rate END)
           AS median_approval,
       MIN(approval_rate) AS min_approval, MAX(approval_rate) AS max_approval,
       AVG(bd_rate) AS mean_bd, AVG(td_rate) AS mean_td
FROM ordered GROUP BY reporting_month ORDER BY reporting_month;

-- Q08 | Do outcome components reconcile to 100 percent?
-- Stakeholder | Controls
-- Input | v_rate_eligible_05d
-- Eligibility | Only eligible triplets
-- Method | Check absolute error against 0.02 percentage points with a floating-point guard.
-- Limit | Passing sums cannot confirm reporting definitions.
WITH errors AS (
    SELECT reporting_month, ABS(approval_rate + bd_rate + td_rate - 1) * 100 AS error_pp
    FROM v_rate_eligible_05d
)
SELECT reporting_month, COUNT(*) AS observations, MAX(error_pp) AS max_error_pp,
       SUM(error_pp > 0.0200000001) AS failures
FROM errors GROUP BY reporting_month ORDER BY reporting_month;
