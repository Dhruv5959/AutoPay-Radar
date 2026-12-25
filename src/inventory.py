"""Read-only discovery. Hash excluded workbooks for custody, never load their sheets."""
import hashlib
import re

import pandas as pd

from .config import MONTHS, PERIODS, ROOT

MONTH_PATTERN = "|".join(m[:3] + "(?:" + m[3:] + ")?" for m in MONTHS)


def periods(text):
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()
    matches = re.findall(rf"\b(20\d\d) ({MONTH_PATTERN}|\d{{1,2}})\b", cleaned)
    matches += [(y, m) for m, y in re.findall(
        rf"\b({MONTH_PATTERN}) ((?:20)?\d{{2}})\b", cleaned)]
    result = set()
    for year, month in matches:
        number = int(month) if month.isdigit() else next(
            i for i, name in enumerate(MONTHS, 1) if name.startswith(month))
        if 1 <= number <= 12:
            result.add(f"20{year[-2:]}-{number:02}")
    return sorted(result)


def classify(path):
    name = re.sub("[^a-z0-9]", "", path.stem.lower())
    dates = periods(path.stem)
    month = dates[0] if len(dates) == 1 else ""
    if "registration" in name or "psp" in name:
        return month, "excluded_product"
    if not all(key in name for key in ("autopay", "remitter", "mandateexecution")):
        return month, "unrecognised_name"
    if not month:
        return "", "review_filename"
    if month not in PERIODS:
        return month, "outside_period"
    return month, "candidate" if path.suffix.lower() == ".xlsx" else "unsupported_format"


def inventory(root=ROOT):
    rows = []
    for folder in (root / "raw_data", root / "data/raw"):
        for path in sorted(folder.rglob("*"), key=lambda p: p.as_posix()):
            if (not path.is_file() or path.name.startswith("~$")
                    or path.suffix.lower() not in {".xlsx", ".xls", ".xlsb", ".xlsm"}):
                continue
            month, scope = classify(path)
            payload = path.read_bytes()
            rows.append((path.relative_to(root).as_posix(), path.name, len(payload),
                         hashlib.sha256(payload).hexdigest(), month, scope))
    frame = pd.DataFrame(rows, columns=["source_path", "source_file", "bytes", "source_hash",
                                       "filename_month", "scope"])
    frame["duplicate_hash"] = frame.source_hash.duplicated(keep=False)
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    frame.to_csv(reports / "data_inventory.csv", index=False)
    history = reports / "hash_history.csv"
    pairs = frame[["source_path", "source_hash"]]
    if history.exists():
        pairs = pd.concat([pd.read_csv(history, keep_default_na=False), pairs])
    pairs.drop_duplicates().to_csv(history, index=False)
    return frame


def missing(frame):
    return sorted(set(PERIODS) - set(frame.loc[frame.scope == "candidate", "filename_month"]))


if __name__ == "__main__":
    files = inventory()
    print(files.scope.value_counts().to_dict())
    print("Missing by filename", missing(files))
    print("Repeated hashes", files.loc[files.duplicate_hash, "source_file"].tolist())
