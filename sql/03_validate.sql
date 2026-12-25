-- Phase 05A checks only. The Python loader also compares every row to Parquet.
USE autopay_radar;

SELECT COUNT(*) AS active_rows, COUNT(DISTINCT record_id) AS unique_records,
       COUNT(DISTINCT filename_month) AS inventory_months,
       COUNT(DISTINCT reporting_month) AS verified_months,
       SUM(reporting_month IS NULL) AS unresolved_dates,
       SUM(total_attempts_est IS NOT NULL) AS attempt_estimates
FROM fact_execution;

SELECT validation_status, COUNT(*) AS records
FROM fact_execution GROUP BY validation_status ORDER BY validation_status;

SELECT COUNT(DISTINCT bank_id) AS balanced_banks, COUNT(*) AS balanced_records
FROM v_balanced_cohort;

SELECT * FROM v_monthly_coverage ORDER BY filename_month;

-- Expect zero rows for both exceptions.
SELECT bank_id, reporting_month, COUNT(*) AS duplicates
FROM v_rate_eligible GROUP BY bank_id, reporting_month HAVING COUNT(*) > 1;

SELECT filename_month FROM v_monthly_coverage
WHERE active_rows <> rate_eligible_rows + provisional_rows + quarantined_rows
   OR active_rows <> 50 OR balanced_rows > rate_eligible_rows;
