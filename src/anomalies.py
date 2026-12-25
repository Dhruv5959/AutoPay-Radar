"""Compare all members of each group without choosing a winner."""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json

import pandas as pd

from .config import RATES


def signature(group, display=False):
    """Order-independent multiset. Include repeated banks, omit ranks and filenames."""
    if not group.numeric_valid.all() or group.bank_id.isna().any():
        return ""
    entries = []
    for row in group.itertuples():
        volume = Decimal(str(row.total_volume))
        if display:
            volume = volume.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        entries.append((row.bank_id, str(volume.normalize()), row.approval_rate,
                        row.bd_rate, row.td_rate))
    return sha256(json.dumps(sorted(entries)).encode()).hexdigest()


def anomalies(frame, profile):
    if "active" in profile and (~profile.active | profile.misfiled_copy).any():
        keep = profile.active & ~profile.misfiled_copy
        active = profile[keep]
        mask = frame.source_path.isin(active.source_path)
        current, checked = anomalies(frame[mask].reset_index(drop=True), active.copy())
        result = frame.copy()
        result["duplicate_codes"] = result.record_id.map(
            current.set_index("record_id").duplicate_codes).fillna("SUPERSEDED")
        copies = profile.loc[profile.active & profile.misfiled_copy, "source_path"]
        result.loc[result.source_path.isin(copies), "duplicate_codes"] = "DUPLICATE_FILE|MISFILED_COPY"
        return result, pd.concat([checked, profile[~keep]]).sort_index()
    audit = profile.copy()
    frame = frame.copy()
    tags = [[] for _ in range(len(frame))]
    audit["full_signature"] = ""
    audit["display_signature"] = ""
    for (path, sheet), group in frame.groupby(["source_path", "source_sheet"]):
        mask = audit.source_path.eq(path) & audit.sheet.eq(sheet)
        audit.loc[mask, "full_signature"] = signature(group)
        audit.loc[mask, "display_signature"] = signature(group, display=True)

    def mark(mask, code):
        for i in frame.index[mask]:
            tags[i].append(code)

    for field, code in [("source_hash", "DUPLICATE_FILE"), ("heading_month", "SHARED_HEADING"),
                        ("filename_month", "MULTIPLE_FILES_FOR_MONTH"),
                        ("full_signature", "IDENTICAL_DATASET"),
                        ("display_signature", "MATCH_AT_2DP")]:
        repeated = audit[field].fillna("").ne("") & audit[field].duplicated(keep=False)
        if field == "display_signature":
            repeated &= audit.groupby(field).full_signature.transform("nunique").gt(1)
        mark(frame.source_path.isin(audit.loc[repeated, "source_path"]), code)
    for field in ("header_map", "header_row"):
        common = audit[field].mode()
        if len(common):
            changed = ~audit[field].isin(common) if len(common) == 1 else audit[field].notna()
            mark(frame.source_path.isin(audit.loc[changed, "source_path"]), "LAYOUT_CHANGE")

    # Compare within the claimed month, even when the official date is unresolved.
    mark(frame.duplicated(["filename_month", "cells_json"], keep=False), "EXACT_RAW_ROW")
    keys = ["filename_month", "bank_id"]
    duplicates = frame[frame.duplicated(keys, keep=False) & frame.bank_id.notna()]
    for _, group in duplicates.groupby(keys):
        metrics = group[["total_volume", *RATES]]
        if metrics.isna().any().any():
            metrics = group[[f + "_raw" for f in ("total_volume", *RATES)]]
        code = "CONFLICTING_BANK_MONTH" if len(metrics.drop_duplicates()) > 1 else "DUPLICATE_BANK_MONTH"
        for i in group.index:
            tags[i].append(code)
            if group.bank_name_raw.nunique() > 1:
                tags[i].append("MAPPED_DUPLICATE")
    frame["duplicate_codes"] = ["|".join(sorted(set(row))) for row in tags]
    return frame, audit
