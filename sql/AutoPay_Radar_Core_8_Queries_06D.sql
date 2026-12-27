-- AutoPay Radar | 06D | Private learning copy | MySQL 8
-- Select autopay_radar as the default schema in Workbench. Run one statement at a time.
-- Each eligible row is one bank in one month. There is no weighting by volume.
-- Rates in the views are fractions. Output names ending in _pct use 0 to 100.
-- MySQL 100e0 means 100 in floating point to avoid premature decimal rounding.
-- A change from 20% to 22% is +2 percentage points (pp). Keep full precision for
-- comparisons and round only the displayed results. NULL means unavailable.
-- Examples below describe the local 06D snapshot. None are query inputs.

-- Q1. How much of the collected data qualifies for rate analysis?
-- Why: establish the denominator before quoting an approval rate.
-- Input: v_master_06d (is_rate_eligible, validation_status), one row per active slot.
-- COUNT includes every status. SUM counts 1 flags. NULLIF protects an empty denominator.
-- Output: one row of counts and coverage. 857 of 1,100 qualify (77.91%).
-- The other 89 provisional and 154 quarantined records stay in the denominator.
-- Limit: eligibility for rates grants neither volume weighting nor permission to publish.
-- Interview: What would happen to coverage if you first filtered to eligible rows?
SELECT COUNT(*) AS active_rows,
       SUM(is_rate_eligible) AS eligible_rows,
       SUM(CASE WHEN validation_status = 'provisional' THEN 1 ELSE 0 END) AS provisional_rows,
       SUM(CASE WHEN validation_status = 'quarantined' THEN 1 ELSE 0 END) AS quarantined_rows,
       100e0 * SUM(is_rate_eligible) / NULLIF(COUNT(*), 0) AS coverage_pct
FROM v_master_06d;

-- Q2. Which collected months have the weakest analytical coverage?
-- Why: find the files most in need of source review.
-- Input: v_monthly_coverage_06d (filename_month, active_rows, rate_eligible_rows,
-- provisional_rows, quarantined_rows). WHERE keeps collected months only.
-- A CTE names an intermediate result. DENSE_RANK gives equal shares the same rank.
-- Output: 22 months ordered weakest first. Feb, May and Jul 2026 tie at 0 of 50.
-- Limit: a file's label identifies its slot. Zero coverage says nothing about approval.
-- Interview: Why use filename_month here instead of reporting_month?
WITH coverage AS (
    SELECT filename_month, active_rows, rate_eligible_rows, provisional_rows, quarantined_rows,
           100e0 * rate_eligible_rows / active_rows AS coverage_pct
    FROM v_monthly_coverage_06d
    WHERE active_rows > 0
)
SELECT coverage.*, DENSE_RANK() OVER (ORDER BY coverage_pct) AS review_rank
FROM coverage
ORDER BY review_rank, filename_month;

-- Q3. What are the overall and monthly approval, business and technical decline rates?
-- Why: separate a release-wide baseline from the changing monthly pattern.
-- Inputs: v_rate_eligible_06d (reporting_month, approval_rate, bd_rate, td_rate)
-- and v_monthly_coverage_06d (filename_month, active_rows, rate_eligible_rows).
-- GROUP BY averages banks per month. LEFT JOIN keeps all collected periods.
-- UNION ALL places the raw-row average beside the monthly results without re-averaging.
-- Output: overall plus 22 months. The three blank months have zero eligible rows.
-- Overall: 23.70% approved, 75.53% business decline, 0.77% technical decline.
-- Business declines dominate the reported mix. These shares cannot predict merchant cash.
-- Interview: Why does averaging the 19 monthly approval means give 23.84% instead?
WITH monthly AS (
    SELECT DATE_FORMAT(reporting_month, '%Y-%m') AS period_label,
           AVG(approval_rate) AS approval, AVG(bd_rate) AS bd, AVG(td_rate) AS td
    FROM v_rate_eligible_06d
    GROUP BY DATE_FORMAT(reporting_month, '%Y-%m')
)
SELECT 'Overall' AS period_label, COUNT(*) AS observations,
       100 * AVG(approval_rate) AS approval_pct,
       100 * AVG(bd_rate) AS business_pct,
       100 * AVG(td_rate) AS technical_pct
FROM v_rate_eligible_06d
UNION ALL
SELECT c.filename_month, c.rate_eligible_rows, 100 * m.approval, 100 * m.bd, 100 * m.td
FROM v_monthly_coverage_06d AS c
LEFT JOIN monthly AS m ON m.period_label = c.filename_month
WHERE c.active_rows > 0
ORDER BY period_label;

-- Q4. Which comparable banks have the highest average approval?
-- Why: avoid ranking one exceptional month against a full history.
-- Input: v_balanced_cohort_06d (bank_id, bank_name, reporting_month, approval_rate).
-- GROUP BY produces one mean per bank. RANK sorts unrounded means from high to low.
-- Like DAX RANKX with SKIP, equal results share a rank and leave a gap afterwards.
-- Output: all 34 banks, each with 19 months. The highest mean is 47.28%.
-- Limit: this ranks past approval within the complete panel only. It ignores stability.
-- Interview: Why might the top ten differ if all 56 reporting banks were included?
WITH bank_means AS (
    SELECT bank_id, bank_name, COUNT(DISTINCT reporting_month) AS months,
           AVG(approval_rate) AS mean_rate
    FROM v_balanced_cohort_06d
    GROUP BY bank_id, bank_name
)
SELECT bank_id, bank_name, months, 100 * mean_rate AS approval_pct,
       RANK() OVER (ORDER BY mean_rate DESC) AS approval_rank
FROM bank_means
ORDER BY approval_rank, bank_id;

-- Q5. Does changing bank participation affect observed monthly approval?
-- Why: separate changes in who reported from movement among the same institutions.
-- Inputs: v_rate_eligible_06d (reporting_month, bank_id, approval_rate) and
-- v_monthly_coverage_06d (filename_month, active_rows).
-- First average each reporting list. LAG reads the previous row in the calendar.
-- Check the exact prior date too. A self-join matches one bank across adjacent dates.
-- Output: 22 periods with all-list change, paired count and paired change.
-- Nov 2025: +0.734 pp across reporting lists versus -0.210 pp across 42 matches.
-- Limit: membership affects the conclusion. The gap alone cannot explain its cause.
-- Interview: How could LAG applied to observed months alone produce a false change?
WITH monthly AS (
    SELECT c.filename_month, AVG(e.approval_rate) AS mean_rate
    FROM v_monthly_coverage_06d AS c
    LEFT JOIN v_rate_eligible_06d AS e ON e.filename_month = c.filename_month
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
    FROM v_rate_eligible_06d AS a
    JOIN v_rate_eligible_06d AS b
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
-- Input: v_rate_eligible_06d (bank_id, reporting_month, approval_rate).
-- JOIN finds adjacent pairs. CASE gives each pair exactly one direction before rounding.
-- Output: 15 valid month pairs. In Oct 2026, 5 rose, 42 fell and 0 were unchanged.
-- Limit: periods with no pairs are omitted. A very small change may have little impact.
-- Interview: Which three counts should add up to the matched population?
SELECT a.reporting_month AS prior_month, b.reporting_month AS current_month,
       COUNT(*) AS matched_banks,
       SUM(CASE WHEN b.approval_rate > a.approval_rate THEN 1 ELSE 0 END) AS increased,
       SUM(CASE WHEN b.approval_rate < a.approval_rate THEN 1 ELSE 0 END) AS decreased,
       SUM(CASE WHEN b.approval_rate = a.approval_rate THEN 1 ELSE 0 END) AS unchanged
FROM v_rate_eligible_06d AS a
JOIN v_rate_eligible_06d AS b
  ON b.bank_id = a.bank_id
 AND b.reporting_month = DATE_ADD(a.reporting_month, INTERVAL 1 MONTH)
GROUP BY a.reporting_month, b.reporting_month
ORDER BY current_month;

-- Q7. Did approval improve across the original 39 comparable banks in May 2025?
-- Why: check whether a broad movement survives a fixed population.
-- Input: v_historical_06d (bank_id, reporting_month, approval_rate).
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
FROM v_historical_06d AS a
JOIN v_historical_06d AS m ON m.bank_id = a.bank_id
WHERE a.reporting_month = '2025-04-01' AND m.reporting_month = '2025-05-01';

-- Q8. Which banks combine relatively high approval with consistent performance?
-- Why: a stable but very low approval rate can still be a concern.
-- Input: v_balanced_cohort_06d (bank_id, bank_name, reporting_month, approval_rate).
-- STDDEV_POP measures spread across the observed history. HAVING requires two dates.
-- CROSS JOIN attaches the one row of peer means to each bank for comparison.
-- Output: 3 banks at or above 24.7222% mean approval and at or below 4.1384 pp
-- mean bank volatility. Compare full precision, including equality as in Power BI.
-- Limit: the dashboard uses means. The separate median sensitivity study has other cutoffs.
-- Interview: Why average bank standard deviations instead of pooling every observation?
WITH profiles AS (
    SELECT bank_id, bank_name, COUNT(DISTINCT reporting_month) AS months,
           AVG(approval_rate) AS mean_rate, STDDEV_POP(approval_rate) AS sd
    FROM v_balanced_cohort_06d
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
