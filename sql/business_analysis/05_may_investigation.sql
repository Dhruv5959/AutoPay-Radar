-- Q12 | How broad and dispersed was the May approval shift?
-- Stakeholder | Reporting assurance
-- Input | v_balanced_cohort
-- Eligibility | April and May 2025 balanced pairs
-- Method | Compute paired differences, ordered median, population SD and component offsets.
-- Limit | Descriptive only. Independently check comparability of definitions.
WITH changes AS (
    SELECT a.bank_id, a.approval_rate AS april, b.approval_rate AS may_rate,
           ROUND((b.approval_rate - a.approval_rate) * 100, 10) AS delta_pp,
           (b.bd_rate - a.bd_rate) * 100 AS bd_pp, (b.td_rate - a.td_rate) * 100 AS td_pp
    FROM v_balanced_cohort AS a
    JOIN v_balanced_cohort AS b ON a.bank_id = b.bank_id
    WHERE a.reporting_month = '2025-04-01' AND b.reporting_month = '2025-05-01'
), ordered AS (
    SELECT changes.*, ROW_NUMBER() OVER (ORDER BY delta_pp, bank_id) AS pos,
           COUNT(*) OVER () AS n FROM changes
)
SELECT COUNT(*) AS pairs, AVG(april) AS april_mean, AVG(may_rate) AS may_mean,
       AVG(delta_pp) AS mean_pp, MIN(delta_pp) AS min_pp, MAX(delta_pp) AS max_pp,
       STDDEV_POP(delta_pp) AS sd_pp, SUM(delta_pp > 0) AS increases,
       AVG(IF(pos IN (FLOOR((n+1)/2), FLOOR((n+2)/2)), delta_pp, NULL)) AS median_pp,
       AVG(bd_pp) AS mean_bd_pp, AVG(td_pp) AS mean_td_pp,
       SUM(bd_pp < 0) AS bd_down, SUM(td_pp < 0) AS td_down
FROM ordered;

-- Q13 | Are identical changes concentrated at published precision?
-- Stakeholder | Source review
-- Input | v_balanced_cohort
-- Eligibility | April and May 2025 paired cohort
-- Method | Count changes at 0.01 pp and compute shares by distinct change.
-- Limit | Rounding can create matches and repetition is not proof of error.
WITH changes AS (
    SELECT a.bank_id, a.approval_rate AS april, b.approval_rate AS may_rate,
           ROUND((b.approval_rate - a.approval_rate) * 100, 10) AS delta_pp,
           (b.bd_rate - a.bd_rate) * 100 AS bd_pp, (b.td_rate - a.td_rate) * 100 AS td_pp
    FROM v_balanced_cohort AS a
    JOIN v_balanced_cohort AS b ON a.bank_id = b.bank_id
    WHERE a.reporting_month = '2025-04-01' AND b.reporting_month = '2025-05-01'
)
SELECT ROUND(delta_pp, 2) AS change_pp, COUNT(*) AS banks,
       1e0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0) AS pair_share
FROM changes GROUP BY ROUND(delta_pp, 2) ORDER BY change_pp;

-- Q14 | Can higher approval be checked against subsequent eligible periods?
-- Stakeholder | Reporting assurance
-- Input | v_balanced_cohort, v_rate_eligible
-- Eligibility | May cohort baseline and subsequent eligible matches
-- Method | Left join future months and count April-baseline banks above April afterwards.
-- Limit | A null follow-up date means persistence cannot be tested.
SELECT f.reporting_month AS follow_up, COUNT(f.bank_id) AS matched_banks,
       SUM(f.approval_rate > a.approval_rate) AS above_april
FROM v_balanced_cohort AS a
JOIN v_balanced_cohort AS b ON a.bank_id = b.bank_id AND b.reporting_month = '2025-05-01'
LEFT JOIN v_rate_eligible AS f ON f.bank_id = b.bank_id AND f.reporting_month > b.reporting_month
WHERE a.reporting_month = '2025-04-01'
GROUP BY f.reporting_month ORDER BY follow_up;
