"""Separate row integrity from source evidence and permission to publish."""
import pandas as pd

from .config import PERIODS
from .extract import clean

KEY = ["source_path", "source_hash"]
EVIDENCE = ["verified_month", "source_evidence", "unit", "unit_evidence", "reuse_evidence"]
# Only these explicitly documented scales can generate estimates.
SCALES = {"attempts": 1, "thousand": 1000, "lakh": 100000, "million": 1000000, "crore": 10000000}


def source_review(root, files):
    path = root / "data/reference/source_review.csv"
    review = (pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists()
              else pd.DataFrame(columns=KEY + EVIDENCE))
    if list(review.columns) != KEY + EVIDENCE or review.duplicated(KEY).any():
        raise ValueError("Review requires one entry per source path and hash")
    current = files.loc[files.scope.eq("candidate"), KEY].copy()
    for col in EVIDENCE:
        current[col] = ""
    updated = pd.concat([review, current], ignore_index=True).drop_duplicates(KEY)
    if len(updated) != len(review):
        updated.to_csv(path, index=False)
    for col in EVIDENCE:
        updated[col] = updated[col].map(clean)
    for col in ("source_evidence", "unit_evidence", "reuse_evidence"):
        if updated[col].str.casefold().isin(["pending", "unknown", "unverified", "no", "none", "n/a", "denied"]).any():
            raise ValueError(f"Use blank {col} until verified")
    if not updated.unit.isin(["", "unknown", *SCALES]).all():
        raise ValueError("Unsupported volume unit in source_review.csv")
    return updated


def validate(frame, review, periods_allowed=PERIODS):
    d = frame.merge(review, on=KEY, how="left", validate="many_to_one")
    d[EVIDENCE] = d[EVIDENCE].fillna("")
    lineage = (d.source_row.gt(0) & d.source_hash.str.fullmatch("[0-9a-f]{64}")
               & d.record_id.str.fullmatch("[0-9a-f]{64}") & ~d.record_id.duplicated(keep=False)
               & d[["source_path", "source_file", "source_sheet"]].apply(
                   lambda col: col.map(clean).ne("")).all(axis=1))
    if not lineage.all():
        raise ValueError("Missing or repeated source lineage")
    bank_present = d.bank_name_raw.map(lambda name: isinstance(name, str) and bool(clean(name)))
    bank_present &= d.bank_name_type.eq("s") | d.bank_name_type.eq("inlineStr")
    d["structural_valid"] = bank_present & ~d.file_codes.str.contains(
        "MISSING_OR_DUPLICATE_HEADER|UNCONFIRMED_TABLE|MULTIPLE_TABLES")
    agreed = d.filename_month.isin(periods_allowed) & d.filename_month.eq(d.heading_month)
    excluded = d.duplicate_codes.eq("SUPERSEDED")
    d["source_verified"] = (agreed & d.verified_month.eq(d.heading_month)
                            & d.source_evidence.ne("") & d.file_codes.eq("") & ~excluded)
    d["reporting_month"] = pd.to_datetime(
        d.verified_month.where(d.source_verified), format="%Y-%m", errors="raise")
    unit_ok = d.unit.isin(SCALES) & d.unit_evidence.ne("")
    d["volume_unit"] = d.unit.where(unit_ok, "unknown")
    hard = ~d.structural_valid | ~d.numeric_valid | ~agreed | d.file_codes.ne("") | d.duplicate_codes.ne("")
    d["rate_eligible"] = (~hard & d.identity_valid & d.source_verified & d.reporting_month.notna())
    d["volume_eligible"] = d.rate_eligible & unit_ok
    d["total_attempts_est"] = (d.total_volume * d.volume_unit.map(SCALES)).where(d.volume_eligible)
    d["is_analytics_eligible"] = d.rate_eligible
    d["publication_ready"] = d.volume_eligible & d.reuse_evidence.ne("")
    d["validation_status"] = "provisional"
    d.loc[hard, "validation_status"] = "quarantined"
    d.loc[excluded, "validation_status"] = "excluded"
    d.loc[d.is_analytics_eligible, "validation_status"] = "validated"
    codes = d.file_codes + "|" + d.numeric_codes + "|" + d.duplicate_codes
    for invalid, code in [(~bank_present, "INVALID_BANK_NAME"), (~d.identity_valid, "UNVERIFIED_BANK"),
                          (~d.source_verified, "UNVERIFIED_SOURCE"), (~unit_ok, "UNKNOWN_UNIT"),
                          (d.reuse_evidence.eq(""), "REUSE_PENDING")]:
        codes.loc[invalid] += "|" + code
    d["quality_issue_codes"] = codes.map(lambda s: "|".join(sorted(set(s.split("|")) - {""})))
    good = d[d.is_analytics_eligible]
    if (good.duplicated(["bank_id", "reporting_month"]).any()
            or len(d) != len(frame) or set(d.record_id) != set(frame.record_id)):
        raise ValueError("Business key or record disposition reconciliation failed")
    return d
