-- Q01 | How much of the release can support rate analysis?
-- Stakeholder | Data governance
-- Input | v_master_05d
-- Eligibility | Active observations
-- Method | Count rows, bank keys, periods and eligible share.
-- Limit | Inventory keys include unconfirmed identities and periods.
SELECT COUNT(*) AS active_rows, COUNT(DISTINCT bank_id) AS bank_keys,
       COUNT(DISTINCT filename_month) AS file_months,
       COUNT(DISTINCT reporting_month) AS confirmed_months,
       COUNT(DISTINCT IF(is_rate_eligible, bank_id, NULL)) AS eligible_banks,
       SUM(is_rate_eligible) AS eligible_rows,
       1e0 * SUM(is_rate_eligible) / NULLIF(COUNT(*), 0) AS usable_share,
       SUM(reporting_month IS NULL) AS unresolved_rows
FROM v_master_05d;

-- Q02 | Which inventory months have verified coverage?
-- Stakeholder | Reporting operations
-- Input | v_monthly_coverage_05d, v_master_05d
-- Eligibility | All file months
-- Method | Compare monthly coverage and trace version and heading agreement without publishing hashes.
-- Limit | An unresolved month has no reportable rate.
WITH lineage AS (
    SELECT filename_month, COUNT(DISTINCT source_hash) AS active_sources,
           SUM(version = 'replacement') AS replacement_rows,
           SUM(heading_month = filename_month) AS heading_matches
    FROM v_master_05d GROUP BY filename_month
)
SELECT filename_month, active_rows, confirmed_rows, rate_eligible_rows, balanced_rows,
       provisional_rows, quarantined_rows, unresolved_rows, volume_eligible_rows,
       active_sources, replacement_rows, heading_matches,
       1e0 * rate_eligible_rows / NULLIF(active_rows, 0) AS usable_share
FROM v_monthly_coverage_05d LEFT JOIN lineage USING (filename_month)
ORDER BY filename_month;

-- Q03 | How are active observations classified?
-- Stakeholder | Data stewards
-- Input | v_master_05d
-- Eligibility | All active statuses
-- Method | Count rows and verified dates per status with share of all rows.
-- Limit | Confirmation alone does not authorize rate use.
SELECT validation_status, COUNT(*) AS records, SUM(source_verified) AS confirmed_rows,
       1e0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0) AS record_share
FROM v_master_05d
GROUP BY validation_status
ORDER BY validation_status;

-- Q04 | Which issues occur on held records?
-- Stakeholder | Source review
-- Input | v_master_05d
-- Eligibility | Provisional and quarantined rows only
-- Method | Split pipe-delimited codes with JSON_TABLE and count distinct records.
-- Limit | Issues overlap. Unknown units and reuse restrictions are separate gates.
SELECT m.validation_status, j.issue_code, COUNT(DISTINCT m.record_id) AS affected_rows
FROM v_master_05d AS m
JOIN JSON_TABLE(
    CONCAT('[', REPLACE(JSON_QUOTE(m.quality_issue_codes), '|', '","'), ']'),
    '$[*]' COLUMNS(issue_code VARCHAR(100) PATH '$')
) AS j ON TRUE
WHERE m.validation_status IN ('provisional', 'quarantined') AND j.issue_code <> ''
GROUP BY m.validation_status, j.issue_code
ORDER BY m.validation_status, affected_rows DESC, j.issue_code;

-- Q05 | Where are eligible bank-month gaps?
-- Stakeholder | Coverage planning
-- Input | v_rate_eligible_05d
-- Eligibility | Ever-eligible banks and eligible months
-- Method | Cross join calendar and bank keys, left join observations and count present months.
-- Limit | A missing eligible result cannot establish inactivity.
WITH banks AS (SELECT DISTINCT bank_id, bank_name FROM v_rate_eligible_05d),
months AS (SELECT DISTINCT reporting_month FROM v_rate_eligible_05d)
SELECT b.bank_id, b.bank_name, m.reporting_month, (e.record_id IS NOT NULL) AS present,
       COUNT(e.record_id) OVER (PARTITION BY b.bank_id) AS eligible_months
FROM banks AS b CROSS JOIN months AS m
LEFT JOIN v_rate_eligible_05d AS e
  ON e.bank_id = b.bank_id AND e.reporting_month = m.reporting_month
ORDER BY b.bank_id, m.reporting_month;

-- Q06 | Which periods form a comparable consecutive panel?
-- Stakeholder | Portfolio analytics
-- Input | v_rate_eligible_05d
-- Eligibility | Verified rates and existing cohort flag
-- Method | Count bank IDs, inspect preceding and following dates and flag one-month steps.
-- Limit | Adjacent month counts can conceal different membership.
WITH periods AS (
    SELECT reporting_month, COUNT(DISTINCT bank_id) AS banks,
           SUM(in_balanced_cohort) AS cohort_banks
    FROM v_rate_eligible_05d GROUP BY reporting_month
)
SELECT periods.*, IF(TIMESTAMPDIFF(MONTH, LAG(reporting_month) OVER w, reporting_month) = 1,
       LAG(reporting_month) OVER w, NULL) AS prior_date,
       IF(TIMESTAMPDIFF(MONTH, reporting_month, LEAD(reporting_month) OVER w) = 1,
       LEAD(reporting_month) OVER w, NULL) AS next_date,
       COALESCE(TIMESTAMPDIFF(MONTH, LAG(reporting_month) OVER w, reporting_month) = 1, 0)
           AS has_prior_month
FROM periods
WINDOW w AS (ORDER BY reporting_month)
ORDER BY reporting_month;
