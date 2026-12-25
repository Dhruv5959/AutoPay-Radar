"""Build a conservative, editable crosswalk. Never overwrite a reviewed mapping."""
from hashlib import sha256
import re

import pandas as pd

from .extract import clean

BASE = ["bank_name_raw", "lookup_name", "bank_name", "bank_id", "mapping_status", "evidence"]
HISTORY = ["valid_from", "valid_through", "historical_notes", "evidence_source"]
FIELDS = BASE + HISTORY


def lookup(name):
    return clean(name).casefold()


def label_id(key):
    return "B-" + sha256(key.encode()).hexdigest()[:20] if key else ""


def map_banks(root, frame):
    reference = root / "data/reference/bank_mapping.csv"
    reference.parent.mkdir(parents=True, exist_ok=True)
    master = (pd.read_csv(reference, dtype=str, keep_default_na=False)
              if reference.exists() else pd.DataFrame(columns=FIELDS))
    if list(master.columns) == BASE:
        for column in HISTORY:
            master[column] = ""
    if list(master.columns) != FIELDS or master.bank_name_raw.duplicated().any():
        raise ValueError("Bank mapping requires the original schema and one entry per raw name")
    counts = frame.bank_name_raw.dropna().astype(str).value_counts()
    originals = sorted(name for name in counts.index if clean(name))
    new = []
    display = dict(zip(master.lookup_name, master.bank_name))
    for name in sorted(originals, key=lambda s: (s.isupper(), s)):
        display.setdefault(lookup(name), clean(name))
    for name in sorted(set(originals) - set(master.bank_name_raw)):
        key = lookup(name)
        new.append([name, key, display[key], label_id(key), "pending",
                    "Case and whitespace only. Verify institution and effective dates.", "", "",
                    "Await dated evidence", ""])
    master = pd.concat([master, pd.DataFrame(new, columns=FIELDS)], ignore_index=True)
    if not master.lookup_name.equals(master.bank_name_raw.map(lookup)):
        raise ValueError("Mapping lookup_name does not match the source spelling")
    verified = master.mapping_status.eq("verified")
    for col in ("valid_from", "valid_through"):
        dated = master.loc[master[col].ne(""), col]
        pd.to_datetime(dated, format="%Y-%m", errors="raise")
    if (master.valid_through.ne("") & master.valid_from.gt(master.valid_through)).any():
        raise ValueError("Reversed identity interval")
    checks = master.loc[verified, ["bank_id", "bank_name", "evidence"]]
    if (not master.mapping_status.isin(["pending", "verified"]).all()
            or checks.apply(lambda col: col.str.strip().eq("")).any().any()
            or checks.evidence.str.startswith("Case and whitespace only").any()
            or checks.groupby("bank_id").bank_name.nunique().gt(1).any()):
        raise ValueError("Invalid bank mapping status, inconsistent ID, or missing verification evidence")
    if new or not reference.exists():
        master.to_csv(reference, index=False)
    review = master[master.bank_name_raw.isin(originals)].copy()
    review["records"] = review.bank_name_raw.map(counts)
    review["possible_suffix_group"] = review.lookup_name.map(
        lambda key: re.sub(r"\s+(?:ltd\.?|limited)$", "", key))
    review.to_csv(root / "reports/bank_mapping_review.csv", index=False)
    result = frame.merge(master, how="left", on="bank_name_raw", validate="many_to_one")
    result["identity_valid"] = result.mapping_status.eq("verified") & result.bank_id.fillna("").ne("")
    if "filename_month" in result:
        result["identity_valid"] &= (
            (result.valid_from.eq("") | result.filename_month.ge(result.valid_from.fillna("")))
            & (result.valid_through.eq("") | result.filename_month.le(result.valid_through.fillna(""))))
    return master, result
