"""Run from the project root with python -m src.pipeline."""
import json
import logging

import pandas as pd

from .anomalies import anomalies
from .banks import map_banks
from .config import ROOT
from .extract import extract
from .facts import calendar, consolidate
from .inventory import missing
from .load import export
from .official import apply_evidence, attach_review
from .coverage import write_reports
from .reconcile import reconcile
from .transform import numeric
from .validate import source_review, validate

LOG = logging.getLogger(__name__)


def issue_report(validated, months, files, profile):
    keys = ["record_id", "source_path", "source_sheet", "source_row", "filename_month"]
    rows = validated[keys].copy()
    rows["issue_code"] = validated.quality_issue_codes.str.split("|")
    rows = rows.explode("issue_code")
    rows = rows[rows.issue_code.ne("")]
    rows["level"] = "record"
    extra = []
    for col, code in [("files", "MISSING_FILENAME"), ("headings", "MISSING_HEADING"),
                      ("agreements", "NO_AGREED_PERIOD")]:
        for month in months.loc[months[col].eq(0), "period"]:
            extra.append(dict(level="period", filename_month=month, issue_code=code))
    for item in files[files.scope.isin(["review_filename", "unsupported_format", "unrecognised_name"])].itertuples():
        extra.append(dict(level="file", source_path=item.source_path, issue_code=item.scope.upper()))
    for item in profile[profile.records.eq(0)].itertuples():
        extra.append(dict(level="file", source_path=item.source_path, issue_code=item.file_codes))
    return pd.concat([rows.astype("string"), pd.DataFrame(extra)], ignore_index=True).fillna("")


def run(root=ROOT):
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    summary_path = reports / "etl_run_summary.json"
    summary_path.write_text('{"status":"incomplete"}\n', encoding="utf-8")
    LOG.info("Inventory and Excel extraction")
    files, profile, raw = extract(root)
    original_count = len(raw)
    inventory_count = len(files)
    files, profile, raw, manifest = apply_evidence(root, files, profile, raw)
    LOG.info("Profiling %d records and checking identities", len(raw))
    master, mapped = map_banks(root, numeric(raw))
    flagged, profile = anomalies(mapped, profile)
    result = validate(flagged, attach_review(source_review(root, files), manifest))
    source, fact = consolidate(raw, result)
    months = calendar(files, profile, result)
    issues = issue_report(result, months, files, profile)
    check = reconcile(result)
    counts = {status: int(result.validation_status.eq(status).sum())
              for status in ("quarantined", "provisional", "validated", "excluded")}
    if sum(counts.values()) != len(raw):
        raise ValueError("Dispositions do not reconcile")
    for column, mask in [("numeric_errors", ~result.numeric_valid),
                         ("quarantined", result.validation_status.eq("quarantined")),
                         ("provisional", result.validation_status.eq("provisional")),
                         ("excluded", result.validation_status.eq("excluded")),
                         ("validated", result.validation_status.eq("validated"))]:
        grouped = result[mask].groupby(["source_path", "source_sheet"]).size()
        profile[column] = [grouped.get((r.source_path, r.sheet), 0) for r in profile.itertuples()]
    profile.to_csv(reports / "file_profiles.csv", index=False)
    months.to_csv(reports / "period_coverage.csv", index=False)
    issues.to_csv(reports / "data_quality_issues.csv", index=False)
    check.to_csv(reports / "reconciliation_report.csv", index=False, float_format="%.10f")
    coverage = write_reports(root, result, profile, months, manifest)
    LOG.info("Writing CSV, Parquet and DuckDB")
    export(root, source, fact, master, months, issues)
    summary = dict(
        status="completed_with_issues" if len(issues) else "completed",
        inventory_files=inventory_count, execution_candidates=int(files.scope.eq("candidate").sum()),
        original_records=original_count, replacement_records=len(raw)-original_count,
        original_dispositions=result.loc[result.version.eq("original"), "validation_status"].value_counts().to_dict(),
        active_records=int(result.validation_status.ne("excluded").sum()), coverage=coverage,
        missing_filenames=missing(files), missing_headings=months.loc[months.headings.eq(0), "period"].tolist(),
        no_agreed_period=months.loc[months.agreements.eq(0), "period"].tolist(),
        raw_records=len(raw), fact_records=len(fact), dispositions=counts,
        structural_valid=int(result.structural_valid.sum()), numeric_valid=int(result.numeric_valid.sum()),
        identity_valid=int(result.identity_valid.sum()), source_verified=int(result.source_verified.sum()),
        publication_ready=int(result.publication_ready.sum()),
        issue_counts=issues.issue_code.value_counts().to_dict(),
        reconciliation_passes=int(check.status.eq("pass").sum()))
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    LOG.info("%d rows reconciled. %s. Publication ready: %d", len(raw), counts, summary["publication_ready"])
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
