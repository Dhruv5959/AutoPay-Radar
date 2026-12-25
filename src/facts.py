"""Explicit data contracts shared by the files and local database."""
import pandas as pd
import pyarrow as pa

from .config import FIELDS, PERIODS, RATES
from .extract import COLUMNS

TEXT = pa.string()
FACT_SCHEMA = pa.schema([
    ("record_id", TEXT), ("bank_id", TEXT), ("bank_name_raw", TEXT), ("bank_name", TEXT),
    ("reporting_month", pa.date32()), ("reporting_month_raw", TEXT), ("heading_month", TEXT),
    ("filename_month", TEXT), ("total_volume_raw", TEXT), ("total_volume", pa.float64()),
    ("volume_unit", TEXT), ("total_attempts_est", pa.float64()),
    *[(field, pa.float64()) for field in RATES],
    *[(field + "_raw", TEXT) for field in RATES],
    ("source_path", TEXT), ("source_file", TEXT), ("source_sheet", TEXT),
    ("source_row", pa.int32()), ("source_hash", TEXT), ("validation_status", TEXT),
    *[(field, pa.bool_()) for field in ("structural_valid", "numeric_valid", "identity_valid",
                                        "source_verified", "is_analytics_eligible", "publication_ready")],
    ("rate_eligible", pa.bool_()), ("volume_eligible", pa.bool_()),
    ("version", TEXT), ("superseded_by_hash", TEXT), ("quality_issue_codes", TEXT)
])
RAW_SCHEMA = pa.schema([(name, pa.int32() if name == "source_row" else TEXT) for name in COLUMNS])


def table(frame, schema):
    data = frame.loc[:, schema.names].copy()
    for field in schema:
        if field.type == TEXT:
            data[field.name] = data[field.name].astype("string")
    return pa.Table.from_pandas(data, schema=schema, preserve_index=False, safe=True).replace_schema_metadata(None)


def consolidate(raw, validated):
    if "version" not in validated:
        validated = validated.assign(version="original", superseded_by_hash="")
    fact = table(validated, FACT_SCHEMA)
    source = table(raw, RAW_SCHEMA)
    if (fact.num_rows != source.num_rows or not fact["record_id"].equals(source["record_id"])
            or fact["record_id"].null_count):
        raise ValueError("Fact rows lost, repeated or reordered")
    return source, fact


def calendar(files, profile, validated):
    if "active" in profile:
        profile = profile[profile.active]
    result = pd.DataFrame({"period": PERIODS})
    result["month_start"] = pd.to_datetime(result.period, format="%Y-%m").dt.date
    for label, values in [
            ("files", files.loc[files.scope.eq("candidate"), "filename_month"]),
            ("headings", profile.heading_month),
            ("agreements", profile.loc[profile.heading_month.eq(profile.filename_month), "heading_month"]),
            ("verified_rows", validated.loc[validated.source_verified, "filename_month"]),
            ("eligible_rows", validated.loc[validated.rate_eligible, "filename_month"]),
            ("volume_eligible_rows", validated.loc[validated.volume_eligible, "filename_month"]),
            ("provisional", validated.loc[validated.validation_status.eq("provisional"), "filename_month"]),
            ("quarantined", validated.loc[validated.validation_status.eq("quarantined"), "filename_month"]),
            ("excluded", validated.loc[validated.validation_status.eq("excluded"), "filename_month"])]:
        result[label] = result.period.map(values.value_counts()).fillna(0).astype(int)
    return result
