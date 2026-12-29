-- AutoPay Radar | 06E | Private learning copy | MySQL 8
-- Select autopay_radar as the default schema in Workbench. Run one statement at a time.
-- Each eligible row is one bank in one month. There is no weighting by volume.
-- Rates in the views are fractions. Output names ending in _pct use 0 to 100.
-- MySQL 100e0 means 100 in floating point to avoid premature decimal rounding.
-- A change from 20% to 22% is +2 percentage points (pp). Keep full precision for
-- comparisons and round only the displayed results. NULL means unavailable.
-- Examples below describe the local 06E snapshot. None are query inputs.

-- Q1. How much of the collected data qualifies for rate analysis?
-- Why: establish the denominator before quoting an approval rate.
-- Input: v_master_06e (is_rate_eligible, validation_status), one row per active slot.
-- COUNT includes every status. SUM counts 1 flags. NULLIF protects an empty denominator.
-- Output: one row of counts and coverage. 1,045 of 1,150 qualify (90.87%).
-- The other 101 provisional and 4 quarantined records stay in the denominator.
-- Limit: eligibility for rates grants neither volume weighting nor permission to publish.
-- Interview: What would happen to coverage if you first filtered to eligible rows?
SELECT COUNT(*) AS active_rows,
       SUM(is_rate_eligible) AS eligible_rows,
       SUM(CASE WHEN validation_status = 'provisional' THEN 1 ELSE 0 END) AS provisional_rows,
       SUM(CASE WHEN validation_status = 'quarantined' THEN 1 ELSE 0 END) AS quarantined_rows,
       100e0 * SUM(is_rate_eligible) / NULLIF(COUNT(*), 0) AS coverage_pct
FROM v_master_06e;

-- Q2. Which collected months have the weakest analytical coverage?
-- Why: find the files most in need of source review.
-- Input: v_monthly_coverage_06e (filename_month, active_rows, rate_eligible_rows,
-- provisional_rows, quarantined_rows). WHERE keeps collected months only.
-- A CTE names an intermediate result. DENSE_RANK gives equal shares the same rank.
-- Output: 23 months ordered weakest first. All 23 have eligible observations.
-- Limit: a file's label identifies its slot. Zero coverage says nothing about approval.
-- Interview: Why use filename_month here instead of reporting_month?
WITH coverage AS (
    SELECT filename_month, active_rows, rate_eligible_rows, provisional_rows, quarantined_rows,
           100e0 * rate_eligible_rows / active_rows AS coverage_pct
    FROM v_monthly_coverage_06e
    WHERE active_rows > 0
)
SELECT coverage.*, DENSE_RANK() OVER (ORDER BY coverage_pct) AS review_rank
FROM coverage
ORDER BY review_rank, filename_month;

-- Q3. What are the overall and monthly approval, business and technical decline rates?
-- Why: separate a release-wide baseline from the changing monthly pattern.
-- Inputs: v_rate_eligible_06e (reporting_month, approval_rate, bd_rate, td_rate)
-- and v_monthly_coverage_06e (filename_month, active_rows, rate_eligible_rows).
-- GROUP BY averages banks per month. LEFT JOIN keeps all collected periods.
-- UNION ALL places the raw-row average beside the monthly results without re-averaging.
-- Output: overall plus 23 months with an observed rate in each month.
-- Overall: 23.58% approved, 75.60% business decline, 0.82% technical decline.
-- Business declines dominate the reported mix. These shares cannot predict merchant cash.
-- Interview: Why does averaging the 23 monthly approval means give 23.70% instead?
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

-- Q4. Which comparable banks have the highest average approval?
-- Why: avoid ranking one exceptional month against a full history.
-- Input: v_balanced_cohort_06e (bank_id, bank_name, reporting_month, approval_rate).
-- GROUP BY produces one mean per bank. RANK sorts unrounded means from high to low.
-- Like DAX RANKX with SKIP, equal results share a rank and leave a gap afterwards.
-- Output: all 34 banks, each with 23 months. The highest mean is 47.62%.
-- Limit: this ranks past approval within the complete panel only. It ignores stability.
-- Interview: Why might the top ten differ if all 56 reporting banks were included?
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

-- Q5. Does changing bank participation affect observed monthly approval?
-- Why: separate changes in who reported from movement among the same institutions.
-- Inputs: v_rate_eligible_06e (reporting_month, bank_id, approval_rate) and
-- v_monthly_coverage_06e (filename_month, active_rows).
-- First average each reporting list. LAG reads the previous row in the calendar.
-- Check the exact prior date too. A self-join matches one bank across adjacent dates.
-- Output: 23 periods with all-list change, paired count and paired change.
-- Nov 2025: +0.734 pp across reporting lists versus -0.210 pp across 42 matches.
-- Limit: membership affects the conclusion. The gap alone cannot explain its cause.
-- Interview: How could LAG applied to observed months alone produce a false change?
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

-- Q6. How many matched banks saw approval rise, fall or stay unchanged?
-- Why: a single average can conceal banks moving in opposite directions.
-- Input: v_rate_eligible_06e (bank_id, reporting_month, approval_rate).
-- JOIN finds adjacent pairs. CASE gives each pair exactly one direction before rounding.
-- Output: 22 valid month pairs. In Nov 2026, 23 rose, 24 fell and 0 were unchanged.
-- Limit: periods with no pairs are omitted. A very small change may have little impact.
-- Interview: Which three counts should add up to the matched population?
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

-- Q7. Did approval improve across the original 39 comparable banks in May 2025?
-- Why: check whether a broad movement survives a fixed population.
-- Input: v_historical_06e (bank_id, reporting_month, approval_rate).
-- This view requires all five months from Jan to May 2025. The fixed dates are intentional.
-- Match April and May by bank. Count improvements before rounding the rates.
-- Output: one row. All 39 rose, from a mean of 18.39% to 25.76% (+7.37 pp).
-- Limit: a common change warrants investigation. Its cause remains unverified.
-- Interview: Why does Q6 find more May pairs than this five-month study?
SELECT COUNT(*) AS matched_banks,
       SUM(CASE WHEN m.approval_rate > a.approval_rate THEN 1 ELSE 0 END) AS increased,
       100 * AVG(a.approval_rate) AS april_pct,
       100 * AVG(m.approval_rate) AS may_pct,
       100 * AVG(m.approval_rate - a.approval_rate) AS change_pp
FROM v_historical_06e AS a
JOIN v_historical_06e AS m ON m.bank_id = a.bank_id
WHERE a.reporting_month = '2025-04-01' AND m.reporting_month = '2025-05-01';

-- Q8. Which banks combine relatively high approval with consistent performance?
-- Why: a stable but very low approval rate can still be a concern.
-- Input: v_balanced_cohort_06e (bank_id, bank_name, reporting_month, approval_rate).
-- STDDEV_POP measures spread across the observed history. HAVING requires two dates.
-- CROSS JOIN attaches the one row of peer means to each bank for comparison.
-- Output: 3 banks at or above 24.6640% mean approval and at or below 3.9054 pp
-- mean bank volatility. Compare full precision, including equality as in Power BI.
-- Limit: the dashboard uses means. The separate median sensitivity study has other cutoffs.
-- Interview: Why average bank standard deviations instead of pooling every observation?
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


-- =============================================
-- Q9. Business question
-- =============================================
-- For Q9 and Q10, contribution and gain percentages can exceed 100% or be negative.
-- When AutoPay approval rates decline, how much of the deterioration is
-- associated with business declines and how much is associated with technical
-- declines? Which banks contribute most to these changes?
--
-- Business scenario:
-- A manager sees approval fall. A different mix of reporting banks could
-- change the average even if no individual bank performed worse.
--
-- Objective:
-- Separate the two decline movements and check how broadly the fall was shared.
-- Q9 has two result grids. Run the monthly summary first, then the bank detail.
--
-- Data required:
-- v_rate_eligible_06e supplies bank_id, bank_name, reporting_month and the
-- three rate fractions. Each verified bank gets one vote per matched month.
--
-- Business logic:
-- A loss of 1 pp with business declines up 1.2 pp and technical declines down
-- 0.2 pp has contributions of 120% and -20%. Negative values are offsets.
-- Published rates can be rounded. Leave any difference in a separate residual.
-- Use the share of banks falling for breadth. For concentration, divide the
-- three largest falls by ALL falls before improvements offset them.
-- These are two different questions. Avoid arbitrary labels such as "severe".
--
-- SQL concepts:
-- A CTE names a step. A self-join matches the bank to itself one month earlier.
-- ROW_NUMBER orders banks within a month. GROUP BY then gives one row per month.
-- CASE counts directions. NULLIF leaves an undefined ratio blank.

-- Step 1: Which banks have eligible observations in both adjacent months?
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
-- Step 2: Take exactly three banks for the concentration check.
-- A tie at the boundary has the same loss whichever bank ID comes first.
ordered_pairs AS (
    SELECT pairs.*,
           ROW_NUMBER() OVER (PARTITION BY reporting_month ORDER BY loss DESC, bank_id) AS position_by_loss
    FROM pairs
),
-- Step 3: Average within-bank changes and keep only months with a net fall.
-- Ignore floating-point noise smaller than 0.0000000001 pp in the mean.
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
-- Final output:
-- The two dates identify the pair. matched_banks is the denominator for both
-- endpoint means. *_pct are percentages. *_change_pp are current minus prior.
-- Contributions divide each signed change by the positive net approval loss.
-- residual_pp = loss less both decline movements. Large ratios on a tiny loss
-- are unstable. Check the point movements and residual before quoting a share.
-- primary_category names the larger increase. The three direction counts
-- sum to matched_banks. The final two shares show breadth and concentration.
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

-- Q9 supporting breakdown: Which banks contributed most to each month's fall?
-- Step 1: Repeat the same pair rule because a CTE lasts for one statement.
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
-- Step 2: Window functions keep each bank visible alongside its month's totals.
ranked AS (
    SELECT bank_changes.*,
           COUNT(*) OVER (PARTITION BY reporting_month) AS matched_banks,
           AVG(approval_change_pp) OVER (PARTITION BY reporting_month) AS mean_change_pp,
           -- Round only the sort key so binary noise cannot break tied changes.
           RANK() OVER (PARTITION BY reporting_month ORDER BY ROUND(approval_change_pp, 10)) AS loss_rank
    FROM bank_changes
)
-- Final output: bank_id and bank_name identify each pair. Its own rates and
-- point changes explain its position. Divide by matched_banks to get its
-- contribution in pp to the mean loss. Improvements subtract from that loss.
-- Only falling banks get a rank. Equal falls share a rank.
SELECT reporting_month, previous_month, bank_id, bank_name, matched_banks,
       previous_approval_pct, current_approval_pct, approval_change_pp,
       bd_change_pp, td_change_pp,
       -approval_change_pp / matched_banks AS contribution_to_loss_pp,
       CASE WHEN approval_change_pp < 0 THEN loss_rank END AS deterioration_rank
FROM ranked
WHERE mean_change_pp < -1e-10
ORDER BY reporting_month, approval_change_pp, bank_id;

-- Verified business finding:
-- Approval fell in 14 of 22 comparisons. Business declines increased more
-- in all 14. The largest fall was March 2026 (-1.3413 pp, 45 of 46 fell).
-- Business rose 1.5685 pp (116.94%) and technical fell 0.2276 pp (-16.97%).
-- DBS Bank India, slice Small Finance Bank and Jammu and Kashmir Bank led
-- the falls but accounted for just 10.50% of gross falls, versus 57.85%
-- for September 2026's top three. In January 2026 the loss was only 0.00091 pp,
-- smaller than the absolute residual of 0.00250 pp. Avoid interpreting its ratios.
-- Business recommendation:
-- Compare business response codes for the same merchants and banks in February
-- and March 2026. Check whether definitions or attempt mix changed first.
-- Limitations:
-- These are associations between aggregate outcomes. There are no verified
-- volume weights, failure causes, customer counts or revenue amounts here.
-- Interview question:
-- How can business declines explain more than 100% of the approval loss?
-- Suggested interview answer:
-- If technical declines fall, they offset part of the business increase.
-- I show both signed movements, the net loss and the rounding residual.

-- =============================================
-- Q10. Business question
-- =============================================
-- Was the significant improvement in AutoPay approval during May 2025
-- sustained over subsequent months, or was it a temporary improvement?
-- How many banks retained their improvement over time?
--
-- Business scenario:
-- Management wants to know how much of the April-to-May jump was still
-- visible later. Here "significant" means large, with no statistical test.
--
-- Objective:
-- Follow Q7's original banks and check whether missing histories alter the result.
--
-- Data required:
-- v_historical_06e identifies the original January-May 2025 cohort and its rates.
-- v_rate_eligible_06e supplies later observations for those same bank IDs.
--
-- Business logic:
-- At each checkpoint, compare the observable banks with their OWN April and
-- May means. Repeat for banks present at all seven checkpoints (Complete).
-- Retained means at or above May. Partially retained means above April but
-- below May. Reversed means at or below April. Apply these rules separately
-- to each bank and to the group mean. April itself is a baseline only.
-- An unavailable bank has insufficient evidence and stays outside the rate
-- denominator. The mean needs observations and a positive initial gain.
-- Q7 confirms a positive initial gain for every original bank in this release.
--
-- SQL concepts:
-- CASE inside MAX puts each bank's two baseline values on one row.
-- CROSS JOIN builds every expected bank and checkpoint combination.
-- LEFT JOIN keeps missing observations. A window count tests completeness.
-- AVG skips missing rates. NULLIF protects ratios from division by zero.

-- Step 1: Set the business dates and retrieve the approved cohort once.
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
-- Step 2: Keep one slot per original bank and date, including unavailable slots.
history AS (
    SELECT o.*, c.checkpoint, e.approval_rate AS current_rate,
           COUNT(e.approval_rate) OVER (PARTITION BY o.bank_id) AS observed_dates
    FROM original_banks AS o
    CROSS JOIN checkpoints AS c
    LEFT JOIN v_rate_eligible_06e AS e
      ON e.bank_id = o.bank_id AND e.reporting_month = c.checkpoint
),
panels AS (
    SELECT 'Observed' AS population, h.* FROM history AS h
    UNION ALL
    SELECT 'Complete', h.* FROM history AS h
    WHERE observed_dates = (SELECT COUNT(*) FROM checkpoints)
),
-- Step 3: Only banks observed today can contribute to today's reference means.
-- A real zero counts as observed. A NULL comparison never adds a bank to a bucket.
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
-- Final output:
-- population and checkpoint identify each comparison. original_banks splits
-- into panel_banks and outside_panel. Within the panel, observable_banks plus
-- unavailable_banks equals panel_banks. approval_pct and both comparable means
-- use observable_banks. vs_*_pp subtract each reference from current approval.
-- above_* counts strict improvements. at_or_below_april includes equality.
-- retaining_pct counts ANY gain above April per 100 observable banks.
-- original_gain_remaining_pct measures the size of the mean gain still present.
-- It can exceed 100% or turn negative. classification describes the mean.
-- at_or_above_may and between_april_may count full and partial retention.
-- April comparisons are mechanical equalities. No bank reversed in the baseline.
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

-- Verified business finding:
-- All 39 improved from April to May 2025 (18.39% to 25.76%, +7.37 pp).
-- In November 2026, 36 were observable. Their mean was 21.80% against their
-- own 18.56% in April and 26.15% in May. Two retained the full gain, 32 kept
-- part and two fell back. Three lacked evidence. Thus 94.44% kept some gain,
-- while 42.67% of the mean gain remained. The 35 complete histories gave
-- a similar answer (33 above April, 43.16% of the mean gain remaining).
-- Business recommendation:
-- Track both the share of banks still above April and the size of the gain
-- remaining. Review missing bank histories before using May as a planning target.
-- Limitations:
-- A checkpoint cannot prove uninterrupted improvement between dates.
-- This observational follow-up cannot isolate causes or establish an A/B effect.
-- Interview question:
-- Why recalculate April and May when a later bank observation is missing?
-- Suggested interview answer:
-- I want the same banks on each side. Comparing today's smaller group with
-- all original banks could mistake a change in membership for a performance change.
-- I repeat the calculation on complete histories to check that risk.
