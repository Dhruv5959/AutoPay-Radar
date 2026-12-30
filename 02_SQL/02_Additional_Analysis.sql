-- MySQL 8 | Select the authorised autopay_radar schema.
-- Rates and shares are fractions unless marked _pct. Changes in _pp use percentage points.

-- ==================================================
-- Q1. How are active observations classified?
-- ==================================================

-- Purpose:
-- Count rows and verified dates per status with share of all rows.

-- Business use:
-- Reconcile review queues with the active inventory.

SELECT validation_status, COUNT(*) AS records, SUM(source_verified) AS confirmed_rows,
       1e0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0) AS record_share
FROM v_master_06e
GROUP BY validation_status
ORDER BY validation_status;

-- Interpretation:
-- Confirmation alone does not authorize rate use.

-- ==================================================
-- Q2. Which issues occur on held records?
-- ==================================================

-- Purpose:
-- Split pipe-delimited codes with JSON_TABLE and count distinct records.

-- Business use:
-- Identify the most frequent obstacles to releasing held records.

SELECT m.validation_status, j.issue_code, COUNT(DISTINCT m.record_id) AS affected_rows
FROM v_master_06e AS m
JOIN JSON_TABLE(
    CONCAT('[', REPLACE(JSON_QUOTE(m.quality_issue_codes), '|', '","'), ']'),
    '$[*]' COLUMNS(issue_code VARCHAR(100) PATH '$')
) AS j ON TRUE
WHERE m.validation_status IN ('provisional', 'quarantined') AND j.issue_code <> ''
GROUP BY m.validation_status, j.issue_code
ORDER BY m.validation_status, affected_rows DESC, j.issue_code;

-- Interpretation:
-- Issues overlap. Unknown units and reuse restrictions are separate gates.

-- ==================================================
-- Q3. Where are eligible bank-month gaps?
-- ==================================================

-- Purpose:
-- Cross join calendar and bank keys, left join observations and count present months.

-- Business use:
-- Avoid treating missing observations as zero performance.

WITH banks AS (SELECT DISTINCT bank_id, bank_name FROM v_rate_eligible_06e),
months AS (SELECT month_start AS reporting_month FROM dim_date_06e)
SELECT b.bank_id, b.bank_name, m.reporting_month, (e.record_id IS NOT NULL) AS present,
       COUNT(e.record_id) OVER (PARTITION BY b.bank_id) AS eligible_months
FROM banks AS b CROSS JOIN months AS m
LEFT JOIN v_rate_eligible_06e AS e
  ON e.bank_id = b.bank_id AND e.reporting_month = m.reporting_month
ORDER BY b.bank_id, m.reporting_month;

-- Interpretation:
-- A missing eligible result cannot establish inactivity.

-- ==================================================
-- Q4. How do the monthly outcome distributions compare?
-- ==================================================

-- Purpose:
-- Average equal-bank rates and take the middle one or two ordered observations.

-- Business use:
-- Check whether unusually high or low rates pull the mean away from the median.

WITH ordered AS (
    SELECT reporting_month, approval_rate, bd_rate, td_rate,
           ROW_NUMBER() OVER (PARTITION BY reporting_month ORDER BY approval_rate, bank_id) AS pos,
           COUNT(*) OVER (PARTITION BY reporting_month) AS n
    FROM v_rate_eligible_06e
)
SELECT reporting_month, COUNT(*) AS banks, AVG(approval_rate) AS mean_approval,
       AVG(CASE WHEN pos IN (FLOOR((n+1)/2), FLOOR((n+2)/2)) THEN approval_rate END)
           AS median_approval,
       MIN(approval_rate) AS min_approval, MAX(approval_rate) AS max_approval,
       AVG(bd_rate) AS mean_bd, AVG(td_rate) AS mean_td
FROM ordered GROUP BY reporting_month ORDER BY reporting_month;

-- Interpretation:
-- Monthly membership varies. Rates are fractions.

-- ==================================================
-- Q5. Do outcome components reconcile to 100 percent?
-- ==================================================

-- Purpose:
-- Check absolute error against 0.02 percentage points with a floating-point guard.

-- Business use:
-- Find months with unexplained component differences.

WITH errors AS (
    SELECT reporting_month, ABS(approval_rate + bd_rate + td_rate - 1) * 100 AS error_pp
    FROM v_rate_eligible_06e
)
SELECT reporting_month, COUNT(*) AS observations, MAX(error_pp) AS max_error_pp,
       SUM(error_pp > 0.0200000001) AS failures
FROM errors GROUP BY reporting_month ORDER BY reporting_month;

-- Interpretation:
-- Passing sums cannot confirm reporting definitions.

-- ==================================================
-- Q6. Who leads or trails approval and has high declines each month?
-- ==================================================

-- Purpose:
-- Rank approval both ways and declines descending. Compare with peers excluding self and inclusive cohort mean.

-- Business use:
-- Compare reporting banks within one month at a time.

WITH metrics AS (
    SELECT reporting_month, bank_id, bank_name, approval_rate, bd_rate, td_rate,
           COUNT(*) OVER w AS banks,
           (SUM(approval_rate) OVER w - approval_rate) / NULLIF(COUNT(*) OVER w - 1, 0) AS peer_mean,
           AVG(IF(in_balanced_cohort, approval_rate, NULL)) OVER w AS balanced_mean
    FROM v_rate_eligible_06e
    WINDOW w AS (PARTITION BY reporting_month)
)
SELECT reporting_month, bank_id, bank_name, approval_rate, bd_rate, td_rate,
       banks, peer_mean, balanced_mean,
       RANK() OVER (PARTITION BY reporting_month ORDER BY approval_rate DESC) AS approval_rank,
       RANK() OVER (PARTITION BY reporting_month ORDER BY approval_rate) AS low_approval_rank,
       DENSE_RANK() OVER (PARTITION BY reporting_month ORDER BY td_rate DESC) AS td_rank,
       DENSE_RANK() OVER (PARTITION BY reporting_month ORDER BY bd_rate DESC) AS bd_rank,
       100 * (approval_rate - peer_mean) AS peer_gap_pp,
       100 * (approval_rate - balanced_mean) AS cohort_gap_pp
FROM metrics ORDER BY reporting_month, approval_rank, bank_id;

-- Interpretation:
-- Ranks preserve ties. One observation per ranked bank. Peer sets vary.

-- ==================================================
-- Q7. Which banks moved in one direction twice in succession?
-- ==================================================

-- Purpose:
-- Compare strict approval changes across both adjacent intervals.

-- Business use:
-- Locate repeated movements for follow-up.

WITH history AS (
    SELECT bank_id, bank_name, reporting_month, approval_rate,
           LAG(reporting_month, 2) OVER w AS first_month,
           LAG(approval_rate, 2) OVER w AS first_rate, LAG(approval_rate) OVER w AS middle_rate
    FROM v_rate_eligible_06e WINDOW w AS (PARTITION BY bank_id ORDER BY reporting_month)
)
SELECT bank_id, bank_name, reporting_month, approval_rate, first_month, first_rate, middle_rate, CASE WHEN first_rate < middle_rate AND middle_rate < approval_rate THEN 'up'
                       WHEN first_rate > middle_rate AND middle_rate > approval_rate THEN 'down'
                       ELSE 'mixed_or_flat' END AS direction
FROM history
WHERE reporting_month = DATE_ADD(first_month, INTERVAL 2 MONTH)
ORDER BY reporting_month, bank_id;

-- Interpretation:
-- Overlapping windows are dependent and do not predict future rates.

-- ==================================================
-- Q8. How broad and dispersed was the May approval shift?
-- ==================================================

-- Purpose:
-- Compute paired differences, ordered median, population SD and component offsets.

-- Business use:
-- Check whether the shift extended across the original peer group.

WITH changes AS (
    SELECT a.bank_id, a.approval_rate AS april, b.approval_rate AS may_rate,
           ROUND((b.approval_rate - a.approval_rate) * 100, 10) AS delta_pp,
           (b.bd_rate - a.bd_rate) * 100 AS bd_pp, (b.td_rate - a.td_rate) * 100 AS td_pp
    FROM v_historical_06e AS a
    JOIN v_historical_06e AS b ON a.bank_id = b.bank_id
    WHERE a.reporting_month = '2025-04-01' AND b.reporting_month = '2025-05-01'
), ordered AS (
    SELECT bank_id, april, may_rate, delta_pp, bd_pp, td_pp, ROW_NUMBER() OVER (ORDER BY delta_pp, bank_id) AS pos,
           COUNT(*) OVER () AS n FROM changes
)
SELECT COUNT(*) AS pairs, AVG(april) AS april_mean, AVG(may_rate) AS may_mean,
       AVG(delta_pp) AS mean_pp, MIN(delta_pp) AS min_pp, MAX(delta_pp) AS max_pp,
       STDDEV_POP(delta_pp) AS sd_pp, SUM(delta_pp > 0) AS increases,
       AVG(IF(pos IN (FLOOR((n+1)/2), FLOOR((n+2)/2)), delta_pp, NULL)) AS median_pp,
       AVG(bd_pp) AS mean_bd_pp, AVG(td_pp) AS mean_td_pp,
       SUM(bd_pp < 0) AS bd_down, SUM(td_pp < 0) AS td_down
FROM ordered;

-- Interpretation:
-- Descriptive only. Independently check comparability of definitions.

-- ==================================================
-- Q9. Are identical changes concentrated at published precision?
-- ==================================================

-- Purpose:
-- Count changes at 0.01 pp and compute shares by distinct change.

-- Business use:
-- Identify rounded patterns worth checking against the source.

WITH changes AS (
    SELECT a.bank_id, a.approval_rate AS april, b.approval_rate AS may_rate,
           ROUND((b.approval_rate - a.approval_rate) * 100, 10) AS delta_pp,
           (b.bd_rate - a.bd_rate) * 100 AS bd_pp, (b.td_rate - a.td_rate) * 100 AS td_pp
    FROM v_historical_06e AS a
    JOIN v_historical_06e AS b ON a.bank_id = b.bank_id
    WHERE a.reporting_month = '2025-04-01' AND b.reporting_month = '2025-05-01'
)
SELECT ROUND(delta_pp, 2) AS change_pp, COUNT(*) AS banks,
       1e0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0) AS pair_share
FROM changes GROUP BY ROUND(delta_pp, 2) ORDER BY change_pp;

-- Interpretation:
-- Rounding can create matches and repetition is not proof of error.

-- ==================================================
-- Q10. What is the three-month trajectory of each outcome?
-- ==================================================

-- Purpose:
-- Compute trailing three-row means only when the first row is exactly two months earlier. Compare complete consecutive windows.

-- Business use:
-- Review trends while requiring an uninterrupted reporting history.

WITH frames AS (
    SELECT bank_id, bank_name, reporting_month, MIN(reporting_month) OVER w AS start_month,
           COUNT(*) OVER w AS observed, AVG(approval_rate) OVER w AS a,
           AVG(bd_rate) OVER w AS b, AVG(td_rate) OVER w AS t
    FROM v_rate_eligible_06e
    WINDOW w AS (PARTITION BY bank_id ORDER BY reporting_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
), flagged AS (
    SELECT bank_id, bank_name, reporting_month, start_month, observed, a, b, t, (observed = 3 AND reporting_month = DATE_ADD(start_month, INTERVAL 2 MONTH))
        AS complete FROM frames
), means AS (
    SELECT bank_id, bank_name, reporting_month, complete,
           IF(complete, a, NULL) AS approval_3m, IF(complete, b, NULL) AS bd_3m,
           IF(complete, t, NULL) AS td_3m FROM flagged
)
SELECT bank_id, bank_name, reporting_month, complete, approval_3m, bd_3m, td_3m, 100 * (approval_3m - LAG(approval_3m) OVER w) AS rolling_change_pp
FROM means WINDOW w AS (PARTITION BY bank_id ORDER BY reporting_month)
ORDER BY bank_id, reporting_month;

-- Interpretation:
-- Overlapping averages smooth changes. Gaps stay null.

-- ==================================================
-- Q11. How is each bank’s reported decline rate split?
-- ==================================================

-- Purpose:
-- Divide each component by total declines. Flag TD above the inclusive monthly mean.

-- Business use:
-- Decide which category warrants closer operational review.

SELECT reporting_month, bank_id, bank_name, bd_rate, td_rate,
       bd_rate / NULLIF(bd_rate + td_rate, 0) AS bd_share,
       td_rate / NULLIF(bd_rate + td_rate, 0) AS td_share,
       COUNT(*) OVER w AS banks, AVG(td_rate) OVER w AS mean_td,
       (td_rate > AVG(td_rate) OVER w) AS above_mean_td
FROM v_rate_eligible_06e WINDOW w AS (PARTITION BY reporting_month)
ORDER BY reporting_month, td_rate DESC, bank_id;

-- Interpretation:
-- The mean is a screening reference. Decline types do not identify causes.

-- ==================================================
-- Q12. How does the average decline mix move within the panel?
-- ==================================================

-- Purpose:
-- Average bank-level decline shares. Subtract preceding month only for adjacent dates.

-- Business use:
-- Track changes in the technical share of declines.

WITH mix AS (
    SELECT reporting_month, COUNT(NULLIF(bd_rate + td_rate, 0)) AS contributing,
           AVG(bd_rate / NULLIF(bd_rate + td_rate, 0)) AS bd_share,
           AVG(td_rate / NULLIF(bd_rate + td_rate, 0)) AS td_share
    FROM v_balanced_cohort_06e GROUP BY reporting_month
)
SELECT reporting_month, contributing, bd_share, td_share, IF(TIMESTAMPDIFF(MONTH, LAG(reporting_month) OVER w, reporting_month) = 1,
                 100 * (td_share - LAG(td_share) OVER w), NULL) AS td_mix_change_pp
FROM mix WINDOW w AS (ORDER BY reporting_month) ORDER BY reporting_month;

-- Interpretation:
-- Equal bank weights. These shares have a different denominator from TD rates.

-- ==================================================
-- Q13. How closely do approval and decline rates co-vary each month?
-- ==================================================

-- Purpose:
-- Compute population covariance from moments divided by population deviations.

-- Business use:
-- Avoid treating related outcome measures as independent signals.

SELECT reporting_month, COUNT(*) AS banks,
       (AVG(approval_rate * bd_rate) - AVG(approval_rate) * AVG(bd_rate)) /
           NULLIF(STDDEV_POP(approval_rate) * STDDEV_POP(bd_rate), 0) AS corr_bd,
       (AVG(approval_rate * td_rate) - AVG(approval_rate) * AVG(td_rate)) /
           NULLIF(STDDEV_POP(approval_rate) * STDDEV_POP(td_rate), 0) AS corr_td
FROM v_balanced_cohort_06e GROUP BY reporting_month ORDER BY reporting_month;

-- Interpretation:
-- The triplet sums to about one. Correlations reflect this identity and cannot explain causes.

-- ==================================================
-- Q14. How sensitive are monthly approval levels to panel selection?
-- ==================================================

-- Purpose:
-- Compare equal-bank approval means within the same month.

-- Business use:
-- Check how membership affects reported levels.

SELECT reporting_month, COUNT(*) AS banks, SUM(in_balanced_cohort) AS cohort_banks,
       AVG(approval_rate) AS all_mean, AVG(IF(in_balanced_cohort, approval_rate, NULL)) AS cohort_mean,
       AVG(IF(in_balanced_cohort, bd_rate, NULL)) AS cohort_bd,
       AVG(IF(in_balanced_cohort, td_rate, NULL)) AS cohort_td,
       100 * (AVG(approval_rate) - AVG(IF(in_balanced_cohort, approval_rate, NULL))) AS gap_pp
FROM v_rate_eligible_06e GROUP BY reporting_month ORDER BY reporting_month;

-- Interpretation:
-- All eligible banks include panel members. Gaps are descriptive.

-- ==================================================
-- Q15. Is there evidence for proceeding with volume analysis?
-- ==================================================

-- Purpose:
-- Count eligible volume rows, unknown units, available estimates and publication approvals.

-- Business use:
-- Determine whether volume weighting or publication can be supported.

SELECT COUNT(*) AS active_rows, SUM(volume_eligible) AS volume_rows,
       SUM(volume_unit = 'unknown') AS unknown_units, COUNT(total_attempts_est) AS estimates,
       SUM(publication_ready) AS cleared_rows
FROM v_master_06e;

-- Interpretation:
-- A gate check only. Comparable denominators require separate verification.

-- ==================================================
-- Optional setup for an empty MySQL 8 schema only
-- ==================================================
-- Uncomment this section separately before loading authorised inputs.
-- Load dimensions before the fact table. Existing views are never replaced.
-- The analytical statements above only read the established schema.

-- CREATE TABLE IF NOT EXISTS dim_bank_06e (
--     bank_id VARCHAR(32) PRIMARY KEY,
--     bank_name VARCHAR(160) NOT NULL,
--     CONSTRAINT ck_bank_label_06e CHECK (CHAR_LENGTH(TRIM(bank_name)) > 0)
-- ) ENGINE=InnoDB;
-- CREATE TABLE IF NOT EXISTS dim_date_06e (
--     month_start DATE PRIMARY KEY,
--     month_code CHAR(7) NOT NULL UNIQUE,
--     calendar_year SMALLINT GENERATED ALWAYS AS (YEAR(month_start)) STORED,
--     month_number TINYINT GENERATED ALWAYS AS (MONTH(month_start)) STORED,
--     CONSTRAINT ck_month_start_06e CHECK (DAY(month_start) = 1),
--     CONSTRAINT ck_month_code_06e CHECK (
--         month_code = CONCAT(YEAR(month_start), '-', LPAD(MONTH(month_start), 2, '0'))
--     )
-- ) ENGINE=InnoDB;
-- CREATE TABLE IF NOT EXISTS fact_execution_06e (
--     record_id CHAR(64) PRIMARY KEY,
--     bank_id VARCHAR(32) NOT NULL,
--     bank_name_raw VARCHAR(160) NOT NULL,
--     filename_month CHAR(7) NOT NULL,
--     heading_month CHAR(7),
--     reporting_month DATE,
--     reporting_month_raw VARCHAR(255) NOT NULL,
--     date_status ENUM('confirmed','unresolved') NOT NULL,
--     approval_rate DOUBLE,
--     bd_rate DOUBLE,
--     td_rate DOUBLE,
--     approval_rate_raw VARCHAR(64),
--     bd_rate_raw VARCHAR(64),
--     td_rate_raw VARCHAR(64),
--     total_volume_raw VARCHAR(64),
--     total_volume DOUBLE,
--     volume_unit VARCHAR(32) NOT NULL,
--     total_attempts_est DOUBLE,
--     validation_status ENUM('validated','provisional','quarantined') NOT NULL,
--     is_rate_eligible BOOLEAN NOT NULL,
--     in_balanced_cohort BOOLEAN NOT NULL,
--     structural_valid BOOLEAN NOT NULL,
--     numeric_valid BOOLEAN NOT NULL,
--     identity_valid BOOLEAN NOT NULL,
--     source_verified BOOLEAN NOT NULL,
--     volume_eligible BOOLEAN NOT NULL,
--     publication_ready BOOLEAN NOT NULL,
--     quality_issue_codes VARCHAR(1024) NOT NULL,
--     source_path VARCHAR(512) NOT NULL,
--     source_file VARCHAR(255) NOT NULL,
--     source_sheet VARCHAR(64) NOT NULL,
--     source_row INT UNSIGNED NOT NULL,
--     source_hash CHAR(64) NOT NULL,
--     version ENUM('original','replacement') NOT NULL,
--     superseded_by_hash VARCHAR(64) NOT NULL,
--     eligible_month DATE GENERATED ALWAYS AS (IF(is_rate_eligible, reporting_month, NULL)) STORED,
--
--     CONSTRAINT fk_bank_06e FOREIGN KEY (bank_id) REFERENCES dim_bank_06e(bank_id),
--     CONSTRAINT fk_inventory_period_06e FOREIGN KEY (filename_month) REFERENCES dim_date_06e(month_code),
--     CONSTRAINT fk_verified_period_06e FOREIGN KEY (reporting_month) REFERENCES dim_date_06e(month_start),
--     CONSTRAINT uq_eligible_06e UNIQUE (bank_id, eligible_month),
--     CONSTRAINT uq_lineage_06e UNIQUE (source_path, source_sheet, source_row),
--     INDEX ix_status_period (validation_status, filename_month),
--     CONSTRAINT ck_lineage_06e CHECK (source_row > 0 AND CHAR_LENGTH(source_path) > 0
--         AND CHAR_LENGTH(source_file) > 0 AND CHAR_LENGTH(source_sheet) > 0
--         AND REGEXP_LIKE(record_id, '^[a-f0-9]{64}$') AND REGEXP_LIKE(source_hash, '^[a-f0-9]{64}$')),
--     CONSTRAINT ck_flags_06e CHECK (is_rate_eligible IN (0,1) AND in_balanced_cohort IN (0,1)
--         AND structural_valid IN (0,1) AND numeric_valid IN (0,1) AND identity_valid IN (0,1)
--         AND source_verified IN (0,1) AND volume_eligible IN (0,1) AND publication_ready IN (0,1)),
--     CONSTRAINT ck_period_06e CHECK (
--         (source_verified = 0 AND reporting_month IS NULL AND date_status = 'unresolved')
--         OR (source_verified = 1 AND reporting_month IS NOT NULL AND date_status = 'confirmed'
--             AND heading_month IS NOT NULL AND heading_month = filename_month
--             AND filename_month = CONCAT(YEAR(reporting_month), '-', LPAD(MONTH(reporting_month), 2, '0')))
--     ),
--     CONSTRAINT ck_ranges_06e CHECK (approval_rate BETWEEN 0 AND 1 AND bd_rate BETWEEN 0 AND 1
--         AND td_rate BETWEEN 0 AND 1 AND total_volume >= 0),
--     CONSTRAINT ck_numeric_06e CHECK (numeric_valid = 0 OR
--         (approval_rate IS NOT NULL AND bd_rate IS NOT NULL AND td_rate IS NOT NULL
--          AND total_volume IS NOT NULL AND ABS(approval_rate + bd_rate + td_rate - 1) <= 0.000200000001)),
--     CONSTRAINT ck_status_06e CHECK (is_rate_eligible = (validation_status = 'validated')
--         AND (is_rate_eligible = 0 OR (structural_valid AND numeric_valid AND identity_valid AND source_verified))
--         AND in_balanced_cohort <= is_rate_eligible),
--     CONSTRAINT ck_volume_06e CHECK (volume_eligible <= is_rate_eligible AND publication_ready <= volume_eligible
--         AND ((volume_eligible = 0 AND total_attempts_est IS NULL)
--              OR (volume_eligible = 1 AND volume_unit IN ('attempts','thousand','lakh','million','crore')
--                  AND total_attempts_est IS NOT NULL AND total_attempts_est >= 0)))
-- ) ENGINE=InnoDB;
-- CREATE SQL SECURITY INVOKER VIEW v_master_06e AS
-- SELECT f.filename_month, b.bank_name, f.reporting_month, f.validation_status,
--        f.is_rate_eligible, f.approval_rate, f.bd_rate, f.td_rate, f.date_status,
--        f.in_balanced_cohort, f.quality_issue_codes, f.bank_id, f.bank_name_raw,
--        d.calendar_year AS reporting_year, d.month_number AS reporting_month_number,
--        f.total_volume_raw, f.volume_unit, f.total_attempts_est, f.record_id,
--        f.reporting_month_raw, f.heading_month, f.total_volume, f.source_path,
--        f.source_file, f.source_sheet, f.source_row, f.source_hash, f.structural_valid,
--        f.numeric_valid, f.identity_valid, f.source_verified,
--        f.is_rate_eligible AS is_analytics_eligible, f.publication_ready,
--        f.is_rate_eligible AS rate_eligible, f.volume_eligible, f.version,
--        f.superseded_by_hash, f.approval_rate_raw, f.bd_rate_raw, f.td_rate_raw
-- FROM fact_execution_06e AS f
-- JOIN dim_bank_06e AS b ON b.bank_id = f.bank_id
-- LEFT JOIN dim_date_06e AS d ON d.month_start = f.reporting_month;
-- CREATE SQL SECURITY INVOKER VIEW v_rate_eligible_06e AS
-- SELECT filename_month, bank_name, reporting_month, validation_status,
--        is_rate_eligible, approval_rate, bd_rate, td_rate,
--        date_status, in_balanced_cohort, quality_issue_codes, bank_id,
--        bank_name_raw, reporting_year, reporting_month_number, total_volume_raw,
--        volume_unit, total_attempts_est, record_id, reporting_month_raw,
--        heading_month, total_volume, source_path, source_file,
--        source_sheet, source_row, source_hash, structural_valid,
--        numeric_valid, identity_valid, source_verified, is_analytics_eligible,
--        publication_ready, rate_eligible, volume_eligible, version,
--        superseded_by_hash, approval_rate_raw, bd_rate_raw, td_rate_raw
-- FROM v_master_06e WHERE is_rate_eligible = 1 AND source_verified = 1;
-- CREATE SQL SECURITY INVOKER VIEW v_balanced_cohort_06e AS
-- SELECT filename_month, bank_name, reporting_month, validation_status,
--        is_rate_eligible, approval_rate, bd_rate, td_rate,
--        date_status, in_balanced_cohort, quality_issue_codes, bank_id,
--        bank_name_raw, reporting_year, reporting_month_number, total_volume_raw,
--        volume_unit, total_attempts_est, record_id, reporting_month_raw,
--        heading_month, total_volume, source_path, source_file,
--        source_sheet, source_row, source_hash, structural_valid,
--        numeric_valid, identity_valid, source_verified, is_analytics_eligible,
--        publication_ready, rate_eligible, volume_eligible, version,
--        superseded_by_hash, approval_rate_raw, bd_rate_raw, td_rate_raw
-- FROM v_rate_eligible_06e WHERE in_balanced_cohort = 1;
-- CREATE SQL SECURITY INVOKER VIEW v_provisional_06e AS
-- SELECT filename_month, bank_name, reporting_month, validation_status,
--        is_rate_eligible, approval_rate, bd_rate, td_rate,
--        date_status, in_balanced_cohort, quality_issue_codes, bank_id,
--        bank_name_raw, reporting_year, reporting_month_number, total_volume_raw,
--        volume_unit, total_attempts_est, record_id, reporting_month_raw,
--        heading_month, total_volume, source_path, source_file,
--        source_sheet, source_row, source_hash, structural_valid,
--        numeric_valid, identity_valid, source_verified, is_analytics_eligible,
--        publication_ready, rate_eligible, volume_eligible, version,
--        superseded_by_hash, approval_rate_raw, bd_rate_raw, td_rate_raw
-- FROM v_master_06e WHERE validation_status = 'provisional';
-- CREATE SQL SECURITY INVOKER VIEW v_quarantined_06e AS
-- SELECT filename_month, bank_name, reporting_month, validation_status,
--        is_rate_eligible, approval_rate, bd_rate, td_rate,
--        date_status, in_balanced_cohort, quality_issue_codes, bank_id,
--        bank_name_raw, reporting_year, reporting_month_number, total_volume_raw,
--        volume_unit, total_attempts_est, record_id, reporting_month_raw,
--        heading_month, total_volume, source_path, source_file,
--        source_sheet, source_row, source_hash, structural_valid,
--        numeric_valid, identity_valid, source_verified, is_analytics_eligible,
--        publication_ready, rate_eligible, volume_eligible, version,
--        superseded_by_hash, approval_rate_raw, bd_rate_raw, td_rate_raw
-- FROM v_master_06e WHERE validation_status = 'quarantined';
-- CREATE SQL SECURITY INVOKER VIEW v_monthly_coverage_06e AS
-- SELECT d.month_code AS filename_month, COUNT(f.record_id) AS active_rows,
--        COUNT(f.reporting_month) AS confirmed_rows,
--        COALESCE(SUM(f.is_rate_eligible), 0) AS rate_eligible_rows,
--        COALESCE(SUM(f.in_balanced_cohort), 0) AS balanced_rows,
--        COALESCE(SUM(f.validation_status = 'provisional'), 0) AS provisional_rows,
--        COALESCE(SUM(f.validation_status = 'quarantined'), 0) AS quarantined_rows,
--        COALESCE(SUM(f.volume_eligible), 0) AS volume_eligible_rows,
--        COUNT(f.record_id) - COUNT(f.reporting_month) AS unresolved_rows
-- FROM dim_date_06e AS d
-- LEFT JOIN fact_execution_06e AS f ON f.filename_month = d.month_code
-- GROUP BY d.month_code;
-- CREATE SQL SECURITY INVOKER VIEW v_historical_06e AS
-- SELECT e.filename_month, e.bank_name, e.reporting_month, e.validation_status,
--        e.is_rate_eligible, e.approval_rate, e.bd_rate, e.td_rate,
--        e.date_status, e.in_balanced_cohort, e.quality_issue_codes, e.bank_id,
--        e.bank_name_raw, e.reporting_year, e.reporting_month_number, e.total_volume_raw,
--        e.volume_unit, e.total_attempts_est, e.record_id, e.reporting_month_raw,
--        e.heading_month, e.total_volume, e.source_path, e.source_file,
--        e.source_sheet, e.source_row, e.source_hash, e.structural_valid,
--        e.numeric_valid, e.identity_valid, e.source_verified, e.is_analytics_eligible,
--        e.publication_ready, e.rate_eligible, e.volume_eligible, e.version,
--        e.superseded_by_hash, e.approval_rate_raw, e.bd_rate_raw, e.td_rate_raw
-- FROM v_rate_eligible_06e AS e
-- JOIN (
--     SELECT bank_id FROM v_rate_eligible_06e
--     WHERE reporting_month BETWEEN '2025-01-01' AND '2025-05-01'
--     GROUP BY bank_id HAVING COUNT(DISTINCT reporting_month) = 5
-- ) AS members ON members.bank_id = e.bank_id
-- WHERE e.reporting_month BETWEEN '2025-01-01' AND '2025-05-01';
