"""Build the local November release from locked sources with python -m src.phase06e.

The prior release supplies the reviewed historical decisions. Only the three
explicitly approved transcriptions and the November download can enter here.
"""
import json
from decimal import Decimal
from urllib.parse import urlparse, parse_qs

import duckdb
import pandas as pd

from .anomalies import anomalies
from .banks import lookup, map_banks
from .config import ROOT, PERIODS, RATES, MONTHS
from .extract import read_file
from .master import STEM, SLICES, DEFINITIONS, ISSUES, DEFAULT_ISSUE, prepare, workbook
from .master_checks import reconcile_exports
from .mysql_audit import check
from .recovery import digest, displayed
from .transform import numeric
from .validate import validate, KEY, EVIDENCE

OLD = ROOT / "releases/06D"
V = ROOT / "releases/06E"
D = V / "data/processed"
E = V / "data/evidence"
R = V / "reports"
A = R / "analytical_outputs"
NOV = "2026-11"
CALENDAR = (*PERIODS, NOV)
WEB = {"2026-02": "AutoPay_February_2026.xlsx", "2026-05": "AutoPay_May_2026_Screenshot.xlsx",
       "2026-07": "AutoPay_July_2026.xlsx"}
ALT = "OFFICIAL_WEBSITE_TRANSCRIPTION"
BOOK = "OFFICIAL_WORKBOOK"
XLS = V / "excel" / (STEM + "_v4.xlsx")
RBI = "https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=3657"
SITE = "https://www.npci.org.in/product/ecosystem-statistics/autopay"


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def verify_lock():
    for lock in [V / "data/evidence_lock.json", ROOT / "data/reference/phase06d_hashes.json"]:
        for path, fingerprint in read_json(lock).items():
            check(digest(ROOT / path) == fingerprint, "Changed evidence " + path)


def verify_table(month, table, path):
    """Compare serial, label and all four displayed values for every rank."""
    page = read_json(E / (month + ".json"))
    selector = urlparse(page["selector"])
    params = parse_qs(selector.query)
    short = MONTHS[int(month[-2:]) - 1][:3].title()
    check(selector.hostname == "www.npci.org.in" and page["url"] == SITE and
          page["header"] == "AutoPay Remitter Banks - Mandate Execution" and
          all(params[k] == [v] for k, v in dict(product_name="AutoPay", tab_name="top50-remitter",
              year="2026", month=short, type_name="execution", page_no="1", size="50").items()), month)
    expected = displayed(page["rows"])
    if month in WEB:
        saved = read_json(ROOT / "data/evidence/phase06d" / (month + ".json"))
        check(saved["url"] == SITE and f"Mandate Execution\n{short}\n2026\nDownload" in saved["header"]
              and displayed(saved["rows"]) == expected, "Earlier website evidence differs")
    elif month == NOV:
        check(page["file"] == "https://www.npci.org.in/uploads/" + path.name and
              digest(path) == "475f3c8670fb74aa8304a874ae3236acf84949f7ec94082018e28678fd600339",
              "Unrecognized download")
    check(table.numeric_valid.all() and table.serial_raw.tolist() == list(range(1, 51)), month)
    for row in table.itertuples():
        name, volume, *rates = expected[row.serial_raw]
        check(lookup(row.bank_name_raw) == name, "Wrong bank at " + row.record_id)
        if month in WEB:
            # Require equality at the published precision, without filling hidden digits.
            check(Decimal(str(row.total_volume_raw)) == volume and
                  [Decimal(str(getattr(row, k + "_raw"))) * 100 for k in RATES] == rates, row.record_id)
        else:
            source = page["rows"][row.serial_raw - 1]
            check(Decimal(str(row.total_volume_raw)) == Decimal(source[2]) and
                  [Decimal(str(getattr(row, k + "_raw")).rstrip("%")) for k in RATES] == rates, row.record_id)
    return page


def sources():
    prior = pd.read_csv(OLD / "reports/source_verification_register.csv",
                        keep_default_na=False).set_index("filename_month")
    records, profiles, register = [], [], []
    for month in CALENDAR:
        old = prior.loc[month] if month != NOV else None
        if month in WEB:
            path = ROOT / "data/manual_source_verification" / WEB[month]
        elif month == NOV:
            path = E / "AUTOPAY_Top_50_remitter_banks_2026_Nov_Mandate_Execution_f6efaeefd3.xlsx"
        else:
            path = ROOT / old.source_path
            check(old.source_verification_status == "verified_period" and
                  old.verified_reporting_month == month and old.source_hash == digest(path), month)
        file = dict(source_path=path.relative_to(ROOT).as_posix(), source_file=path.name,
                    source_hash=digest(path), filename_month=month)
        profile, rows = read_file(ROOT, pd.Series(file), CALENDAR)
        check(len(profile) == 1 and profile[0]["heading_month"] == month, month)
        info = profile[0]
        notes = ""
        if month in WEB:
            check(info["file_codes"] == "UNEXPECTED_ROW_COUNT" and len(rows) == 52 and
                  rows[51]["serial_raw"].startswith("Transcribed from supplied NPCI screenshots") and
                  all(isinstance(r["serial_raw"], str) and
                      all(r.get(c + "_raw") is None for c in ["bank_name", "total_volume", *RATES])
                      for r in rows[50:]), "Unexpected footer")
            notes = " | ".join(r["serial_raw"] for r in rows[50:])
            rows = rows[:50]
            info.update(file_codes="", records=50)
            for r in rows:
                r["file_codes"] = ""
        check(not info["file_codes"] and len(rows) == 50, file["source_path"])
        batch = numeric(pd.DataFrame(rows))
        if month in WEB or month == NOV:
            page = verify_table(month, batch, path)
            evidence = (E / (month + ".json")).relative_to(ROOT).as_posix()
            url = page["selector"] if month in WEB else page["file"]
            date = page["utc"][:10]
            action = "Matched 50 labels and 200 fields with NPCI execution. " + (
                "Use displayed precision only." if month in WEB else "Original download retained.")
        else:
            evidence = "releases/06D/reports/source_verification_register.csv"
            url, date, action = old.source_url_or_reference, old.access_date, old.resolution_action
        register.append(dict(**file, workbook_month=info["heading_month"], verified_month=month,
            source_type=ALT if month in WEB else BOOK, source_evidence=evidence,
            evidence_hash=digest(ROOT / evidence), source_url=url, access_date=date,
            prior_evidence=f"data/evidence/phase06d/{month}.json" if month in WEB else "",
            previous_hash=old.source_hash if old is not None else "",
            source_verification_status="verified_period", resolution_action=action, notes=notes,
            unit="", unit_evidence="", reuse_evidence=""))
        records.append(batch)
        profiles.append(info)
    return pd.concat(records, ignore_index=True), pd.DataFrame(profiles), pd.DataFrame(register)


def identity_review(raw, prior):
    mapping = pd.read_csv(ROOT / "data/reference/bank_mapping.csv", keep_default_na=False)
    lists = {}
    for key in ["Mandate", "Top"]:
        evidence = read_json(E / f"identity-{key}.json")
        check("year=2026&month=Nov" in evidence["selector"], key)
        lists[key] = [lookup(row[0]) for row in evidence["names"]]
    decisions = []
    for row in raw[raw.filename_month.eq(NOV)].itertuples():
        name = lookup(row.bank_name_raw)
        matches = mapping[mapping.bank_name_raw.eq(row.bank_name_raw)]
        check(len(matches) == 1, "Unreviewed November spelling")
        m = matches.iloc[0]
        history = prior[prior.identity_valid & prior.bank_id.eq(m.bank_id) &
                        prior.bank_name_raw.map(lookup).eq(name)]
        months = [month for month in ["2026-09", "2026-10"] if history.filename_month.eq(month).sum() == 1]
        support = [f"identity-{key}.json" for key, names in lists.items() if names.count(name) == 1]
        if name == "jana small finance bank":
            support.append(RBI + " | Small Finance Banks #9, Jana Small Finance Bank Limited, reviewed 2026-12-28")
        extend = (m.mapping_status == "verified" and m.valid_through == "2026-10" and
                  mapping[mapping.lookup_name.eq(name)].bank_id.nunique() == 1 and
                  len(months) == 2 and bool(support))
        if extend:
            index = matches.index[0]
            mapping.loc[index, "valid_through"] = NOV
            mapping.loc[index, "historical_notes"] += " | November execution continuity reviewed in november_identity.csv"
            mapping.loc[index, "evidence_source"] += " | " + " | ".join(support)
        decisions.append(dict(record_id=row.record_id, bank_name_raw=row.bank_name_raw, bank_id=m.bank_id,
            previous_status=m.mapping_status, previous_end=m.valid_through, supported_months=" ".join(months),
            independent_name_evidence=" | ".join(support), extended=extend,
            decision="Prior verified ID, unique label, consecutive execution evidence and corroboration"
            if extend else "Hold. Name recurrence cannot resolve historical entity or effective-date ambiguity."))
    return mapping, pd.DataFrame(decisions)


def build():
    verify_lock()
    for folder in [R, D, V / "data/reference", XLS.parent]:
        folder.mkdir(exist_ok=True, parents=True)
    old = pd.read_parquet(OLD / "data/processed/fact_execution.parquet")
    prior = old[old.validation_status.ne("excluded")]
    for path, sha in old[["source_path", "source_hash"]].drop_duplicates().values:
        check(digest(ROOT / path) == sha, path)
    raw, profiles, register = sources()
    mapping, decisions = identity_review(raw, prior)
    mapping.to_csv(V / "data/reference/bank_mapping.csv", index=False)
    mapping, mapped = map_banks(V, raw)
    tagged, audit = anomalies(mapped, profiles)
    current = validate(tagged, register[KEY + EVIDENCE], CALENDAR)
    retained = prior[~prior.filename_month.isin(WEB)]
    check(len(retained) == 950 and retained.rate_eligible.sum() == 857, "06D baseline")
    fresh = current.set_index("record_id").loc[retained.record_id]
    fields = ["bank_id", "bank_name", "identity_valid", "structural_valid", "numeric_valid",
              "source_verified", "validation_status", "rate_eligible", "quality_issue_codes",
              "total_volume", *RATES]
    pd.testing.assert_frame_equal(fresh[fields], retained.set_index("record_id")[fields], check_exact=True)
    new = current[~current.record_id.isin(retained.record_id)].copy()
    check(len(new) == 200 and new.source_verified.all() and new.duplicate_codes.eq("").all()
          and new.numeric_valid.all() and not new[["volume_eligible", "publication_ready"]].any().any(),
          "Unresolved incoming rows")
    new["reporting_month"] = new.reporting_month.dt.date
    new["source_row"] = new.source_row.astype(old.source_row.dtype)
    new["version"] = new.filename_month.isin(WEB).map({True: "replacement", False: "original"})
    new["superseded_by_hash"] = ""
    for field in ["total_volume", *RATES]:
        new[field + "_raw"] = new[field + "_raw"].map(str)
    replace = old.filename_month.isin(WEB) & old.validation_status.ne("excluded")
    check(replace.sum() == 150 and old.loc[replace, "validation_status"].eq("quarantined").all(),
          "Only the three conflicting files may be superseded")
    archive = old.copy()
    archive.loc[replace, "validation_status"] = "excluded"
    archive.loc[replace, "quality_issue_codes"] += "|SUPERSEDED"
    archive.loc[replace, "superseded_by_hash"] = archive.loc[replace, "filename_month"].map(
        register.set_index("filename_month").source_hash)
    facts = pd.concat([archive, new[old.columns]], ignore_index=True)
    frame = prepare(facts)
    active = frame[frame.validation_status.ne("excluded")].reset_index(drop=True)
    check(active.groupby("filename_month").size().to_dict() == dict.fromkeys(CALENDAR, 50)
          and active.source_verified.all() and active.reporting_month.nunique() == len(CALENDAR), "Calendar")
    changes = frame[["record_id", "filename_month", "source_path", "source_row", "bank_name_raw",
                     "validation_status", "rate_eligible", "quality_issue_codes", "superseded_by_hash"]].copy()
    changes["previous_status"] = changes.record_id.map(old.set_index("record_id").validation_status).fillna("new")
    changes["transition"] = changes.previous_status + " -> " + changes.validation_status
    counts = active.groupby("filename_month").agg(active_rows=("record_id", "size"),
        verified_rows=("source_verified", "sum"), rate_eligible_rows=("rate_eligible", "sum"),
        volume_eligible_rows=("volume_eligible", "sum"), publication_ready=("publication_ready", "sum"))
    counts = counts.join(pd.crosstab(frame.filename_month, frame.validation_status)).drop(columns="validated")
    counts["prior_eligible"] = prior.groupby("filename_month").rate_eligible.sum()
    coverage = register[["filename_month", "workbook_month", "source_type", "source_verification_status",
                         "resolution_action"]].join(counts, on="filename_month")
    issues = frame[["record_id", "filename_month", "source_row", "source_sheet", "source_path"]].copy()
    issues["issue_code"] = frame.quality_issue_codes.str.split("|", regex=False)
    issues["resolution_status"] = frame.validation_status.eq("excluded").map({True: "Archived", False: "Open"})
    issues = issues.explode("issue_code", ignore_index=True)
    guidance = issues.issue_code.map(lambda code: ISSUES.get(code, DEFAULT_ISSUE))
    issues["severity"], issues["next_action"] = guidance.str[0], guidance.str[1]
    for name, df in dict(source_verification_register=register, november_identity=decisions,
                         eligibility_transitions=changes, period_coverage=coverage,
                         data_quality_issues=issues, source_profiles=audit).items():
        df.to_csv(R / (name + ".csv"), index=False)
    facts.to_parquet(D / "fact_execution.parquet", index=False)
    raw[["record_id", "source_path", "source_hash", "source_row", "cells_json"]].to_parquet(
        D / "active_source_cells.parquet", index=False)
    active.to_parquet(D / (STEM + ".parquet"), index=False)
    active.to_csv(D / (STEM + ".csv"), index=False)
    frames = {"Master_Data": active}
    for name, status in SLICES.items():
        frames[name] = frame[frame.validation_status.eq(status)].reset_index(drop=True)
    definitions = dict(DEFINITIONS, version="Original or replacement. See Source_Evidence for the source type.")
    frames.update(Monthly_Coverage=coverage, Source_Evidence=register, November_Identity=decisions,
                  Bank_Mapping=mapping, Data_Quality=issues, Eligibility_Transition=changes,
                  Data_Dictionary=pd.DataFrame(definitions.items(), columns=["field", "definition_and_limits"]))
    if not XLS.exists():
        workbook(XLS, frames)
    reconcile_exports(XLS, D / STEM, frames)
    with duckdb.connect(str(D / "autopay_radar.duckdb")) as db:
        for name, data in dict(fact_execution=facts, master_data=active, source_register=register,
                               monthly_coverage=coverage, eligibility_transitions=changes).items():
            db.register("incoming", data)
            db.execute(f"CREATE TABLE IF NOT EXISTS {name} AS SELECT * FROM incoming")
            check(db.execute(f"SELECT count(*) FROM ((SELECT * FROM {name} EXCEPT ALL SELECT * FROM incoming)"
                             f" UNION ALL (SELECT * FROM incoming EXCEPT ALL SELECT * FROM {name}))").fetchall()[0][0] == 0, name)
        for name, status in SLICES.items():
            db.execute(f"CREATE VIEW IF NOT EXISTS {name} AS SELECT * FROM fact_execution WHERE validation_status='{status}'")
    print(counts.to_string(), changes.transition.value_counts(), sep="\n")


if __name__ == "__main__":
    build()
