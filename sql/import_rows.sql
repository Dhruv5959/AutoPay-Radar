-- MySQL Connector/Python templates for src.mysql_import.
-- Bind one dictionary per row inside the loader's transaction.
-- Generated columns and the five derived master fields stay out of the inserts.
INSERT INTO dim_bank (
    bank_id, bank_name
) VALUES (
    %(bank_id)s, %(bank_name)s
);

INSERT INTO dim_date (
    month_code, month_start
) VALUES (
    %(month_code)s, %(month_start)s
);

INSERT INTO fact_execution (
    record_id, bank_id, bank_name_raw, filename_month, heading_month, reporting_month,
    reporting_month_raw, date_status, approval_rate, bd_rate, td_rate, approval_rate_raw,
    bd_rate_raw, td_rate_raw, total_volume_raw, total_volume, volume_unit,
    total_attempts_est, validation_status, is_rate_eligible, in_balanced_cohort,
    structural_valid, numeric_valid, identity_valid, source_verified, volume_eligible,
    publication_ready, quality_issue_codes, source_path, source_file, source_sheet,
    source_row, source_hash, version, superseded_by_hash
) VALUES (
    %(record_id)s, %(bank_id)s, %(bank_name_raw)s, %(filename_month)s, %(heading_month)s,
    %(reporting_month)s, %(reporting_month_raw)s, %(date_status)s, %(approval_rate)s,
    %(bd_rate)s, %(td_rate)s, %(approval_rate_raw)s, %(bd_rate_raw)s, %(td_rate_raw)s,
    %(total_volume_raw)s, %(total_volume)s, %(volume_unit)s, %(total_attempts_est)s,
    %(validation_status)s, %(is_rate_eligible)s, %(in_balanced_cohort)s,
    %(structural_valid)s, %(numeric_valid)s, %(identity_valid)s, %(source_verified)s,
    %(volume_eligible)s, %(publication_ready)s, %(quality_issue_codes)s, %(source_path)s,
    %(source_file)s, %(source_sheet)s, %(source_row)s, %(source_hash)s, %(version)s,
    %(superseded_by_hash)s
);
