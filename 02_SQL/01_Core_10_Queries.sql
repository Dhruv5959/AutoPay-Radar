-- MySQL 8 | Select the authorised autopay_radar schema. Read-only queries.
-- Rates ending in _pct use percentages. Changes ending in _pp use percentage points.

-- ==================================================
-- Q1. How much of the collected data qualifies for rate analysis?
-- ==================================================

-- Purpose:
-- Count eligible records against the entire active inventory.

-- Business use:
-- Check reliability before reporting rates.

SELECT COUNT(*) AS active_rows,
       SUM(is_rate_eligible) AS eligible_rows,
       SUM(CASE WHEN validation_status = 'provisional' THEN 1 ELSE 0 END) AS provisional_rows,
       SUM(CASE WHEN validation_status = 'quarantined' THEN 1 ELSE 0 END) AS quarantined_rows,
       100e0 * SUM(is_rate_eligible) / NULLIF(COUNT(*), 0) AS coverage_pct
FROM v_master_06e;

-- Interpretation:
-- Coverage measures analytical suitability, independent of volume and reuse permissions.

-- ==================================================
-- Q2. Which collected months have the weakest analytical coverage?
-- ==================================================

-- Purpose:
-- Rank reporting slots by their eligible share.

-- Business use:
-- Prioritise source reviews.

WITH coverage AS (
    SELECT filename_month, active_rows, rate_eligible_rows, provisional_rows, quarantined_rows,
           100e0 * rate_eligible_rows / NULLIF(active_rows, 0) AS coverage_pct
    FROM v_monthly_coverage_06e
    WHERE active_rows > 0
)
SELECT filename_month, active_rows, rate_eligible_rows, provisional_rows, quarantined_rows,
       coverage_pct, DENSE_RANK() OVER (ORDER BY coverage_pct) AS review_rank
FROM coverage
ORDER BY review_rank, filename_month;

-- Interpretation:
-- A low share describes limited evidence, not poor approval.

-- ==================================================
-- Q3. What are the overall and monthly approval, business and technical decline rates?
-- ==================================================

-- Purpose:
-- Calculate unweighted rates across eligible observations and by month.

-- Business use:
-- Check the monthly pattern against the full period.

WITH monthly AS (
    SELECT DATE_FORMAT(reporting_month, '%Y-%m') AS period_label,
           AVG(approval_rate) AS approval, AVG(bd_rate) AS bd, AVG(td_rate) AS td
    FROM v_rate_eligible_06e
    GROUP BY DATE_FORMAT(reporting_month, '%Y-%m')
)
SELECT 'Overall' AS period_label, COUNT(*) AS observations,
       100 * AVG(approval_rate) AS approval_pct,
       100 * AVG(bd_rate) AS business_pct,
       100 * AVG(td_rate) AS technical_pct
FROM v_rate_eligible_06e
UNION ALL
SELECT c.filename_month, c.rate_eligible_rows, 100 * m.approval, 100 * m.bd, 100 * m.td
FROM v_monthly_coverage_06e AS c
LEFT JOIN monthly AS m ON m.period_label = c.filename_month
WHERE c.active_rows > 0
ORDER BY period_label;

-- Interpretation:
-- The overall result weights each bank-month equally. Monthly bank counts vary.

-- ==================================================
-- Q4. Which comparable banks have the highest average approval?
-- ==================================================

-- Purpose:
-- Rank complete-panel banks using their unrounded mean rates.

-- Business use:
-- Compare banks over identical dates.

WITH bank_means AS (
    SELECT bank_id, bank_name, COUNT(DISTINCT reporting_month) AS months,
           AVG(approval_rate) AS mean_rate
    FROM v_balanced_cohort_06e
    GROUP BY bank_id, bank_name
)
SELECT bank_id, bank_name, months, 100 * mean_rate AS approval_pct,
       RANK() OVER (ORDER BY mean_rate DESC) AS approval_rank
FROM bank_means
ORDER BY approval_rank, bank_id;

-- Interpretation:
-- Ties share a rank and leave a gap in the next position.

-- ==================================================
-- Q5. Does changing bank participation affect observed monthly approval?
-- ==================================================

-- Purpose:
-- Compare changes in reporting lists with changes for the same banks.

-- Business use:
-- Check whether changing participation alters the comparison.

WITH monthly AS (
    SELECT c.filename_month, AVG(e.approval_rate) AS mean_rate
    FROM v_monthly_coverage_06e AS c
    LEFT JOIN v_rate_eligible_06e AS e ON e.filename_month = c.filename_month
    WHERE c.active_rows > 0
    GROUP BY c.filename_month
), previous AS (
    SELECT filename_month, mean_rate,
           LAG(mean_rate) OVER (ORDER BY filename_month) AS prior_rate,
           LAG(CAST(CONCAT(filename_month, '-01') AS DATE)) OVER (ORDER BY filename_month) AS prior_month
    FROM monthly
), matched AS (
    SELECT b.filename_month, COUNT(*) AS matched_banks,
           AVG(b.approval_rate - a.approval_rate) AS mean_change
    FROM v_rate_eligible_06e AS a
    JOIN v_rate_eligible_06e AS b
      ON a.bank_id = b.bank_id
     AND b.reporting_month = DATE_ADD(a.reporting_month, INTERVAL 1 MONTH)
    GROUP BY b.filename_month
)
SELECT p.filename_month,
       CASE WHEN DATE_ADD(p.prior_month, INTERVAL 1 MONTH) = CONCAT(p.filename_month, '-01')
            THEN 100 * (p.mean_rate - p.prior_rate) END AS reporting_change_pp,
       m.matched_banks, 100 * m.mean_change AS matched_change_pp
FROM previous AS p
LEFT JOIN matched AS m ON p.filename_month = m.filename_month
ORDER BY p.filename_month;

-- Interpretation:
-- Both changes use adjacent months. A difference does not establish cause.

-- ==================================================
-- Q6. How many matched banks saw approval rise, fall or stay unchanged?
-- ==================================================

-- Purpose:
-- Classify each matched pair using its unrounded approval rates.

-- Business use:
-- Assess how widespread a monthly movement was.

SELECT a.reporting_month AS prior_month, b.reporting_month AS current_month,
       COUNT(*) AS matched_banks,
       SUM(CASE WHEN b.approval_rate > a.approval_rate THEN 1 ELSE 0 END) AS increased,
       SUM(CASE WHEN b.approval_rate < a.approval_rate THEN 1 ELSE 0 END) AS decreased,
       SUM(CASE WHEN b.approval_rate = a.approval_rate THEN 1 ELSE 0 END) AS unchanged
FROM v_rate_eligible_06e AS a
JOIN v_rate_eligible_06e AS b
  ON b.bank_id = a.bank_id
 AND b.reporting_month = DATE_ADD(a.reporting_month, INTERVAL 1 MONTH)
GROUP BY a.reporting_month, b.reporting_month
ORDER BY current_month;

-- Interpretation:
-- The three direction counts add up to the matched bank count.

-- ==================================================
-- Q7. Did approval improve across the original 39 comparable banks in May 2025?
-- ==================================================

-- Purpose:
-- Compare April and May within the original January to May panel.

-- Business use:
-- Identify broad movements for reporting review.

SELECT COUNT(*) AS matched_banks,
       SUM(CASE WHEN m.approval_rate > a.approval_rate THEN 1 ELSE 0 END) AS increased,
       100 * AVG(a.approval_rate) AS april_pct,
       100 * AVG(m.approval_rate) AS may_pct,
       100 * AVG(m.approval_rate - a.approval_rate) AS change_pp
FROM v_historical_06e AS a
JOIN v_historical_06e AS m ON m.bank_id = a.bank_id
WHERE a.reporting_month = '2025-04-01' AND m.reporting_month = '2025-05-01';

-- Interpretation:
-- A common change warrants investigation. Its cause is unverified.

-- ==================================================
-- Q8. Which banks combine relatively high approval with consistent performance?
-- ==================================================

-- Purpose:
-- Compare approval and population volatility with mean peer benchmarks.

-- Business use:
-- Identify stable performance with adequate approval.

WITH profiles AS (
    SELECT bank_id, bank_name, COUNT(DISTINCT reporting_month) AS months,
           AVG(approval_rate) AS mean_rate, STDDEV_POP(approval_rate) AS sd
    FROM v_balanced_cohort_06e
    GROUP BY bank_id, bank_name
    HAVING COUNT(DISTINCT reporting_month) >= 2
), peers AS (
    SELECT AVG(mean_rate) AS peer_rate, AVG(sd) AS peer_sd
    FROM profiles
)
SELECT p.bank_id, p.bank_name, p.months, 100 * p.mean_rate AS approval_pct,
       100 * p.sd AS volatility_pp, 100 * b.peer_rate AS peer_approval_pct,
       100 * b.peer_sd AS peer_volatility_pp
FROM profiles AS p
CROSS JOIN peers AS b
WHERE p.mean_rate >= b.peer_rate AND p.sd <= b.peer_sd
ORDER BY p.mean_rate DESC, p.bank_id;

-- Interpretation:
-- Low volatility alone cannot establish strong performance.

-- ==================================================
-- Q9. Which decline category contributes most to matched approval deterioration?
-- ==================================================

-- Purpose:
-- Decompose net approval falls using the same banks at both endpoints.

-- Business use:
-- Identify which decline category warrants closer investigation.

WITH pairs AS (
    SELECT curr.reporting_month, prev.reporting_month AS previous_month,
           curr.bank_id,
           prev.approval_rate AS prev_approval, curr.approval_rate AS approval,
           prev.bd_rate AS prev_bd, curr.bd_rate AS bd,
           prev.td_rate AS prev_td, curr.td_rate AS td,
           prev.approval_rate - curr.approval_rate AS loss
    FROM v_rate_eligible_06e AS curr
    JOIN v_rate_eligible_06e AS prev
      ON curr.bank_id = prev.bank_id
     AND curr.reporting_month = DATE_ADD(prev.reporting_month, INTERVAL 1 MONTH)
    WHERE prev.reporting_month >= '2025-01-01'
      AND curr.reporting_month <= '2026-11-01'
),

ordered_pairs AS (
    SELECT reporting_month, previous_month, bank_id, prev_approval, approval,
           prev_bd, bd, prev_td, td, loss,
           ROW_NUMBER() OVER (PARTITION BY reporting_month ORDER BY loss DESC, bank_id) AS position_by_loss
    FROM pairs
),

monthly AS (
    SELECT reporting_month, previous_month, COUNT(*) AS matched_banks,
           100e0 * AVG(prev_approval) AS previous_approval_pct,
           100e0 * AVG(approval) AS current_approval_pct,
           100e0 * AVG(loss) AS loss_pp,
           100e0 * AVG(prev_bd) AS previous_bd_pct,
           100e0 * AVG(bd) AS current_bd_pct,
           100e0 * AVG(bd - prev_bd) AS bd_change_pp,
           100e0 * AVG(prev_td) AS previous_td_pct,
           100e0 * AVG(td) AS current_td_pct,
           100e0 * AVG(td - prev_td) AS td_change_pp,
           SUM(CASE WHEN loss > 0 THEN 1 ELSE 0 END) AS deteriorating,
           SUM(CASE WHEN loss < 0 THEN 1 ELSE 0 END) AS improving,
           SUM(CASE WHEN loss = 0 THEN 1 ELSE 0 END) AS unchanged,
           SUM(CASE WHEN loss > 0 THEN loss ELSE 0 END) AS gross_falls,
           SUM(CASE WHEN loss > 0 AND position_by_loss <= 3 THEN loss ELSE 0 END) AS top_three_falls
    FROM ordered_pairs
    GROUP BY reporting_month, previous_month
    HAVING loss_pp > 1e-10
)

SELECT reporting_month, previous_month, matched_banks,
       previous_approval_pct, current_approval_pct, -loss_pp AS approval_change_pp,
       previous_bd_pct, current_bd_pct, bd_change_pp,
       previous_td_pct, current_td_pct, td_change_pp,
       100e0 * bd_change_pp / NULLIF(loss_pp, 0) AS bd_contribution_pct,
       100e0 * td_change_pp / NULLIF(loss_pp, 0) AS td_contribution_pct,
       loss_pp - bd_change_pp - td_change_pp AS residual_pp,
       CASE WHEN GREATEST(bd_change_pp, td_change_pp) <= 0 THEN 'Neither increased'
            WHEN ABS(bd_change_pp - td_change_pp) <= 1e-10 THEN 'Tie'
            WHEN bd_change_pp > td_change_pp THEN 'Business'
            ELSE 'Technical' END AS primary_category,
       deteriorating, improving, unchanged,
       100e0 * deteriorating / NULLIF(matched_banks, 0) AS deteriorating_pct,
       100e0 * top_three_falls / NULLIF(gross_falls, 0) AS top_three_gross_falls_pct
FROM monthly
ORDER BY reporting_month;

-- Interpretation:
-- Signed contributions may offset. Check the residual before using ratios on small losses.

-- ==================================================
-- Q9b. Which banks contributed most to each monthly fall?
-- ==================================================

-- Purpose:
-- Rank matched changes and divide each signed loss by the matched count.

-- Business use:
-- Distinguish broad changes from a small group of large falls.

WITH bank_changes AS (
    SELECT curr.reporting_month, prev.reporting_month AS previous_month,
           curr.bank_id, curr.bank_name,
           100e0 * prev.approval_rate AS previous_approval_pct,
           100e0 * curr.approval_rate AS current_approval_pct,
           100e0 * (curr.approval_rate - prev.approval_rate) AS approval_change_pp,
           100e0 * (curr.bd_rate - prev.bd_rate) AS bd_change_pp,
           100e0 * (curr.td_rate - prev.td_rate) AS td_change_pp
    FROM v_rate_eligible_06e AS curr
    JOIN v_rate_eligible_06e AS prev
      ON curr.bank_id = prev.bank_id
     AND curr.reporting_month = DATE_ADD(prev.reporting_month, INTERVAL 1 MONTH)
    WHERE prev.reporting_month >= '2025-01-01'
      AND curr.reporting_month <= '2026-11-01'
),

ranked AS (
    SELECT reporting_month, previous_month, bank_id, bank_name, previous_approval_pct,
           current_approval_pct, approval_change_pp, bd_change_pp, td_change_pp,
           COUNT(*) OVER (PARTITION BY reporting_month) AS matched_banks,
           AVG(approval_change_pp) OVER (PARTITION BY reporting_month) AS mean_change_pp,

           RANK() OVER (PARTITION BY reporting_month ORDER BY ROUND(approval_change_pp, 10)) AS loss_rank
    FROM bank_changes
)

SELECT reporting_month, previous_month, bank_id, bank_name, matched_banks,
       previous_approval_pct, current_approval_pct, approval_change_pp,
       bd_change_pp, td_change_pp,
       -approval_change_pp / NULLIF(matched_banks, 0) AS contribution_to_loss_pp,
       CASE WHEN approval_change_pp < 0 THEN loss_rank END AS deterioration_rank
FROM ranked
WHERE mean_change_pp < -1e-10
ORDER BY reporting_month, approval_change_pp, bank_id;

-- Interpretation:
-- Improvements offset losses. Equal falls share a rank.

-- ==================================================
-- Q10. Did the May 2025 approval improvement persist over time?
-- ==================================================

-- Purpose:
-- Compare each observable bank with its own April and May baselines.

-- Business use:
-- Check whether missing banks change the conclusion.

WITH checkpoints AS (
    SELECT DATE '2025-04-01' AS checkpoint
    UNION ALL SELECT DATE '2025-05-01'
    UNION ALL SELECT DATE '2025-06-01'
    UNION ALL SELECT DATE '2025-08-01'
    UNION ALL SELECT DATE '2025-11-01'
    UNION ALL SELECT DATE '2026-05-01'
    UNION ALL SELECT DATE '2026-11-01'
),
original_banks AS (
    SELECT bank_id,
           MAX(CASE WHEN reporting_month = '2025-04-01' THEN approval_rate END) AS april,
           MAX(CASE WHEN reporting_month = '2025-05-01' THEN approval_rate END) AS may_rate
    FROM v_historical_06e
    GROUP BY bank_id
),

history AS (
    SELECT o.bank_id, o.april, o.may_rate, c.checkpoint, e.approval_rate AS current_rate,
           COUNT(e.approval_rate) OVER (PARTITION BY o.bank_id) AS observed_dates
    FROM original_banks AS o
    CROSS JOIN checkpoints AS c
    LEFT JOIN v_rate_eligible_06e AS e
      ON e.bank_id = o.bank_id AND e.reporting_month = c.checkpoint
),
panels AS (
    SELECT 'Observed' AS population, h.bank_id, h.april, h.may_rate, h.checkpoint, h.current_rate, h.observed_dates FROM history AS h
    UNION ALL
    SELECT 'Complete', h.bank_id, h.april, h.may_rate, h.checkpoint, h.current_rate, h.observed_dates FROM history AS h
    WHERE observed_dates = (SELECT COUNT(*) FROM checkpoints)
),

summary AS (
    SELECT population, checkpoint,
           (SELECT COUNT(*) FROM original_banks) AS original_count,
           COUNT(*) AS panel_banks, COUNT(current_rate) AS observable_banks,
           100e0 * AVG(current_rate) AS approval_pct,
           100e0 * AVG(CASE WHEN current_rate IS NOT NULL THEN april END) AS comparable_april_pct,
           100e0 * AVG(CASE WHEN current_rate IS NOT NULL THEN may_rate END) AS comparable_may_pct,
           100e0 * AVG(current_rate - april) AS vs_april_pp,
           100e0 * AVG(current_rate - may_rate) AS vs_may_pp,
           SUM(CASE WHEN current_rate > april THEN 1 ELSE 0 END) AS above_april,
           SUM(CASE WHEN current_rate > may_rate THEN 1 ELSE 0 END) AS above_may,
           SUM(CASE WHEN current_rate <= april THEN 1 ELSE 0 END) AS at_or_below_april,
           SUM(CASE WHEN current_rate >= may_rate THEN 1 ELSE 0 END) AS at_or_above_may,
           SUM(CASE WHEN current_rate > april AND current_rate < may_rate THEN 1 ELSE 0 END) AS between_april_may
    FROM panels
    GROUP BY population, checkpoint
)

SELECT population, checkpoint, original_count AS original_banks, panel_banks,
       original_count - panel_banks AS outside_panel, observable_banks,
       panel_banks - observable_banks AS unavailable_banks,
       approval_pct, comparable_april_pct, comparable_may_pct, vs_april_pp, vs_may_pp,
       above_april, above_may, at_or_below_april,
       100e0 * above_april / NULLIF(observable_banks, 0) AS retaining_pct,
       CASE WHEN comparable_may_pct > comparable_april_pct
            THEN 100e0 * vs_april_pp / NULLIF(comparable_may_pct - comparable_april_pct, 0)
       END AS original_gain_remaining_pct,
       CASE WHEN observable_banks = 0 OR comparable_may_pct <= comparable_april_pct
                 THEN 'Insufficient evidence'
            WHEN checkpoint = '2025-04-01' THEN 'Baseline'
            WHEN vs_may_pp >= -1e-10 THEN 'Retained'
            WHEN vs_april_pp > 1e-10 THEN 'Partially retained'
            ELSE 'Reversed' END AS classification,
       at_or_above_may, between_april_may
FROM summary
ORDER BY population DESC, checkpoint;

-- Interpretation:
-- Compare observed and complete panels. Checkpoints cannot establish uninterrupted gains.
