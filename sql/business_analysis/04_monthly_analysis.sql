-- Q10 | Which matched banks changed most from the preceding month?
-- Stakeholder | Portfolio operations
-- Input | v_rate_eligible_05d
-- Eligibility | Pairs exactly one calendar month apart
-- Method | Self join by bank and adjacent dates. Rank changes to ten pp decimals, positive and negative separately.
-- Limit | Relative changes use the previous rate and are undefined at zero.
WITH pairs AS (
    SELECT a.bank_id, a.bank_name, a.reporting_month AS prior_month, b.reporting_month,
           a.approval_rate AS prior_approval, b.approval_rate, a.bd_rate AS prior_bd,
           b.bd_rate, a.td_rate AS prior_td, b.td_rate, b.in_balanced_cohort,
           ROUND(100 * (b.approval_rate - a.approval_rate), 10) AS approval_pp,
           100 * (b.bd_rate - a.bd_rate) AS bd_pp, 100 * (b.td_rate - a.td_rate) AS td_pp
    FROM v_rate_eligible_05d AS a
    JOIN v_rate_eligible_05d AS b ON a.bank_id = b.bank_id
      AND b.reporting_month = DATE_ADD(a.reporting_month, INTERVAL 1 MONTH)
)
SELECT pairs.*, COUNT(*) OVER (PARTITION BY reporting_month) AS matched_banks,
       (approval_rate - prior_approval) / NULLIF(prior_approval, 0) AS relative_approval,
       (bd_rate - prior_bd) / NULLIF(prior_bd, 0) AS relative_bd,
       (td_rate - prior_td) / NULLIF(prior_td, 0) AS relative_td,
       IF(approval_pp > 0, RANK() OVER (PARTITION BY reporting_month ORDER BY approval_pp DESC), NULL)
           AS improvement_rank,
       IF(approval_pp < 0, RANK() OVER (PARTITION BY reporting_month ORDER BY approval_pp), NULL)
           AS deterioration_rank
FROM pairs ORDER BY reporting_month, approval_pp DESC, bank_id;

-- Q11 | Which banks moved in one direction twice in succession?
-- Stakeholder | Monitoring
-- Input | v_rate_eligible_05d
-- Eligibility | Three consecutive eligible observations
-- Method | Compare strict approval changes across both adjacent intervals.
-- Limit | Overlapping windows are dependent and do not predict future rates.
WITH history AS (
    SELECT bank_id, bank_name, reporting_month, approval_rate,
           LAG(reporting_month, 2) OVER w AS first_month,
           LAG(approval_rate, 2) OVER w AS first_rate, LAG(approval_rate) OVER w AS middle_rate
    FROM v_rate_eligible_05d WINDOW w AS (PARTITION BY bank_id ORDER BY reporting_month)
)
SELECT history.*, CASE WHEN first_rate < middle_rate AND middle_rate < approval_rate THEN 'up'
                       WHEN first_rate > middle_rate AND middle_rate > approval_rate THEN 'down'
                       ELSE 'mixed_or_flat' END AS direction
FROM history
WHERE reporting_month = DATE_ADD(first_month, INTERVAL 2 MONTH)
ORDER BY reporting_month, bank_id;
