"""Replay hash-bound reviews offline. Only accepted versions enter active comparisons."""
import hashlib

import pandas as pd

from .config import PERIODS
from .extract import read_file, COLUMNS
from .inventory import classify

MANIFEST = ["period", "original_path", "original_hash", "evidence_path", "evidence_hash",
            "reference", "access_date", "decision", "reason"]


def apply_evidence(root, files, profiles, raw):
    path = root / "data/reference/official_downloads.csv"
    manifest = (pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists()
                else pd.DataFrame(columns=MANIFEST))
    if (list(manifest.columns) != MANIFEST or manifest.period.duplicated().any()
            or manifest.original_path.duplicated().any() or manifest.evidence_path.duplicated().any()
            or manifest.apply(lambda col: col.str.strip().eq("")).any().any()):
        raise ValueError("Invalid or duplicated official download review")
    pd.to_datetime(manifest.access_date, format="%Y-%m-%d", errors="raise")
    additions, tables, records, superseded = [], [], [], {}
    for entry in manifest.itertuples():
        original = files.loc[files.source_path.eq(entry.original_path)]
        if (len(original) != 1 or original.iloc[0].source_hash != entry.original_hash
                or original.iloc[0].filename_month != entry.period or entry.period not in PERIODS):
            raise ValueError("Original file missing or changed. Review the manifest before proceeding.")
        evidence = (root / entry.evidence_path).resolve()
        if (not evidence.is_relative_to((root / "data/evidence").resolve())
                or classify(evidence) != (entry.period, "candidate")
                or hashlib.sha256(evidence.read_bytes()).hexdigest() != entry.evidence_hash):
            raise ValueError(f"Evidence path, period or hash mismatch for {entry.period}")
        if entry.decision == "hold":
            continue
        same = entry.evidence_hash == entry.original_hash
        if entry.decision != ("confirm" if same else "replace"):
            raise ValueError("Review decision inconsistent with file hashes")
        if same:
            observed = profiles.loc[profiles.source_path.eq(entry.original_path)]
            if len(observed) != 1 or observed.iloc[0].heading_month != entry.period:
                raise ValueError("Cannot confirm a disputed heading")
            continue
        new = dict(source_path=entry.evidence_path, source_hash=entry.evidence_hash,
                   source_file=evidence.name, filename_month=entry.period, bytes=evidence.stat().st_size,
                   scope="candidate", duplicate_hash=False)
        profile, rows = read_file(root, pd.Series(new))
        if len(profile) != 1 or profile[0]["file_codes"] or len(rows) != 50:
            raise ValueError("A replacement requires a complete execution table and matching heading")
        additions.append(new)
        tables.extend(profile)
        records.extend(rows)
        superseded[entry.original_path] = entry.evidence_hash
    if records:
        files = pd.concat([files, pd.DataFrame(additions)], ignore_index=True)
        profiles = pd.concat([profiles, pd.DataFrame(tables)], ignore_index=True)
        raw = pd.concat([raw, pd.DataFrame(records, columns=COLUMNS, dtype=object)], ignore_index=True)
    files = files.copy()
    files.loc[files.source_path.isin(superseded), "scope"] = "superseded"
    profiles["active"] = ~profiles.source_path.isin(superseded)
    # A misfiled copy is still quarantined. It cannot invalidate a separately
    # authenticated version if the other file explicitly declares that same date.
    profiles["misfiled_copy"] = False
    for item in manifest[manifest.decision.ne("hold")].itertuples():
        copy = (profiles.source_hash.eq(item.evidence_hash)
                & profiles.heading_month.eq(item.period)
                & profiles.filename_month.ne(item.period))
        profiles.loc[copy, "misfiled_copy"] = True
    raw["superseded_by_hash"] = raw.source_path.map(superseded).fillna("")
    raw["version"] = raw.source_path.isin(manifest.evidence_path).map({True: "replacement", False: "original"})
    return files, profiles, raw, manifest


def attach_review(review, manifest):
    """Derive the official attestation only from independently checked files."""
    review = review.copy()
    for entry in manifest.itertuples():
        path = entry.evidence_path if entry.decision == "replace" else entry.original_path
        mask = review.source_path.eq(path) & review.source_hash.eq(entry.evidence_hash)
        if entry.decision == "hold":
            review.loc[review.source_path.eq(path), ["verified_month", "source_evidence"]] = ""
            continue
        if mask.sum() != 1:
            raise ValueError("Cannot link the official review")
        review.loc[mask, "verified_month"] = entry.period
        review.loc[mask, "source_evidence"] = f"{entry.reference} {entry.access_date} {entry.evidence_path}"
    return review
