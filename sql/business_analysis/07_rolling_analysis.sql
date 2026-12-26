-- Q16 | What is the three-month trajectory of each outcome?
-- Stakeholder | Trend monitoring
-- Input | v_rate_eligible_05d
-- Eligibility | All eligible end dates with strict continuity checks
-- Method | Compute trailing three-row means only when the first row is exactly two months earlier. Compare complete consecutive windows.
-- Limit | Overlapping averages smooth changes. Gaps stay null.
WITH frames AS (
    SELECT bank_id, bank_name, reporting_month, MIN(reporting_month) OVER w AS start_month,
           COUNT(*) OVER w AS observed, AVG(approval_rate) OVER w AS a,
           AVG(bd_rate) OVER w AS b, AVG(td_rate) OVER w AS t
    FROM v_rate_eligible_05d
    WINDOW w AS (PARTITION BY bank_id ORDER BY reporting_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
), flagged AS (
    SELECT frames.*, (observed = 3 AND reporting_month = DATE_ADD(start_month, INTERVAL 2 MONTH))
        AS complete FROM frames
), means AS (
    SELECT bank_id, bank_name, reporting_month, complete,
           IF(complete, a, NULL) AS approval_3m, IF(complete, b, NULL) AS bd_3m,
           IF(complete, t, NULL) AS td_3m FROM flagged
)
SELECT means.*, 100 * (approval_3m - LAG(approval_3m) OVER w) AS rolling_change_pp
FROM means WINDOW w AS (PARTITION BY bank_id ORDER BY reporting_month)
ORDER BY bank_id, reporting_month;
