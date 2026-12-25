-- The loader installs missing views only. No existing objects are dropped.
USE autopay_radar;

-- Restore the 40 master fields. Two ETL compatibility flags share the rate gate.
CREATE SQL SECURITY INVOKER VIEW v_master AS
SELECT f.filename_month, b.bank_name, f.reporting_month, f.validation_status,
       f.is_rate_eligible, f.approval_rate, f.bd_rate, f.td_rate, f.date_status,
       f.in_balanced_cohort, f.quality_issue_codes, f.bank_id, f.bank_name_raw,
       d.calendar_year AS reporting_year, d.month_number AS reporting_month_number,
       f.total_volume_raw, f.volume_unit, f.total_attempts_est, f.record_id,
       f.reporting_month_raw, f.heading_month, f.total_volume, f.source_path,
       f.source_file, f.source_sheet, f.source_row, f.source_hash, f.structural_valid,
       f.numeric_valid, f.identity_valid, f.source_verified,
       f.is_rate_eligible AS is_analytics_eligible, f.publication_ready,
       f.is_rate_eligible AS rate_eligible, f.volume_eligible, f.version,
       f.superseded_by_hash, f.approval_rate_raw, f.bd_rate_raw, f.td_rate_raw
FROM fact_execution AS f
JOIN dim_bank AS b ON b.bank_id = f.bank_id
LEFT JOIN dim_date AS d ON d.month_start = f.reporting_month;

CREATE SQL SECURITY INVOKER VIEW v_rate_eligible AS
SELECT * FROM v_master WHERE is_rate_eligible = 1 AND source_verified = 1;

CREATE SQL SECURITY INVOKER VIEW v_balanced_cohort AS
SELECT * FROM v_rate_eligible WHERE in_balanced_cohort = 1;

CREATE SQL SECURITY INVOKER VIEW v_provisional AS
SELECT * FROM v_master WHERE validation_status = 'provisional';

CREATE SQL SECURITY INVOKER VIEW v_quarantined AS
SELECT * FROM v_master WHERE validation_status = 'quarantined';

-- The inventory key keeps disputed files visible even when reporting_month is NULL.
CREATE SQL SECURITY INVOKER VIEW v_monthly_coverage AS
SELECT d.month_code AS filename_month, COUNT(f.record_id) AS active_rows,
       COUNT(f.reporting_month) AS confirmed_rows,
       COALESCE(SUM(f.is_rate_eligible), 0) AS rate_eligible_rows,
       COALESCE(SUM(f.in_balanced_cohort), 0) AS balanced_rows,
       COALESCE(SUM(f.validation_status = 'provisional'), 0) AS provisional_rows,
       COALESCE(SUM(f.validation_status = 'quarantined'), 0) AS quarantined_rows,
       COALESCE(SUM(f.volume_eligible), 0) AS volume_eligible_rows,
       COUNT(f.record_id) - COUNT(f.reporting_month) AS unresolved_rows
FROM dim_date AS d
LEFT JOIN fact_execution AS f ON f.filename_month = d.month_code
GROUP BY d.month_code;
