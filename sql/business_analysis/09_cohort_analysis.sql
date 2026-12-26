-- Q20 | How sensitive are monthly approval levels to panel selection?
-- Stakeholder | Executive analytics
-- Input | v_rate_eligible_05d
-- Eligibility | All eligible banks vs balanced subset
-- Method | Compare equal-bank approval means within the same month.
-- Limit | All eligible banks include panel members. Gaps are descriptive.
SELECT reporting_month, COUNT(*) AS banks, SUM(in_balanced_cohort) AS cohort_banks,
       AVG(approval_rate) AS all_mean, AVG(IF(in_balanced_cohort, approval_rate, NULL)) AS cohort_mean,
       AVG(IF(in_balanced_cohort, bd_rate, NULL)) AS cohort_bd,
       AVG(IF(in_balanced_cohort, td_rate, NULL)) AS cohort_td,
       100 * (AVG(approval_rate) - AVG(IF(in_balanced_cohort, approval_rate, NULL))) AS gap_pp
FROM v_rate_eligible_05d GROUP BY reporting_month ORDER BY reporting_month;

-- Q21 | Does membership turnover change the apparent monthly movement?
-- Stakeholder | Performance review
-- Input | v_rate_eligible_05d
-- Eligibility | Adjacent eligible months, matched intersection and fixed cohort
-- Method | Compare changes for all, matched and balanced banks. Subtract matched counts to quantify entries and exits.
-- Limit | Differences indicate sensitivity to selection. They cannot value missing banks.
WITH monthly AS (
    SELECT reporting_month, AVG(approval_rate) AS mean_rate, COUNT(*) AS banks
    FROM v_rate_eligible_05d GROUP BY reporting_month
), pairs AS (
    SELECT b.reporting_month, COUNT(*) AS matched_banks,
           AVG(a.approval_rate) AS prior_matched, AVG(b.approval_rate) AS current_matched,
           100 * AVG(b.approval_rate - a.approval_rate) AS matched_pp,
           100 * AVG(IF(b.in_balanced_cohort, b.approval_rate - a.approval_rate, NULL)) AS balanced_pp
    FROM v_rate_eligible_05d AS a JOIN v_rate_eligible_05d AS b ON b.bank_id = a.bank_id
      AND b.reporting_month = DATE_ADD(a.reporting_month, INTERVAL 1 MONTH)
    GROUP BY b.reporting_month
)
SELECT p.*, a.banks - p.matched_banks AS exits, b.banks - p.matched_banks AS entries,
       100 * (b.mean_rate - a.mean_rate) AS changing_pp,
       100 * (b.mean_rate - a.mean_rate) - p.matched_pp AS selection_gap_pp
FROM pairs AS p JOIN monthly AS b ON p.reporting_month = b.reporting_month
JOIN monthly AS a ON b.reporting_month = DATE_ADD(a.reporting_month, INTERVAL 1 MONTH)
ORDER BY p.reporting_month;
