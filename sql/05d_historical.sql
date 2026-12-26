CREATE SQL SECURITY INVOKER VIEW v_historical_05d AS
SELECT e.* FROM v_rate_eligible_05d AS e
JOIN (
    SELECT bank_id FROM v_rate_eligible_05d
    WHERE reporting_month BETWEEN '2025-01-01' AND '2025-05-01'
    GROUP BY bank_id HAVING COUNT(DISTINCT reporting_month) = 5
) AS members ON members.bank_id = e.bank_id
WHERE e.reporting_month BETWEEN '2025-01-01' AND '2025-05-01';
