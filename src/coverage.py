"""Audit coverage counts use distinct eligible bank-months and all physical dispositions."""
import pandas as pd

from .config import PERIODS
from .validate import SCALES


def summarize(rows, months):
    eligible = rows[rows.rate_eligible]
    active = rows[rows.validation_status.ne("excluded")]
    return dict(expected_months=len(months), available_months=int(months.files.gt(0).sum()),
                verified_months=int(months.verified_rows.gt(0).sum()),
                unresolved_months=int(months.verified_rows.eq(0).sum()),
                physical_rows=len(rows), active_rows=len(active),
                numeric_active=int(active.numeric_valid.sum()),
                rate_eligible=len(eligible), volume_eligible=int(rows.volume_eligible.sum()),
                provisional=int(rows.validation_status.eq("provisional").sum()),
                quarantined=int(rows.validation_status.eq("quarantined").sum()),
                excluded=int(rows.validation_status.eq("excluded").sum()),
                distinct_eligible_banks=eligible.bank_id.nunique(),
                verified_identity_banks=active.loc[active.identity_valid, "bank_id"].nunique(),
                bank_months=len(eligible.drop_duplicates(["bank_id", "reporting_month"])),
                publication_ready=int(rows.publication_ready.sum()))


def write_reports(root, rows, profile, months, manifest):
    reports = root / "reports"
    notes_path = root / "data/reference/selector_checks.csv"
    notes = (pd.read_csv(notes_path, dtype=str, keep_default_na=False).set_index("period").to_dict("index")
             if notes_path.exists() else {})
    reviewed = manifest.set_index("period").to_dict("index")
    entries = []
    for period in PERIODS:
        profiles = profile[profile.filename_month.eq(period) & profile.active]
        item = reviewed.get(period, {})
        note = notes.get(period, {})
        for p in profiles.to_dict("records") or [{}]:
            path = p.get("source_path", "")
            group = rows[rows.source_path.eq(path)]
            verified = len(group) > 0 and group.source_verified.all()
            first = group.iloc[0].to_dict() if len(group) else {}
            unit = first.get("volume_unit", "unknown")
            codes = set("|".join(group.quality_issue_codes).split("|")) - {""}
            if not path:
                codes.add("MISSING_FILENAME")
            elif not len(group):
                codes.add(p.get("file_codes") or "NO_RECORDS")
            if verified:
                status = "verified_period"
                action = item.get("reason", "See hash-bound source review.")
                uncertainty = "Separate row, unit and permission checks apply."
            else:
                status = "unresolved" if path else "missing"
                action = "Obtain complete official execution workbook with matching title and selection."
                uncertainty = "Full reporting period and file provenance unconfirmed."
            original = profile[profile.filename_month.eq(period) & ~profile.active]
            original_month = original.iloc[0].heading_month if len(original) else p.get("heading_month", "")
            entries.append(dict(
                source_file=first.get("source_file", path.split("/")[-1]), source_path=path,
                source_hash=p.get("source_hash", ""), filename_month=period,
                workbook_month=p.get("heading_month", ""), original_workbook_month=original_month,
                original_source_hash=item.get("original_hash", p.get("source_hash", "")),
                verified_reporting_month=period if verified else "",
                source_url_or_reference=item.get("reference") or note.get("reference") or first.get("source_evidence") or path,
                access_date=item.get("access_date", note.get("access_date", "")),
                volume_unit=unit, unit_verification_status="verified" if unit in SCALES else "unknown",
                source_verification_status=status, confidence="full download" if verified and item else (
                    "reviewed" if verified else "partial only" if note else "unconfirmed"),
                evidence_hash=item.get("evidence_hash", ""), observed_evidence=note.get("observation", ""),
                reuse_permission_status="review recorded" if first.get("reuse_evidence") else "unconfirmed",
                issue_codes="|".join(sorted(codes)), resolution_action=action,
                remaining_uncertainty=uncertainty, unit_evidence=first.get("unit_evidence", "")))
    register = pd.DataFrame(entries)
    register.to_csv(reports / "source_verification_register.csv", index=False)
    units = register[["filename_month", "verified_reporting_month", "source_hash", "volume_unit",
                      "unit_evidence", "unit_verification_status"]].rename(
                          columns={"filename_month": "reporting_month", "volume_unit": "original_unit",
                                   "unit_evidence": "official_evidence", "unit_verification_status": "verification_status"})
    units["conversion_multiplier"] = units.original_unit.map(SCALES).astype("Int64")
    units.to_csv(root / "data/reference/volume_units.csv", index=False)
    yearly = []
    for year in sorted({p[:4] for p in PERIODS}):
        yearly.append(dict(year=year, **summarize(rows[rows.filename_month.str.startswith(year)],
                                                 months[months.period.str.startswith(year)])))
    total = summarize(rows, months)
    pd.DataFrame([*yearly, dict(year="all", **total)]).to_csv(reports / "coverage_by_year.csv", index=False)
    eligible = rows[rows.rate_eligible]
    bank = pd.crosstab(eligible.bank_id, eligible.filename_month).reindex(columns=PERIODS, fill_value=0)
    bank.to_csv(reports / "bank_month_coverage.csv")
    return total
