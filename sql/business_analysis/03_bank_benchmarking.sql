-- Q09 | Who leads or trails approval and has high declines each month?
-- Stakeholder | Bank benchmarking
-- Input | v_rate_eligible_05d
-- Eligibility | All eligible banks within each month
-- Method | Rank approval both ways and declines descending. Compare with peers excluding self and inclusive cohort mean.
-- Limit | Ranks preserve ties. One observation per ranked bank. Peer sets vary.
WITH metrics AS (
    SELECT reporting_month, bank_id, bank_name, approval_rate, bd_rate, td_rate,
           COUNT(*) OVER w AS banks,
           (SUM(approval_rate) OVER w - approval_rate) / NULLIF(COUNT(*) OVER w - 1, 0) AS peer_mean,
           AVG(IF(in_balanced_cohort, approval_rate, NULL)) OVER w AS balanced_mean
    FROM v_rate_eligible_05d
    WINDOW w AS (PARTITION BY reporting_month)
)
SELECT metrics.*,
       RANK() OVER (PARTITION BY reporting_month ORDER BY approval_rate DESC) AS approval_rank,
       RANK() OVER (PARTITION BY reporting_month ORDER BY approval_rate) AS low_approval_rank,
       DENSE_RANK() OVER (PARTITION BY reporting_month ORDER BY td_rate DESC) AS td_rank,
       DENSE_RANK() OVER (PARTITION BY reporting_month ORDER BY bd_rate DESC) AS bd_rank,
       100 * (approval_rate - peer_mean) AS peer_gap_pp,
       100 * (approval_rate - balanced_mean) AS cohort_gap_pp
FROM metrics ORDER BY reporting_month, approval_rank, bank_id;
