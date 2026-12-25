-- MySQL 8.0.16+ with enforced CHECK constraints. Run in a dedicated schema.
CREATE DATABASE IF NOT EXISTS autopay_radar CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
USE autopay_radar;

CREATE TABLE IF NOT EXISTS dim_bank (
    bank_id VARCHAR(32) PRIMARY KEY,
    bank_name VARCHAR(160) NOT NULL,
    CONSTRAINT ck_bank_label CHECK (CHAR_LENGTH(TRIM(bank_name)) > 0)
) ENGINE=InnoDB;

-- One calendar row per inventory month. This table alone establishes no source dates.
CREATE TABLE IF NOT EXISTS dim_date (
    month_start DATE PRIMARY KEY,
    month_code CHAR(7) NOT NULL UNIQUE,
    calendar_year SMALLINT GENERATED ALWAYS AS (YEAR(month_start)) STORED,
    month_number TINYINT GENERATED ALWAYS AS (MONTH(month_start)) STORED,
    CONSTRAINT ck_month_start CHECK (DAY(month_start) = 1),
    CONSTRAINT ck_month_code CHECK (
        month_code = CONCAT(YEAR(month_start), '-', LPAD(MONTH(month_start), 2, '0'))
    )
) ENGINE=InnoDB;

-- Grain is one physical active source record. An unresolved bank-month may repeat.
CREATE TABLE IF NOT EXISTS fact_execution (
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

    CONSTRAINT fk_bank FOREIGN KEY (bank_id) REFERENCES dim_bank(bank_id),
    CONSTRAINT fk_inventory_period FOREIGN KEY (filename_month) REFERENCES dim_date(month_code),
    CONSTRAINT fk_verified_period FOREIGN KEY (reporting_month) REFERENCES dim_date(month_start),
    CONSTRAINT uq_eligible UNIQUE (bank_id, eligible_month),
    CONSTRAINT uq_lineage UNIQUE (source_path, source_sheet, source_row),
    INDEX ix_status_period (validation_status, filename_month),
    CONSTRAINT ck_lineage CHECK (source_row > 0 AND CHAR_LENGTH(source_path) > 0
        AND CHAR_LENGTH(source_file) > 0 AND CHAR_LENGTH(source_sheet) > 0
        AND REGEXP_LIKE(record_id, '^[a-f0-9]{64}$') AND REGEXP_LIKE(source_hash, '^[a-f0-9]{64}$')),
    CONSTRAINT ck_flags CHECK (is_rate_eligible IN (0,1) AND in_balanced_cohort IN (0,1)
        AND structural_valid IN (0,1) AND numeric_valid IN (0,1) AND identity_valid IN (0,1)
        AND source_verified IN (0,1) AND volume_eligible IN (0,1) AND publication_ready IN (0,1)),
    CONSTRAINT ck_period CHECK (
        (source_verified = 0 AND reporting_month IS NULL AND date_status = 'unresolved')
        OR (source_verified = 1 AND reporting_month IS NOT NULL AND date_status = 'confirmed'
            AND heading_month IS NOT NULL AND heading_month = filename_month
            AND filename_month = CONCAT(YEAR(reporting_month), '-', LPAD(MONTH(reporting_month), 2, '0')))
    ),
    CONSTRAINT ck_ranges CHECK (approval_rate BETWEEN 0 AND 1 AND bd_rate BETWEEN 0 AND 1
        AND td_rate BETWEEN 0 AND 1 AND total_volume >= 0),
    CONSTRAINT ck_numeric CHECK (numeric_valid = 0 OR
        (approval_rate IS NOT NULL AND bd_rate IS NOT NULL AND td_rate IS NOT NULL
         AND total_volume IS NOT NULL AND ABS(approval_rate + bd_rate + td_rate - 1) <= 0.000200000001)),
    CONSTRAINT ck_status CHECK (is_rate_eligible = (validation_status = 'validated')
        AND (is_rate_eligible = 0 OR (structural_valid AND numeric_valid AND identity_valid AND source_verified))
        AND in_balanced_cohort <= is_rate_eligible),
    CONSTRAINT ck_volume CHECK (volume_eligible <= is_rate_eligible AND publication_ready <= volume_eligible
        AND ((volume_eligible = 0 AND total_attempts_est IS NULL)
             OR (volume_eligible = 1 AND volume_unit IN ('attempts','thousand','lakh','million','crore')
                 AND total_attempts_est IS NOT NULL AND total_attempts_est >= 0)))
) ENGINE=InnoDB;
