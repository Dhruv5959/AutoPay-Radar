"""Capture workbook evidence before interpreting cell values."""
import hashlib
from io import BytesIO
import json
import re
import unicodedata
from zipfile import ZipFile
from xml.etree import ElementTree

import openpyxl
import pandas as pd

from .config import FIELDS, PERIODS, ROOT
from .inventory import inventory, periods

ALIASES = {"srno": "serial", "serialno": "serial", "remitterbank": "bank_name",
           "totalvolume": "total_volume", "approved": "approval_rate",
           "approval": "approval_rate", "bd": "bd_rate", "td": "td_rate"}
LINEAGE = ["record_id", "source_path", "source_file", "source_hash", "source_sheet",
           "source_row", "filename_month", "reporting_month_raw", "heading_month", "file_codes"]
COLUMNS = LINEAGE + [f"{field}_{suffix}" for field in FIELDS for suffix in ("raw", "type", "format")] + ["cells_json"]


def clean(value):
    if value is None:
        return ""
    return " ".join(unicodedata.normalize("NFKC", str(value)).replace("\u200b", "")
                    .replace("\ufeff", "").split())


def header(value):
    return ALIASES.get(re.sub("[^a-z]", "", clean(value).casefold()))


def tables(book):
    for sheet in book:
        sheet.reset_dimensions()
        rows = [(i, list(row)) for i, row in enumerate(sheet.rows, 1)
                if any(clean(c.value) for c in row)]
        for offset, (number, row) in enumerate(rows):
            names = [header(c.value) for c in row]
            if len(set(names) - {None}) < 3:
                continue
            title = " ".join(str(c.value) for _, cells in rows[:offset] for c in cells
                             if clean(c.value))
            product = clean(title).casefold()
            if any(word in product for word in ("registration", "psp")):
                break
            confirmed = all(word in product for word in ("autopay", "remitter", "execution"))
            yield sheet.title, number, names, title, confirmed, rows[offset + 1:]
            break


def read_file(root, file, periods_allowed=PERIODS):
    data = (root / file.source_path).read_bytes()
    if hashlib.sha256(data).hexdigest() != file.source_hash:
        raise RuntimeError(f"Source changed during run: {file.source_path}")
    profile = dict(source_path=file.source_path, filename_month=file.filename_month,
                   source_hash=file.source_hash, records=0, file_codes="")
    # The library supplies a current timestamp for missing properties. Read only stored metadata.
    with ZipFile(BytesIO(data)) as archive:
        if "docProps/core.xml" in archive.namelist():
            core = ElementTree.fromstring(archive.read("docProps/core.xml"))
            for label in ("created", "modified"):
                profile[label] = core.findtext(".//{*}" + label, "")
    book = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=False)
    records = []
    try:
        profile["sheets"] = json.dumps(book.sheetnames)
        options = list(tables(book))
        selected = [table for table in options if table[4]] or options
        if not selected:
            profile["file_codes"] = "NO_EXECUTION_TABLE"
            return [profile], []
        profiles = []
        for sheet, number, names, title, confirmed, rows in selected:
            indices = {field: names.index(field) for field in FIELDS if names.count(field) == 1}
            absent = sorted(set(FIELDS) - indices.keys())
            dates = periods(title)
            month = dates[0] if len(dates) == 1 else ""
            codes = []
            if not confirmed:
                codes.append("UNCONFIRMED_TABLE")
            if len(selected) > 1:
                codes.append("MULTIPLE_TABLES")
            if absent:
                codes.append("MISSING_OR_DUPLICATE_HEADER")
            if any(clean(c.value) for _, row in rows for i, c in enumerate(row)
                   if i >= len(names) or names[i] is None):
                codes.append("UNEXPECTED_COLUMN")
            if not month or month not in periods_allowed:
                codes.append("UNVERIFIED_HEADING")
            elif month != file.filename_month:
                codes.append("MONTH_MISMATCH")
            if len(rows) != 50:
                codes.append("UNEXPECTED_ROW_COUNT")
            count_blank = 0
            for row_num, row in rows:
                key = [file.source_path, file.source_hash, sheet, row_num]
                record = dict(zip(LINEAGE, [
                    hashlib.sha256(json.dumps(key).encode()).hexdigest(),
                    file.source_path, file.source_file, file.source_hash, sheet, row_num,
                    file.filename_month, title, month, "|".join(codes)], strict=True))
                for field, index in indices.items():
                    if index < len(row):
                        cell = row[index]
                        record[field + "_raw"] = cell.value
                        record[field + "_type"] = cell.data_type
                        record[field + "_format"] = cell.number_format
                    count_blank += not clean(record.get(field + "_raw"))
                record["cells_json"] = json.dumps(
                    [[c.value, c.data_type, c.number_format] for c in row],
                    ensure_ascii=False, default=str)
                records.append(record)
            profiles.append(dict(profile, sheet=sheet, header_row=number, title=title,
                                 heading_month=month, header_map=json.dumps(indices, sort_keys=True),
                                 missing_or_repeated="|".join(absent), records=len(rows),
                                 blank_cells=count_blank, file_codes="|".join(codes)))
    finally:
        book.close()
    return profiles, records


def extract(root=ROOT):
    files = inventory(root)
    profiles, batches = [], []
    for file in files[files.scope == "candidate"].itertuples():
        try:
            sheets, rows = read_file(root, file)
        except Exception as exc:
            raise RuntimeError(f"Could not read {file.source_path}: {exc}") from exc
        profiles.extend(sheets)
        if rows:
            batches.append(pd.DataFrame(rows, columns=COLUMNS, dtype=object))
    audit = pd.DataFrame(profiles)
    for name in ("created", "modified", "sheet", "header_row", "title", "heading_month",
                 "header_map", "missing_or_repeated", "blank_cells"):
        if name not in audit:
            audit[name] = ""
    audit.to_csv(root / "reports/file_profiles.csv", index=False)
    if not batches:
        raise ValueError("No readable execution records. Check inventory and profiles.")
    raw = pd.concat(batches, ignore_index=True)
    if raw.record_id.duplicated().any() or len(raw) != audit.records.sum():
        raise ValueError("Raw row reconciliation failed")
    return files, audit, raw


if __name__ == "__main__":
    _, profile, raw = extract()
    print(profile[["filename_month", "heading_month", "records", "file_codes"]].sort_values("filename_month"))
    print(len(raw), "records")
