-- Q15 | Which banks combine high approval with less observed variation?
-- Stakeholder | Benchmarking
-- Input | v_balanced_cohort
-- Eligibility | Five distinct consecutive verified months required
-- Method | Rank population SD and mean minus one SD. Compare raw and adjusted ranks.
-- Limit | One SD penalty is a sensitivity choice. Shared May movement affects dispersion.
WITH scores AS (
    SELECT bank_id, bank_name, MIN(reporting_month) AS start_month, MAX(reporting_month) AS end_month,
           COUNT(*) AS observations, AVG(approval_rate) AS mean_approval,
           STDDEV_POP(approval_rate) AS sd_approval,
           MAX(approval_rate) - MIN(approval_rate) AS approval_range,
           AVG(approval_rate) - STDDEV_POP(approval_rate) AS adjusted_score
    FROM v_balanced_cohort GROUP BY bank_id, bank_name
    HAVING COUNT(DISTINCT reporting_month) = 5 AND COUNT(*) = 5
       AND TIMESTAMPDIFF(MONTH, MIN(reporting_month), MAX(reporting_month)) = 4
)
SELECT scores.*, RANK() OVER (ORDER BY sd_approval) AS stability_rank,
       RANK() OVER (ORDER BY mean_approval DESC) AS mean_rank,
       RANK() OVER (ORDER BY adjusted_score DESC) AS adjusted_rank
FROM scores ORDER BY stability_rank, bank_id;
