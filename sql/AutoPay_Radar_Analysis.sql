# Phase 05D private release. Run python -m src.release_05d to load and reconcile first.
# Unversioned tables and views preserve the original release.
# The expanded cohort covers every verified month in the release, including separated periods.
# Only matched adjacent months support monthly changes. Historical May comparisons use January to May 2025.
# creating database

create database if not exists autopay_radar character set utf8mb4 collate utf8mb4_0900_bin;
use autopay_radar;

# creating tables

CREATE TABLE IF NOT EXISTS dim_bank_05d (
    bank_id VARCHAR(32) PRIMARY KEY,
    bank_name VARCHAR(160) NOT NULL,
    CONSTRAINT ck_bank_label_05d CHECK (CHAR_LENGTH(TRIM(bank_name)) > 0)
) ENGINE=InnoDB;

# One calendar row per inventory month. This table alone establishes no source dates.
CREATE TABLE IF NOT EXISTS dim_date_05d (
    month_start DATE PRIMARY KEY,
    month_code CHAR(7) NOT NULL UNIQUE,
    calendar_year SMALLINT GENERATED ALWAYS AS (YEAR(month_start)) STORED,
    month_number TINYINT GENERATED ALWAYS AS (MONTH(month_start)) STORED,
    CONSTRAINT ck_month_start_05d CHECK (DAY(month_start) = 1),
    CONSTRAINT ck_month_code_05d CHECK (
        month_code = CONCAT(YEAR(month_start), '-', LPAD(MONTH(month_start), 2, '0'))
    )
) ENGINE=InnoDB;

# Grain is one physical active source record. An unresolved bank-month may repeat.
CREATE TABLE IF NOT EXISTS fact_execution_05d (
    record_id CHAR(64) PRIMARY KEY,
    bank_id VARCHAR(32) NOT NULL,
    bank_name_raw VARCHAR(160) NOT NULL,
    filename_month CHAR(7) NOT NULL,
    heading_month CHAR(7),
    reporting_month DATE,
    reporting_month_raw VARCHAR(255) NOT NULL,
    date_status ENUM('confirmed','unresolved') NOT NULL,
    approval_rate DOUBLE,
    bd_rate DOUBLE,
    td_rate DOUBLE,
    approval_rate_raw VARCHAR(64),
    bd_rate_raw VARCHAR(64),
    td_rate_raw VARCHAR(64),
    total_volume_raw VARCHAR(64),
    total_volume DOUBLE,
    volume_unit VARCHAR(32) NOT NULL,
    total_attempts_est DOUBLE,
    validation_status ENUM('validated','provisional','quarantined') NOT NULL,
    is_rate_eligible BOOLEAN NOT NULL,
    in_balanced_cohort BOOLEAN NOT NULL,
    structural_valid BOOLEAN NOT NULL,
    numeric_valid BOOLEAN NOT NULL,
    identity_valid BOOLEAN NOT NULL,
    source_verified BOOLEAN NOT NULL,
    volume_eligible BOOLEAN NOT NULL,
    publication_ready BOOLEAN NOT NULL,
    quality_issue_codes VARCHAR(1024) NOT NULL,
    source_path VARCHAR(512) NOT NULL,
    source_file VARCHAR(255) NOT NULL,
    source_sheet VARCHAR(64) NOT NULL,
    source_row INT UNSIGNED NOT NULL,
    source_hash CHAR(64) NOT NULL,
    version ENUM('original','replacement') NOT NULL,
    superseded_by_hash VARCHAR(64) NOT NULL,
    eligible_month DATE GENERATED ALWAYS AS (IF(is_rate_eligible, reporting_month, NULL)) STORED,

    CONSTRAINT fk_bank_05d FOREIGN KEY (bank_id) REFERENCES dim_bank_05d(bank_id),
    CONSTRAINT fk_inventory_period_05d FOREIGN KEY (filename_month) REFERENCES dim_date_05d(month_code),
    CONSTRAINT fk_verified_period_05d FOREIGN KEY (reporting_month) REFERENCES dim_date_05d(month_start),
    CONSTRAINT uq_eligible_05d UNIQUE (bank_id, eligible_month),
    CONSTRAINT uq_lineage_05d UNIQUE (source_path, source_sheet, source_row),
    INDEX ix_status_period (validation_status, filename_month),
    CONSTRAINT ck_lineage_05d CHECK (source_row > 0 AND CHAR_LENGTH(source_path) > 0
        AND CHAR_LENGTH(source_file) > 0 AND CHAR_LENGTH(source_sheet) > 0
        AND REGEXP_LIKE(record_id, '^[a-f0-9]{64}$') AND REGEXP_LIKE(source_hash, '^[a-f0-9]{64}$')),
    CONSTRAINT ck_flags_05d CHECK (is_rate_eligible IN (0,1) AND in_balanced_cohort IN (0,1)
        AND structural_valid IN (0,1) AND numeric_valid IN (0,1) AND identity_valid IN (0,1)
        AND source_verified IN (0,1) AND volume_eligible IN (0,1) AND publication_ready IN (0,1)),
    CONSTRAINT ck_period_05d CHECK (
        (source_verified = 0 AND reporting_month IS NULL AND date_status = 'unresolved')
        OR (source_verified = 1 AND reporting_month IS NOT NULL AND date_status = 'confirmed'
            AND heading_month IS NOT NULL AND heading_month = filename_month
            AND filename_month = CONCAT(YEAR(reporting_month), '-', LPAD(MONTH(reporting_month), 2, '0')))
    ),
    CONSTRAINT ck_ranges_05d CHECK (approval_rate BETWEEN 0 AND 1 AND bd_rate BETWEEN 0 AND 1
        AND td_rate BETWEEN 0 AND 1 AND total_volume >= 0),
    CONSTRAINT ck_numeric_05d CHECK (numeric_valid = 0 OR
        (approval_rate IS NOT NULL AND bd_rate IS NOT NULL AND td_rate IS NOT NULL
         AND total_volume IS NOT NULL AND ABS(approval_rate + bd_rate + td_rate - 1) <= 0.000200000001)),
    CONSTRAINT ck_status_05d CHECK (is_rate_eligible = (validation_status = 'validated')
        AND (is_rate_eligible = 0 OR (structural_valid AND numeric_valid AND identity_valid AND source_verified))
        AND in_balanced_cohort <= is_rate_eligible),
    CONSTRAINT ck_volume_05d CHECK (volume_eligible <= is_rate_eligible AND publication_ready <= volume_eligible
        AND ((volume_eligible = 0 AND total_attempts_est IS NULL)
             OR (volume_eligible = 1 AND volume_unit IN ('attempts','thousand','lakh','million','crore')
                 AND total_attempts_est IS NOT NULL AND total_attempts_est >= 0)))
) ENGINE=InnoDB;

# creating analytical views

# MySQL 8.0 has no create view if not exists. Skip names already in use.

set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_master_05d'),
    'do 0',
    'create sql security invoker view v_master_05d as
     select f.filename_month, b.bank_name, f.reporting_month, f.validation_status,
            f.is_rate_eligible, f.approval_rate, f.bd_rate, f.td_rate, f.date_status,
            f.in_balanced_cohort, f.quality_issue_codes, f.bank_id, f.bank_name_raw,
            d.calendar_year as reporting_year, d.month_number as reporting_month_number,
            f.total_volume_raw, f.volume_unit, f.total_attempts_est, f.record_id,
            f.reporting_month_raw, f.heading_month, f.total_volume, f.source_path,
            f.source_file, f.source_sheet, f.source_row, f.source_hash, f.structural_valid,
            f.numeric_valid, f.identity_valid, f.source_verified,
            f.is_rate_eligible as is_analytics_eligible, f.publication_ready,
            f.is_rate_eligible as rate_eligible, f.volume_eligible, f.version,
            f.superseded_by_hash, f.approval_rate_raw, f.bd_rate_raw, f.td_rate_raw
     from fact_execution_05d as f
     join dim_bank_05d as b on b.bank_id = f.bank_id
     left join dim_date_05d as d on d.month_start = f.reporting_month'
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_rate_eligible_05d'),
    'do 0',
    'create sql security invoker view v_rate_eligible_05d as
     select * from v_master_05d where is_rate_eligible = 1 and source_verified = 1'
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_balanced_cohort_05d'),
    'do 0',
    'create sql security invoker view v_balanced_cohort_05d as
     select * from v_rate_eligible_05d where in_balanced_cohort = 1'
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_provisional_05d'),
    'do 0',
    'create sql security invoker view v_provisional_05d as
     select * from v_master_05d where validation_status = ''provisional'''
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_quarantined_05d'),
    'do 0',
    'create sql security invoker view v_quarantined_05d as
     select * from v_master_05d where validation_status = ''quarantined'''
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_monthly_coverage_05d'),
    'do 0',
    'create sql security invoker view v_monthly_coverage_05d as
     select d.month_code as filename_month, count(f.record_id) as active_rows,
            count(f.reporting_month) as confirmed_rows,
            coalesce(sum(f.is_rate_eligible), 0) as rate_eligible_rows,
            coalesce(sum(f.in_balanced_cohort), 0) as balanced_rows,
            coalesce(sum(f.validation_status = ''provisional''), 0) as provisional_rows,
            coalesce(sum(f.validation_status = ''quarantined''), 0) as quarantined_rows,
            coalesce(sum(f.volume_eligible), 0) as volume_eligible_rows,
            count(f.record_id) - count(f.reporting_month) as unresolved_rows
     from dim_date_05d as d
     left join fact_execution_05d as f on f.filename_month = d.month_code
     group by d.month_code'
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

# On a new database, run python -m src.release_05d from the project root after setup.
# The Python pipeline checks the master and loads active records. Rates are stored as fractions.

# Historical membership is defined independently of the expanded flag.
set @view_sql = if(
    exists (select 1 from information_schema.tables
            where table_schema = database() and table_name = 'v_historical_05d'),
    'do 0',
    'CREATE SQL SECURITY INVOKER VIEW v_historical_05d AS
SELECT e.* FROM v_rate_eligible_05d AS e
JOIN (
    SELECT bank_id FROM v_rate_eligible_05d
    WHERE reporting_month BETWEEN ''2025-01-01'' AND ''2025-05-01''
    GROUP BY bank_id HAVING COUNT(DISTINCT reporting_month) = 5
) AS members ON members.bank_id = e.bank_id
WHERE e.reporting_month BETWEEN ''2025-01-01'' AND ''2025-05-01'''
);
prepare radar_view from @view_sql;
execute radar_view;
deallocate prepare radar_view;

# 1 data exploration

# verifying imported records

select * from v_master_05d;

# checking total number of records

select count(*) as total_records, count(distinct record_id) as unique_records
from fact_execution_05d;

# verifying table structure

describe fact_execution_05d;

# inspecting the first 10 records

select filename_month, bank_name, reporting_month, validation_status,
       approval_rate, bd_rate, td_rate, source_file, source_row
from v_master_05d
order by filename_month, source_path, source_sheet, source_row
limit 10;

# checking available tables and views

show full tables;

# checking distinct bank names

select distinct bank_name
from dim_bank_05d
order by bank_name;

# checking total number of unique banks

select count(distinct bank_id) as active_bank_keys,
       count(distinct case when is_rate_eligible = 1 then bank_id end) as eligible_banks
from fact_execution_05d;

# checking available reporting months

with periods as (
    select reporting_month, count(distinct bank_id) as banks,
           sum(in_balanced_cohort) as cohort_banks
    from v_rate_eligible_05d group by reporting_month
)
select periods.*, lag(reporting_month) over w as prior_observed_date,
       lead(reporting_month) over w as next_observed_date,
       coalesce(timestampdiff(month, lag(reporting_month) over w, reporting_month) = 1, 0)
           as has_prior_month
from periods
window w as (order by reporting_month)
order by reporting_month;

# checking earliest and latest reporting dates

select min(reporting_month) as first_confirmed_month,
       max(reporting_month) as last_confirmed_month,
       count(distinct reporting_month) as confirmed_months,
       count(distinct filename_month) as file_months
from fact_execution_05d;

# checking monthly record counts

select filename_month, count(*) as active_records,
       count(reporting_month) as confirmed_dates,
       sum(is_rate_eligible) as eligible_records
from fact_execution_05d
group by filename_month
order by filename_month;

# checking bank-wise record counts

select b.bank_id, b.bank_name, count(*) as active_records,
       count(distinct f.reporting_month) as confirmed_months,
       sum(f.is_rate_eligible) as eligible_months
from dim_bank_05d as b
inner join fact_execution_05d as f on f.bank_id = b.bank_id
group by b.bank_id, b.bank_name
order by eligible_months desc, b.bank_name;

# checking different record classifications

select validation_status, count(*) as records, sum(source_verified) as confirmed_dates,
       round(100.0 * count(*) / nullif(sum(count(*)) over (), 0), 2) as share_pct
from fact_execution_05d
group by validation_status
order by records desc;

# Reported volumes are inspected within files only. Their units remain unverified.
# checking numerical value ranges

select filename_month, volume_unit, min(total_volume) as lowest_reported_value,
       max(total_volume) as highest_reported_value, count(total_volume) as numeric_values
from fact_execution_05d
group by filename_month, volume_unit
order by filename_month, volume_unit;

# checking minimum and maximum approval rates

select round(100 * min(approval_rate), 4) as min_approval_pct,
       round(100 * max(approval_rate), 4) as max_approval_pct
from v_rate_eligible_05d;

# checking minimum and maximum business decline rates

select round(100 * min(bd_rate), 4) as min_bd_pct,
       round(100 * max(bd_rate), 4) as max_bd_pct
from v_rate_eligible_05d;

# checking minimum and maximum technical decline rates

select round(100 * min(td_rate), 4) as min_td_pct,
       round(100 * max(td_rate), 4) as max_td_pct
from v_rate_eligible_05d;

# checking available source files and source lineage

select filename_month, heading_month, reporting_month, version, source_verified,
       source_file, source_path, source_sheet, source_hash,
       min(source_row) as first_source_row, max(source_row) as last_source_row,
       count(*) as imported_records
from fact_execution_05d
group by filename_month, heading_month, reporting_month, version, source_verified,
         source_file, source_path, source_sheet, source_hash
order by filename_month, source_file, source_sheet;

# 2 data cleaning and validation

# checking null values

select validation_status, count(*) as records,
       sum(bank_id is null) as missing_bank_keys,
       sum(reporting_month is null) as unresolved_dates,
       sum(approval_rate is null) as missing_approval,
       sum(bd_rate is null) as missing_bd,
       sum(td_rate is null) as missing_td,
       sum(total_volume is null) as missing_volume,
       sum(total_attempts_est is null) as unavailable_attempt_estimates
from fact_execution_05d
group by validation_status;

# checking duplicate bank-month records

select bank_id, bank_name, reporting_month, count(*) as records,
       sum(is_rate_eligible) as eligible_records
from v_master_05d
where reporting_month is not null
group by bank_id, bank_name, reporting_month
having count(*) > 1
order by reporting_month, bank_name;

# Match source values across files even when filenames or record IDs differ.
# checking identical records

select heading_month, bank_name_raw, approval_rate_raw, bd_rate_raw, td_rate_raw,
       total_volume_raw, count(*) as copies,
       group_concat(filename_month order by filename_month) as file_months
from fact_execution_05d
group by heading_month, bank_name_raw, approval_rate_raw, bd_rate_raw, td_rate_raw, total_volume_raw
having count(*) > 1
order by copies desc, heading_month, bank_name_raw;

# checking inconsistent bank names

select bank_id, bank_name, count(distinct bank_name_raw) as spellings,
       group_concat(distinct bank_name_raw order by bank_name_raw separator ' | ') as source_names,
       sum(identity_valid = 0) as unverified_rows
from v_master_05d
group by bank_id, bank_name
having count(distinct bank_name_raw) > 1 or sum(identity_valid = 0) > 0
order by bank_name;

# checking invalid approval percentages

select filename_month, bank_name_raw, approval_rate_raw, approval_rate,
       source_sheet, source_row, quality_issue_codes
from fact_execution_05d
where approval_rate is null or approval_rate not between 0 and 1
order by filename_month, source_row;

# checking invalid business decline percentages

select filename_month, bank_name_raw, bd_rate_raw, bd_rate,
       source_sheet, source_row, quality_issue_codes
from fact_execution_05d
where bd_rate is null or bd_rate not between 0 and 1
order by filename_month, source_row;

# checking invalid technical decline percentages

select filename_month, bank_name_raw, td_rate_raw, td_rate,
       source_sheet, source_row, quality_issue_codes
from fact_execution_05d
where td_rate is null or td_rate not between 0 and 1
order by filename_month, source_row;

# Allow 0.02 percentage points for rounding and a small floating-point margin.
# checking whether approval, BD and TD add up to 100 percent

with outcomes as (
    select validation_status, filename_month, approval_rate + bd_rate + td_rate as rate_sum
    from fact_execution_05d
)
select filename_month, validation_status, count(*) as records,
       sum(rate_sum is null) as incomplete_rows,
       round(100 * max(abs(rate_sum - 1)), 6) as max_error_pp,
       count(case when abs(rate_sum - 1) > 0.000200000001 then 1 end) as outside_tolerance
from outcomes
group by filename_month, validation_status
order by filename_month, validation_status;

# checking zero or negative reported volumes

select filename_month, bank_name_raw, total_volume_raw, total_volume, volume_unit, validation_status
from fact_execution_05d
where total_volume <= 0
order by filename_month, source_row;

# A missing eligible observation does not establish zero activity.
# checking missing bank-month observations

with banks as (
    select distinct bank_id, bank_name from v_rate_eligible_05d
),
months as (
    select distinct reporting_month from v_rate_eligible_05d
)
select b.bank_id, b.bank_name, m.reporting_month as missing_month
from banks as b
cross join months as m
left join v_rate_eligible_05d as e on e.bank_id = b.bank_id and e.reporting_month = m.reporting_month
where e.record_id is null
order by b.bank_name, missing_month;

# checking conflicting bank records

select filename_month, bank_id, bank_name_raw, approval_rate_raw, bd_rate_raw,
       td_rate_raw, total_volume_raw, source_file, source_sheet, source_row
from v_quarantined_05d
where find_in_set('CONFLICTING_BANK_MONTH', replace(quality_issue_codes, '|', ',')) > 0
order by filename_month, bank_id, source_row;

# checking provisional records

select filename_month, bank_name_raw, source_verified, identity_valid, numeric_valid,
       quality_issue_codes, source_file, source_row
from v_provisional_05d
order by filename_month, source_row;

# checking quarantined records

select filename_month, bank_name_raw, source_verified, identity_valid, numeric_valid,
       quality_issue_codes, source_file, source_row
from v_quarantined_05d
order by filename_month, source_row;

# A row can carry several codes. Show provisional issues separately.
# checking quarantine reasons

select m.validation_status, j.issue_code, count(distinct m.record_id) as affected_rows
from v_master_05d as m
join json_table(
    concat('[', replace(json_quote(m.quality_issue_codes), '|', '","'), ']'),
    '$[*]' columns(issue_code varchar(100) path '$')
) as j on true
where m.validation_status in ('provisional', 'quarantined') and j.issue_code <> ''
group by m.validation_status, j.issue_code
order by m.validation_status, affected_rows desc, j.issue_code;

# The superseded archive stays in DuckDB and Excel. Check for retired rows in active MySQL data.
# checking superseded records

select count(*) as active_rows,
       sum(version = 'replacement') as active_replacements,
       sum(superseded_by_hash <> '') as superseded_rows_in_active_data
from fact_execution_05d;

# checking rate-eligible records

select count(*) as eligible_records, count(distinct bank_id) as eligible_banks,
       count(distinct reporting_month) as eligible_months,
       sum(structural_valid = 0 or numeric_valid = 0 or identity_valid = 0
           or source_verified = 0 or reporting_month is null) as failed_checks
from v_rate_eligible_05d;

# checking volume-eligible records

select count(*) as active_rows, sum(volume_eligible) as volume_rows,
       sum(volume_unit = 'unknown') as unknown_units, count(total_attempts_est) as estimates,
       sum(publication_ready) as cleared_rows
from v_master_05d;

# Check the flag against independent membership in every eligible reporting month.
# verifying balanced cohort membership

with coverage as (
    select bank_id, count(distinct reporting_month) as months_present,
           (select count(distinct reporting_month) from v_rate_eligible_05d) as required_months,
           sum(in_balanced_cohort) as flagged_rows
    from v_rate_eligible_05d
    group by bank_id
)
select sum(months_present = required_months) as complete_banks,
       sum(flagged_rows = required_months) as balanced_banks,
       sum(flagged_rows) as balanced_records,
       sum(flagged_rows <> if(months_present = required_months, required_months, 0)) as mismatched_banks
from coverage;

# checking monthly data quality coverage

with lineage as (
    select filename_month, count(distinct source_hash) as active_sources,
           sum(version = 'replacement') as replacement_rows,
           sum(heading_month = filename_month) as heading_matches
    from v_master_05d group by filename_month
)
select filename_month, active_rows, confirmed_rows, rate_eligible_rows, balanced_rows,
       provisional_rows, quarantined_rows, unresolved_rows, volume_eligible_rows,
       active_sources, replacement_rows, heading_matches,
       round(100.0 * rate_eligible_rows / nullif(active_rows, 0), 2) as usable_pct,
       active_rows - rate_eligible_rows - provisional_rows - quarantined_rows as unclassified_rows
from v_monthly_coverage_05d left join lineage using (filename_month)
order by filename_month;

# 3 business analysis

# Each bank has equal weight within a month. The suffix pct means percent and pp means percentage points.

# The denominator includes every active row, including provisional and quarantined rows.
# Q1. What percentage of the collected banking records qualifies for reliable approval rate analysis?

select count(*) as active_records,
       sum(is_rate_eligible) as eligible_records,
       round(100.0 * sum(is_rate_eligible) / nullif(count(*), 0), 2) as analytical_coverage_pct
from v_master_05d;

# Compare the monthly list, the intersection of adjacent months and the expanded cohort.
# Q2. How does monthly approval performance differ between changing bank populations and matched banks?

with monthly as (
    select reporting_month, count(*) as banks, avg(approval_rate) as all_mean,
           sum(in_balanced_cohort) as balanced_banks,
           avg(case when in_balanced_cohort = 1 then approval_rate end) as balanced_mean
    from v_rate_eligible_05d
    group by reporting_month
),
matched as (
    select b.reporting_month, count(*) as matched_banks,
           avg(a.approval_rate) as prior_mean, avg(b.approval_rate) as current_mean
    from v_rate_eligible_05d as a
    inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
        and b.reporting_month = date_add(a.reporting_month, interval 1 month)
    group by b.reporting_month
)
select b.reporting_month, b.banks, m.matched_banks, b.balanced_banks,
       round(100 * b.all_mean, 3) as all_approval_pct,
       round(100 * b.balanced_mean, 3) as balanced_approval_pct,
       round(100 * (b.all_mean - b.balanced_mean), 3) as all_minus_balanced_pp,
       round(100 * (b.all_mean - a.all_mean), 4) as changing_list_change_pp,
       round(100 * (m.current_mean - m.prior_mean), 4) as matched_change_pp,
       round(100 * (b.balanced_mean - a.balanced_mean), 4) as balanced_change_pp
from monthly as b
left join monthly as a on b.reporting_month = date_add(a.reporting_month, interval 1 month)
left join matched as m on b.reporting_month = m.reporting_month
order by b.reporting_month;

# Q3. Was the May 2025 approval rate improvement observed across all comparable banks?

with pairs as (
    select a.bank_id, b.in_balanced_cohort, a.approval_rate as april, b.approval_rate as may_rate
    from v_rate_eligible_05d as a
    inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
        and b.reporting_month = date_add(a.reporting_month, interval 1 month)
    where b.reporting_month = '2025-05-01'
),
populations as (
    select 'All April-May matches' as population, april, may_rate from pairs
    union all
    select 'Original five-month cohort', april, may_rate from pairs
    where bank_id in (select bank_id from v_historical_05d)
    union all
    select 'Expanded cohort', april, may_rate from pairs where in_balanced_cohort = 1
)
select population, count(*) as matched_banks, sum(may_rate > april) as improving_banks,
       round(100 * avg(april), 2) as april_approval_pct,
       round(100 * avg(may_rate), 2) as may_approval_pct,
       round(100 * avg(may_rate - april), 2) as increase_pp
from populations
group by population
order by matched_banks desc;

# These are changes in reported categories. They do not establish why approval changed.
# Q4. Which decline category contributed the most to the reduction in decline rates during May 2025?

with reductions as (
    select count(*) as paired_banks, avg(a.bd_rate - b.bd_rate) as bd_reduction,
           avg(a.td_rate - b.td_rate) as td_reduction,
           sum(b.bd_rate < a.bd_rate) as lower_bd_banks,
           sum(b.td_rate < a.td_rate) as lower_td_banks
    from v_historical_05d as a
    inner join v_historical_05d as b on b.bank_id = a.bank_id
    where a.reporting_month = '2025-04-01' and b.reporting_month = '2025-05-01'
)
select paired_banks, lower_bd_banks, lower_td_banks,
       round(100 * bd_reduction, 2) as business_reduction_pp,
       round(100 * td_reduction, 2) as technical_reduction_pp,
       case when greatest(bd_reduction, td_reduction) <= 0 then 'Neither'
            when bd_reduction > td_reduction then 'Business declines'
            when td_reduction > bd_reduction then 'Technical declines'
            else 'Equal reductions' end as larger_reduction
from reductions;

# Subtract one population standard deviation to test ranking sensitivity. Positive places gained mean a higher rank.
# Q5. How do bank rankings change when performance variability is considered?

with scores as (
    select bank_id, bank_name, count(*) as eligible_months,
           avg(approval_rate) as mean_rate, stddev_pop(approval_rate) as rate_sd
    from v_balanced_cohort_05d
    group by bank_id, bank_name
    having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
),
ranked as (
    select scores.*,
           rank() over (order by mean_rate desc) as approval_rank,
           rank() over (order by mean_rate - rate_sd desc) as adjusted_rank
    from scores
)
select bank_id, bank_name, eligible_months,
       round(100 * mean_rate, 3) as avg_approval_pct,
       round(100 * rate_sd, 3) as approval_sd_pp,
       round(100 * (mean_rate - rate_sd), 3) as adjusted_score_pct,
       approval_rank, adjusted_rank,
       cast(approval_rank as signed) - cast(adjusted_rank as signed) as places_gained,
       sum(approval_rank <> adjusted_rank) over () as banks_changing_rank
from ranked
order by adjusted_rank, bank_id;

# Q6. What is the three-month rolling average approval rate across the balanced cohort?

with monthly as (
    select reporting_month, count(*) as banks, avg(approval_rate) as mean_rate
    from v_balanced_cohort_05d
    group by reporting_month
)
select reporting_month, banks, round(100 * mean_rate, 2) as approval_pct,
       case when count(*) over w = 3
                 and timestampdiff(month, min(reporting_month) over w, reporting_month) = 2
                 and min(banks) over w = max(banks) over w
            then round(100 * avg(mean_rate) over w, 2) end as rolling_approval_pct
from monthly
window w as (order by reporting_month rows between 2 preceding and current row)
order by reporting_month;

# Multi-month rankings compare only banks with all eligible reporting months. Break cutoff ties by bank ID.
# Q7. Which are the top 10 banks with the highest average approval rates?

select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, round(100 * avg(approval_rate), 3) as avg_approval_pct
from v_balanced_cohort_05d
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
order by avg(approval_rate) desc, bank_id
limit 10;

# Compare each bank with all other eligible banks that month. Consistent means below peers in every month.
# Q8. Which banks consistently underperform their monthly peer average?

with monthly_peers as (
    select bank_id, bank_name, reporting_month, approval_rate, in_balanced_cohort,
           (sum(approval_rate) over w - approval_rate) / nullif(count(*) over w - 1, 0) as peer_mean
    from v_rate_eligible_05d
    window w as (partition by reporting_month)
)
select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, sum(approval_rate > peer_mean) as months_above_peers,
       round(100 * avg(approval_rate), 3) as avg_approval_pct,
       round(100 * avg(peer_mean), 3) as avg_peer_pct,
       round(100 * avg(approval_rate - peer_mean), 3) as avg_peer_gap_pp
from monthly_peers
where in_balanced_cohort = 1
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
   and count(peer_mean) = count(*)
   and sum(approval_rate < peer_mean) = count(*)
order by avg(approval_rate - peer_mean), bank_id;

# Q9. Which are the top 10 banks with the highest technical decline rates?

select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, round(100 * avg(td_rate), 3) as avg_td_pct
from v_balanced_cohort_05d
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
order by avg(td_rate) desc, bank_id
limit 10;

# Q10. Which are the top 10 banks with the highest business decline rates?

select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, round(100 * avg(bd_rate), 3) as avg_bd_pct
from v_balanced_cohort_05d
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
order by avg(bd_rate) desc, bank_id
limit 10;

# Keep ties for the largest positive change. No result means no qualifying increase that month.
# Q11. Which banks experienced the largest month-on-month improvement in approval rates?

with changes as (
    select b.bank_id, b.bank_name, a.reporting_month as prior_month, b.reporting_month,
           a.approval_rate as prior_rate, b.approval_rate as current_rate,
           b.approval_rate - a.approval_rate as change_rate
    from v_rate_eligible_05d as a
    inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
        and b.reporting_month = date_add(a.reporting_month, interval 1 month)
),
ranked as (
    select changes.*, rank() over (partition by reporting_month order by change_rate desc) as position_in_month
    from changes
    where change_rate > 0
)
select prior_month, reporting_month, bank_id, bank_name,
       round(100 * prior_rate, 4) as prior_approval_pct,
       round(100 * current_rate, 4) as current_approval_pct,
       round(100 * change_rate, 4) as change_pp
from ranked
where position_in_month = 1
order by reporting_month, bank_id;

# Q12. Which banks experienced the largest month-on-month deterioration in approval rates?

with changes as (
    select b.bank_id, b.bank_name, a.reporting_month as prior_month, b.reporting_month,
           a.approval_rate as prior_rate, b.approval_rate as current_rate,
           b.approval_rate - a.approval_rate as change_rate
    from v_rate_eligible_05d as a
    inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
        and b.reporting_month = date_add(a.reporting_month, interval 1 month)
),
ranked as (
    select changes.*, rank() over (partition by reporting_month order by change_rate asc) as position_in_month
    from changes
    where change_rate < 0
)
select prior_month, reporting_month, bank_id, bank_name,
       round(100 * prior_rate, 4) as prior_approval_pct,
       round(100 * current_rate, 4) as current_approval_pct,
       round(100 * change_rate, 4) as change_pp
from ranked
where position_in_month = 1
order by reporting_month, bank_id;

# Q13. Which banks have the highest variability in their approval rates?

select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months,
       round(100 * avg(approval_rate), 3) as avg_approval_pct,
       round(100 * stddev_pop(approval_rate), 3) as approval_sd_pp,
       round(100 * (max(approval_rate) - min(approval_rate)), 3) as approval_range_pp
from v_balanced_cohort_05d
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
order by stddev_pop(approval_rate) desc, bank_id
limit 10;

# Outperformance means a positive average gap across the expanded panel, excluding the bank from its own benchmark.
# Q14. Which banks outperform the eligible peer average?

with monthly_peers as (
    select bank_id, bank_name, reporting_month, approval_rate, in_balanced_cohort,
           (sum(approval_rate) over w - approval_rate) / nullif(count(*) over w - 1, 0) as peer_mean
    from v_rate_eligible_05d
    window w as (partition by reporting_month)
)
select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, sum(approval_rate > peer_mean) as months_above_peers,
       round(100 * avg(approval_rate), 3) as avg_approval_pct,
       round(100 * avg(peer_mean), 3) as avg_peer_pct,
       round(100 * avg(approval_rate - peer_mean), 3) as avg_peer_gap_pp
from monthly_peers
where in_balanced_cohort = 1
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
   and count(peer_mean) = count(*)
   and avg(approval_rate - peer_mean) > 0
order by avg(approval_rate - peer_mean) desc, bank_id;

# Rank file months by lowest eligible share, then by most quarantined rows. File dates may be unverified.
# Q15. Which reporting months have the poorest data quality and lowest analytical coverage?

select filename_month, active_rows, confirmed_rows, rate_eligible_rows,
       provisional_rows, quarantined_rows, unresolved_rows,
       round(100.0 * rate_eligible_rows / nullif(active_rows, 0), 2) as coverage_pct,
       dense_rank() over (order by 1e0 * rate_eligible_rows / nullif(active_rows, 0),
                                   quarantined_rows desc) as review_priority
from v_monthly_coverage_05d
where active_rows > 0
order by review_priority, filename_month;

# Screen for below-median approval, above-median variability and either decline rate above its cohort mean.
# This expanded panel screen prioritizes review. It does not diagnose a fault.
# Q16. Which banks require further operational investigation based on approval rates, decline rates and performance variability?

with profiles as (
    select bank_id, bank_name, count(*) as eligible_months,
           min(reporting_month) as first_month, max(reporting_month) as last_month,
           avg(approval_rate) as mean_approval, avg(bd_rate) as mean_bd, avg(td_rate) as mean_td,
           stddev_pop(approval_rate) as approval_sd,
           sum(in_balanced_cohort) as cohort_months
    from v_balanced_cohort_05d
    group by bank_id, bank_name
),
comparable as (
    select profiles.*,
           row_number() over (order by mean_approval, bank_id) as approval_position,
           row_number() over (order by approval_sd, bank_id) as sd_position,
           count(*) over () as banks
    from profiles
    where eligible_months = (select count(distinct reporting_month) from v_rate_eligible_05d)
      and cohort_months = eligible_months
),
benchmarks as (
    select avg(case when approval_position in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                    then mean_approval end) as median_approval,
           avg(case when sd_position in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                    then approval_sd end) as median_sd,
           avg(mean_bd) as cohort_bd, avg(mean_td) as cohort_td
    from comparable
)
select c.bank_id, c.bank_name, c.eligible_months,
       round(100 * c.mean_approval, 3) as avg_approval_pct,
       round(100 * c.approval_sd, 3) as approval_sd_pp,
       round(100 * c.mean_bd, 3) as avg_bd_pct,
       round(100 * c.mean_td, 3) as avg_td_pct,
       round(100 * (c.mean_bd - b.cohort_bd), 3) as bd_gap_pp,
       round(100 * (c.mean_td - b.cohort_td), 3) as td_gap_pp
from comparable as c
cross join benchmarks as b
where c.mean_approval < b.median_approval and c.approval_sd > b.median_sd
  and (c.mean_bd > b.cohort_bd or c.mean_td > b.cohort_td)
order by c.mean_approval, c.bank_id;

# Use the expanded cohort medians. Equal approval counts as high and equal variability counts as low.
# These quadrants are exploratory. Shorter histories have no comparable standard deviation.
# Q17. Which banks combine high approval rates with low performance variability?

with profiles as (
    select bank_id, bank_name, count(*) as eligible_months,
           min(reporting_month) as first_month, max(reporting_month) as last_month,
           avg(approval_rate) as mean_approval, avg(bd_rate) as mean_bd, avg(td_rate) as mean_td,
           stddev_pop(approval_rate) as approval_sd,
           sum(in_balanced_cohort) as cohort_months
    from v_rate_eligible_05d
    group by bank_id, bank_name
),
comparable as (
    select profiles.*,
           row_number() over (order by mean_approval, bank_id) as approval_position,
           row_number() over (order by approval_sd, bank_id) as sd_position,
           count(*) over () as banks
    from profiles
    where eligible_months = (select count(distinct reporting_month) from v_rate_eligible_05d)
      and cohort_months = eligible_months
),
benchmarks as (
    select avg(case when approval_position in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                    then mean_approval end) as median_approval,
           avg(case when sd_position in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                    then approval_sd end) as median_sd
    from comparable
)
select p.bank_id, p.bank_name, p.eligible_months,
       round(100 * p.mean_approval, 4) as avg_approval_pct,
       round(100 * c.approval_sd, 4) as approval_sd_pp,
       round(100 * p.mean_bd, 4) as avg_bd_pct,
       round(100 * p.mean_td, 4) as avg_td_pct,
       round(100 * b.median_approval, 4) as approval_benchmark_pct,
       round(100 * b.median_sd, 4) as variability_benchmark_pp,
       case when c.bank_id is null then 'Insufficient Data'
            when p.mean_approval >= b.median_approval and p.approval_sd <= b.median_sd
                then 'High Approval and Low Variability'
            when p.mean_approval >= b.median_approval then 'High Approval and High Variability'
            when p.approval_sd <= b.median_sd then 'Low Approval and Low Variability'
            else 'Low Approval and High Variability'
       end as performance_quadrant
from profiles as p
left join comparable as c on c.bank_id = p.bank_id
cross join benchmarks as b
order by performance_quadrant, p.mean_approval desc, p.bank_id;

# Composition gap = changing-list change minus matched change. Both use the same two calendar months.
# Removing exits from the prior list and adding entrants to the current list gives the two components.
# Q18. How much does the changing reporting population affect monthly approval trends?

with monthly as (
    select reporting_month, count(*) as banks, avg(approval_rate) as all_mean
    from v_rate_eligible_05d
    group by reporting_month
),
matched as (
    select a.reporting_month as prior_month, b.reporting_month, count(*) as matched_banks,
           avg(a.approval_rate) as prior_matched, avg(b.approval_rate) as current_matched
    from v_rate_eligible_05d as a
    inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
        and b.reporting_month = date_add(a.reporting_month, interval 1 month)
    group by a.reporting_month, b.reporting_month
)
select m.prior_month, m.reporting_month, m.matched_banks,
       a.banks - m.matched_banks as exits, b.banks - m.matched_banks as entries,
       round(100 * (m.prior_matched - a.all_mean), 4) as exit_effect_pp,
       round(100 * (b.all_mean - m.current_matched), 4) as entry_effect_pp,
       round(100 * ((b.all_mean - a.all_mean) - (m.current_matched - m.prior_matched)), 4)
           as composition_gap_pp
from matched as m
inner join monthly as a on a.reporting_month = m.prior_month
inner join monthly as b on b.reporting_month = m.reporting_month
order by m.reporting_month;

# Q19. What is the average approval, business decline and technical decline rate for each eligible reporting month?

with ordered as (
    select reporting_month, approval_rate, bd_rate, td_rate,
           row_number() over (partition by reporting_month order by approval_rate, bank_id) as position_in_month,
           count(*) over (partition by reporting_month) as banks
    from v_rate_eligible_05d
)
select reporting_month, count(*) as eligible_banks,
       round(100 * avg(approval_rate), 3) as avg_approval_pct,
       round(100 * avg(case when position_in_month in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                            then approval_rate end), 3) as median_approval_pct,
       round(100 * avg(bd_rate), 3) as avg_bd_pct,
       round(100 * avg(td_rate), 3) as avg_td_pct
from ordered
group by reporting_month
order by reporting_month;

# Q20. Which banks have the lowest average approval rates?

select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, round(100 * avg(approval_rate), 3) as avg_approval_pct
from v_balanced_cohort_05d
group by bank_id, bank_name
having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
order by avg(approval_rate) asc, bank_id
limit 10;

# Average monthly shares within each bank. Months with no declines have no defined mix.
# Q21. What is the percentage contribution of business and technical declines to combined decline rates for each bank?

select bank_id, bank_name, min(reporting_month) as first_month, max(reporting_month) as last_month,
       count(*) as eligible_months, count(nullif(bd_rate + td_rate, 0)) as months_with_declines,
       round(100 * avg(bd_rate / nullif(bd_rate + td_rate, 0)), 3) as business_share_pct,
       round(100 * avg(td_rate / nullif(bd_rate + td_rate, 0)), 3) as technical_share_pct
from v_rate_eligible_05d
group by bank_id, bank_name
order by bank_name, bank_id;

# Rank the lowest population standard deviations and show the largest deviation from each bank's mean.
# Q22. Which banks have the most consistent approval performance across comparable reporting months?

with stability as (
    select bank_id, bank_name, count(*) as eligible_months, avg(approval_rate) as mean_rate,
           stddev_pop(approval_rate) as rate_sd,
           max(abs(approval_rate - bank_mean)) as largest_deviation
    from (
        select bank_id, bank_name, reporting_month, approval_rate,
               avg(approval_rate) over (partition by bank_id) as bank_mean
        from v_balanced_cohort_05d
    ) as monthly
    group by bank_id, bank_name
    having count(distinct reporting_month) = (select count(distinct reporting_month) from v_rate_eligible_05d)
)
select bank_id, bank_name, eligible_months,
       round(100 * mean_rate, 3) as avg_approval_pct,
       round(100 * rate_sd, 3) as approval_sd_pp,
       round(100 * largest_deviation, 3) as largest_deviation_pp,
       rank() over (order by rate_sd) as consistency_rank
from stability
order by rate_sd, bank_id
limit 10;

# Q23. How many banks reported an increase, decrease or no change in approval rates each month?

select a.reporting_month as prior_month, b.reporting_month, count(*) as matched_banks,
       sum(b.approval_rate > a.approval_rate) as increased,
       sum(b.approval_rate < a.approval_rate) as decreased,
       sum(b.approval_rate = a.approval_rate) as unchanged
from v_rate_eligible_05d as a
inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
    and b.reporting_month = date_add(a.reporting_month, interval 1 month)
group by a.reporting_month, b.reporting_month
order by b.reporting_month;

# Q24. What is the monthly gap between the highest and lowest reported bank approval rates?

select reporting_month, count(*) as eligible_banks,
       round(100 * min(approval_rate), 4) as min_approval_pct,
       round(100 * max(approval_rate), 4) as max_approval_pct,
       round(100 * (max(approval_rate) - min(approval_rate)), 4) as approval_gap_pp
from v_rate_eligible_05d
group by reporting_month
order by reporting_month;

# Means cover available eligible months. Rank, quadrants and review flags require the complete expanded cohort.
# The peer gap excludes the bank each month. The review flag uses the same screen as Q16.
# Q25. What is the overall performance and operational review summary for each bank?

with monthly_peers as (
    select bank_id, bank_name, reporting_month, approval_rate, bd_rate, td_rate, in_balanced_cohort,
           (sum(approval_rate) over w - approval_rate) / nullif(count(*) over w - 1, 0) as peer_mean
    from v_rate_eligible_05d
    window w as (partition by reporting_month)
),
profiles as (
    select bank_id, bank_name, count(*) as eligible_months,
           min(reporting_month) as first_month, max(reporting_month) as last_month,
           avg(peer_mean) as peer_benchmark,
           avg(approval_rate) as mean_approval, avg(bd_rate) as mean_bd, avg(td_rate) as mean_td,
           min(approval_rate) as min_approval, max(approval_rate) as max_approval,
           stddev_pop(approval_rate) as approval_sd,
           sum(in_balanced_cohort) as cohort_months
    from monthly_peers
    group by bank_id, bank_name
),
comparable as (
    select profiles.*, rank() over (order by mean_approval desc) as approval_rank,
           row_number() over (order by mean_approval, bank_id) as approval_position,
           row_number() over (order by approval_sd, bank_id) as sd_position,
           count(*) over () as banks
    from profiles
    where eligible_months = (select count(distinct reporting_month) from v_rate_eligible_05d)
      and cohort_months = eligible_months
),
benchmarks as (
    select avg(case when approval_position in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                    then mean_approval end) as median_approval,
           avg(case when sd_position in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                    then approval_sd end) as median_sd,
           avg(mean_bd) as cohort_bd, avg(mean_td) as cohort_td
    from comparable
)
select p.bank_id, p.bank_name, p.first_month, p.last_month, p.eligible_months,
       round(100 * p.mean_approval, 4) as avg_approval_pct,
       round(100 * p.mean_bd, 4) as avg_bd_pct,
       round(100 * p.mean_td, 4) as avg_td_pct,
       round(100 * p.min_approval, 4) as min_approval_pct,
       round(100 * p.max_approval, 4) as max_approval_pct,
       round(100 * c.approval_sd, 4) as approval_sd_pp,
       c.approval_rank,
       round(100 * p.peer_benchmark, 4) as avg_peer_pct,
       round(100 * (p.mean_approval - p.peer_benchmark), 4) as peer_gap_pp,
       case when c.bank_id is null then 'Insufficient Data'
            when p.mean_approval >= b.median_approval and p.approval_sd <= b.median_sd
                then 'High Approval and Low Variability'
            when p.mean_approval >= b.median_approval then 'High Approval and High Variability'
            when p.approval_sd <= b.median_sd then 'Low Approval and Low Variability'
            else 'Low Approval and High Variability'
       end as performance_classification,
       case when c.bank_id is null then 'Insufficient Data'
            when p.mean_approval < b.median_approval and p.approval_sd > b.median_sd
                 and (p.mean_bd > b.cohort_bd or p.mean_td > b.cohort_td) then 'Review'
            else 'No flag'
       end as operational_review_flag
from profiles as p
left join comparable as c on c.bank_id = p.bank_id
cross join benchmarks as b
order by c.approval_rank is null, c.approval_rank, p.bank_name;

# Q26. How do monthly bank rankings and approval gaps compare with eligible and balanced peers?

with metrics as (
    select reporting_month, bank_id, bank_name, approval_rate, bd_rate, td_rate,
           count(*) over w as eligible_banks,
           (sum(approval_rate) over w - approval_rate) / nullif(count(*) over w - 1, 0) as peer_mean,
           avg(case when in_balanced_cohort = 1 then approval_rate end) over w as balanced_mean,
           avg(td_rate) over w as monthly_td
    from v_rate_eligible_05d
    window w as (partition by reporting_month)
)
select reporting_month, bank_id, bank_name, eligible_banks,
       round(100 * approval_rate, 4) as approval_pct,
       round(100 * bd_rate, 4) as bd_pct, round(100 * td_rate, 4) as td_pct,
       rank() over (partition by reporting_month order by approval_rate desc) as approval_rank,
       rank() over (partition by reporting_month order by approval_rate) as low_approval_rank,
       dense_rank() over (partition by reporting_month order by td_rate desc) as td_rank,
       dense_rank() over (partition by reporting_month order by bd_rate desc) as bd_rank,
       round(100 * (approval_rate - peer_mean), 4) as peer_gap_pp,
       round(100 * (approval_rate - balanced_mean), 4) as balanced_gap_pp,
       td_rate > monthly_td as above_monthly_td,
       round(100 * bd_rate / nullif(bd_rate + td_rate, 0), 4) as business_share_of_declines_pct,
       round(100 * td_rate / nullif(bd_rate + td_rate, 0), 4) as technical_share_of_declines_pct
from metrics
order by reporting_month, approval_rank, bank_id;

# Q27. How do each bank's three outcome rates change in points and relative terms?

select b.bank_id, b.bank_name, a.reporting_month as prior_month, b.reporting_month,
       b.in_balanced_cohort, count(*) over (partition by b.reporting_month) as matched_banks,
       round(100 * a.approval_rate, 4) as prior_approval_pct,
       round(100 * b.approval_rate, 4) as current_approval_pct,
       round(100 * (b.approval_rate - a.approval_rate), 4) as approval_change_pp,
       round(100 * (b.bd_rate - a.bd_rate), 4) as bd_change_pp,
       round(100 * (b.td_rate - a.td_rate), 4) as td_change_pp,
       round(100 * (b.approval_rate - a.approval_rate) / nullif(a.approval_rate, 0), 3) as relative_approval_pct,
       round(100 * (b.bd_rate - a.bd_rate) / nullif(a.bd_rate, 0), 3) as relative_bd_pct,
       round(100 * (b.td_rate - a.td_rate) / nullif(a.td_rate, 0), 3) as relative_td_pct,
       case when b.approval_rate > a.approval_rate
            then rank() over (partition by b.reporting_month order by b.approval_rate - a.approval_rate desc)
       end as improvement_rank,
       case when b.approval_rate < a.approval_rate
            then rank() over (partition by b.reporting_month order by b.approval_rate - a.approval_rate)
       end as deterioration_rank
from v_rate_eligible_05d as a
inner join v_rate_eligible_05d as b on b.bank_id = a.bank_id
    and b.reporting_month = date_add(a.reporting_month, interval 1 month)
order by b.reporting_month, b.approval_rate - a.approval_rate desc, b.bank_id;

# Q28. Which banks moved in the same direction for two consecutive monthly changes?

with history as (
    select bank_id, bank_name, reporting_month, approval_rate,
           lag(reporting_month, 2) over w as first_month,
           lag(approval_rate, 2) over w as first_rate, lag(approval_rate) over w as middle_rate
    from v_rate_eligible_05d
    window w as (partition by bank_id order by reporting_month)
)
select bank_id, bank_name, first_month, reporting_month,
       round(100 * first_rate, 4) as first_approval_pct,
       round(100 * middle_rate, 4) as middle_approval_pct,
       round(100 * approval_rate, 4) as latest_approval_pct,
       case when first_rate < middle_rate and middle_rate < approval_rate then 'up'
            when first_rate > middle_rate and middle_rate > approval_rate then 'down'
            else 'mixed_or_flat' end as direction
from history
where reporting_month = date_add(first_month, interval 2 month)
order by reporting_month, bank_id;

# Q29. How widely did April to May 2025 approval changes vary across the fixed cohort?

with changes as (
    select a.bank_id, 100 * (b.approval_rate - a.approval_rate) as change_pp
    from v_historical_05d as a
    inner join v_historical_05d as b on b.bank_id = a.bank_id
    where a.reporting_month = '2025-04-01' and b.reporting_month = '2025-05-01'
),
ordered as (
    select change_pp, row_number() over (order by change_pp, bank_id) as position_in_group,
           count(*) over () as banks
    from changes
)
select count(*) as paired_banks,
       round(min(change_pp), 2) as smallest_change_pp,
       round(avg(case when position_in_group in (floor((banks + 1) / 2), floor((banks + 2) / 2))
                      then change_pp end), 2) as median_change_pp,
       round(max(change_pp), 2) as largest_change_pp,
       round(stddev_pop(change_pp), 4) as change_sd_pp
from ordered;

# Q30. Which May 2025 changes repeated at the source precision of 0.01 percentage points?

with changes as (
    select round(100 * (b.approval_rate - a.approval_rate), 2) as change_pp
    from v_historical_05d as a
    inner join v_historical_05d as b on b.bank_id = a.bank_id
    where a.reporting_month = '2025-04-01' and b.reporting_month = '2025-05-01'
)
select change_pp, count(*) as banks,
       round(100.0 * count(*) / nullif(sum(count(*)) over (), 0), 2) as share_pct
from changes
group by change_pp
order by banks desc, change_pp;

# Compare observed endpoints only. Missing months prevent a continuous persistence claim.
# Q31. How many original panel banks exceed April and May at each observed follow-up?

select f.reporting_month as follow_up, count(f.bank_id) as matched_banks,
       sum(f.approval_rate > a.approval_rate) as above_april,
       sum(f.approval_rate > b.approval_rate) as above_may
from v_historical_05d as a
join v_historical_05d as b on a.bank_id = b.bank_id and b.reporting_month = '2025-05-01'
inner join v_rate_eligible_05d as f on f.bank_id = b.bank_id and f.reporting_month > b.reporting_month
where a.reporting_month = '2025-04-01'
group by f.reporting_month
order by follow_up;

# Q32. How do three-month approval and decline averages change for individual banks?

with trailing_rates as (
    select bank_id, bank_name, reporting_month,
           count(*) over w as observed_months, min(reporting_month) over w as first_month,
           avg(approval_rate) over w as mean_approval,
           avg(bd_rate) over w as mean_bd, avg(td_rate) over w as mean_td
    from v_rate_eligible_05d
    window w as (partition by bank_id order by reporting_month rows between 2 preceding and current row)
),
windows_checked as (
    select trailing_rates.*,
           observed_months = 3 and reporting_month = date_add(first_month, interval 2 month) as complete
    from trailing_rates
)
select bank_id, bank_name, reporting_month, complete,
       case when complete then round(100 * mean_approval, 4) end as approval_3m_pct,
       case when complete then round(100 * mean_bd, 4) end as bd_3m_pct,
       case when complete then round(100 * mean_td, 4) end as td_3m_pct,
       case when complete and lag(complete) over w
            then round(100 * (mean_approval - lag(mean_approval) over w), 4) end as rolling_change_pp
from windows_checked
window w as (partition by bank_id order by reporting_month)
order by bank_id, reporting_month;

# Q33. How does the average decline mix change each month within the balanced cohort?

with mix as (
    select reporting_month, count(nullif(bd_rate + td_rate, 0)) as contributing_banks,
           avg(bd_rate / nullif(bd_rate + td_rate, 0)) as bd_share,
           avg(td_rate / nullif(bd_rate + td_rate, 0)) as td_share
    from v_balanced_cohort_05d
    group by reporting_month
)
select reporting_month, contributing_banks,
       round(100 * bd_share, 4) as business_share_pct,
       round(100 * td_share, 4) as technical_share_pct,
       case when timestampdiff(month, lag(reporting_month) over w, reporting_month) = 1
            then round(100 * (td_share - lag(td_share) over w), 4) end as technical_mix_change_pp
from mix
window w as (order by reporting_month)
order by reporting_month;

# The three rates sum to about 100 percent. Their correlation partly reflects this arithmetic.
# Q34. How closely do approval and decline rates move together within each month?

select reporting_month, count(*) as banks,
       (avg(approval_rate * bd_rate) - avg(approval_rate) * avg(bd_rate)) /
           nullif(stddev_pop(approval_rate) * stddev_pop(bd_rate), 0) as corr_bd,
       (avg(approval_rate * td_rate) - avg(approval_rate) * avg(td_rate)) /
           nullif(stddev_pop(approval_rate) * stddev_pop(td_rate), 0) as corr_td
from v_balanced_cohort_05d
group by reporting_month
order by reporting_month;

# Q35. Which banks saw the technical share of declines rise from the previous month?

with mix as (
    select bank_id, bank_name, reporting_month,
           bd_rate / nullif(bd_rate + td_rate, 0) as bd_share,
           td_rate / nullif(bd_rate + td_rate, 0) as td_share
    from v_rate_eligible_05d
)
select b.bank_id, b.bank_name, a.reporting_month as prior_month, b.reporting_month,
       round(100 * a.td_share, 4) as prior_technical_share_pct,
       round(100 * b.bd_share, 4) as business_share_pct,
       round(100 * b.td_share, 4) as technical_share_pct,
       round(100 * (b.td_share - a.td_share), 4) as technical_mix_change_pp
from mix as a
inner join mix as b on b.bank_id = a.bank_id
    and b.reporting_month = date_add(a.reporting_month, interval 1 month)
where b.td_share > a.td_share
order by b.reporting_month, technical_mix_change_pp desc, b.bank_id;
