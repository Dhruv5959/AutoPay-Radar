"""Build the AutoPay Radar master dataset from the reviewed ETL release.

The generator reads the original bank-month observations and their review
decisions from the local fact table. It keeps each row traceable to the
workbook, sheet and row where the observation appeared.

The master includes:

* active records from every expected filename month
* separate views for eligible, provisional and quarantined records
* a cohort of banks with eligible rates in every confirmed month
* an archive of superseded rows, excluded from active totals

Excel, CSV and Parquet share the same active records. Each run checks all
three formats before saving the results and preserves earlier Excel files.

Run from the repository root:

    python -m src.master
"""

import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from .config import PERIODS, RATES, ROOT
from .master_checks import reconcile_exports

STEM = "AutoPay_Radar_Master_2025_2026"
ROWS_PER_MONTH = 50

SLICES = {
    "Rate_Eligible": "validated",
    "Provisional_Data": "provisional",
    "Quarantined_Data": "quarantined",
    "Superseded_Archive": "excluded",
}

# Each status has a background and a text color, in that order.
COLORS = {
    "validated": ("DDF4E7", "116045"),
    "provisional": ("FFF0CB", "8E5500"),
    "quarantined": ("FFE1DF", "A32730"),
    "excluded": ("E9ECF1", "495569"),
}
NAVY, TEAL, INK = "#173254", "#087C75", "#243C55"

# The dictionary order also sets the column order in all three exports.
DEFINITIONS = {
    "filename_month": "Month claimed by the filename. Use for inventory coverage only.",
    "bank_name": "Reference display name. Historical matching requires identity_valid.",
    "reporting_month": "First day of the month supported by source evidence. Blank when unresolved.",
    "validation_status": "Validated for rates, provisional, quarantined or excluded from active data.",
    "is_rate_eligible": "True permits internal rate comparisons only. Check coverage before comparing.",
    "approval_rate": "Share of reported execution attempts approved. Retries may be included.",
    "bd_rate": "Business decline share. The cause of an individual decline is unknown.",
    "td_rate": "Technical decline share. The location of a fault cannot be inferred.",
    "date_status": "Confirmed or unresolved. A confirmed date can still have a quarantined row.",
    "in_balanced_cohort": "Eligible row from a bank present in every verified month in this release.",
    "quality_issue_codes": "Pipe-separated audit findings. See Data_Quality for severity and next action.",
    "bank_id": "Stable internal key. A pending or out-of-window name cannot support rate analysis.",
    "bank_name_raw": "Original bank spelling as read from the workbook.",
    "reporting_year": "Calendar year of a confirmed reporting month only.",
    "reporting_month_number": "Calendar month from 1 to 12. Blank if the date is unresolved.",
    "total_volume_raw": "Source representation. No multiplier has been assumed.",
    "volume_unit": "Unknown until a period-specific unit definition is confirmed.",
    "total_attempts_est": "Estimate allowed only after volume verification. Blank means unavailable.",
    "record_id": "SHA-256 key for a physical row. Join to raw_execution using this ID.",
    "reporting_month_raw": "Unedited source title. May disagree with the filename.",
    "heading_month": "Month parsed from the worksheet heading.",
    "total_volume": "Parsed source magnitude. Incompatible or unknown units prohibit aggregation.",
    "source_path": "Relative location of the workbook used for this record.",
    "source_file": "Source workbook name. Check the path and hash to distinguish versions.",
    "source_sheet": "Original worksheet name.",
    "source_row": "One-based Excel row in the original worksheet.",
    "source_hash": "SHA-256 digest of the source workbook.",
    "structural_valid": "Recognizable table, valid required headers and bank name.",
    "numeric_valid": "Valid volume and rates, including the 0.02 percentage point total tolerance.",
    "identity_valid": "Reviewed mapping within its supported period.",
    "source_verified": "Reporting period confirmed independently. Individual cells may still be wrong.",
    "is_analytics_eligible": "Legacy alias for internal rate eligibility. No permission for weighting.",
    "publication_ready": "Existing publication check. Written rights still require review.",
    "rate_eligible": "Original ETL flag carried through as is_rate_eligible.",
    "volume_eligible": "Requires compatible verified volume units in addition to rate eligibility.",
    "version": "Original or separately downloaded replacement.",
    "superseded_by_hash": "Replacement file digest on an archived original.",
    **{
        r
        + "_raw": "Original cell representation retained as text for audit. Use the parsed numeric rate."
        for r in RATES
    },
}

# Map each issue code to the severity and action a reviewer sees in Excel.
DEFAULT_ISSUE = ("Critical", "Compare official releases and titles.")
ISSUES = {
    "REUSE_PENDING": ("Restriction", "Obtain written reuse scope."),
    "UNKNOWN_UNIT": ("Restriction", "Confirm the period-specific unit and scale."),
    "UNVERIFIED_BANK": ("Review", "Check identity and effective dates."),
    "UNVERIFIED_SOURCE": ("Review", "Obtain the official dated release."),
    "SUPERSEDED": ("Info", "Retain original and replacement hash."),
    "AMBIGUOUS_APPROVAL_RATE": ("Critical", "Request the original approval scale."),
    "OUT_OF_RANGE_BD_RATE": ("Critical", "Request an official BD correction."),
    "CONFLICTING_BANK_MONTH": ("Critical", "Resolve both bank labels with the publisher."),
    "MISFILED_COPY": ("Critical", "Obtain the correct monthly file."),
    "MATCH_AT_2DP": ("Review", "Compare full-precision releases."),
}


def prepare(facts: pd.DataFrame) -> pd.DataFrame:
    """Return the ordered master frame, including archived rows for the audit."""
    frame = facts.sort_values(["filename_month", "source_path", "source_row"]).copy()
    if not frame.record_id.is_unique or frame.record_id.isna().any():
        raise ValueError("Every physical row requires a unique key")

    # A filename can disagree with the workbook title. Only a confirmed
    # reporting date can supply the calendar year and month number.
    dates = pd.to_datetime(frame.reporting_month)
    if (
        not dates.notna().equals(frame.source_verified)
        or not dates.dropna().dt.is_month_start.all()
    ):
        raise ValueError("Unsupported or missing confirmed date")
    frame["reporting_year"] = dates.dt.year.astype("Int64")
    frame["reporting_month_number"] = dates.dt.month.astype("Int64")
    frame["date_status"] = frame.source_verified.map({True: "confirmed", False: "unresolved"})

    # A bank can qualify for rate comparisons while its volume unit is unknown.
    frame["is_rate_eligible"] = frame.rate_eligible
    if not frame.rate_eligible.equals(frame.validation_status.eq("validated")):
        raise ValueError("Eligibility and disposition disagree")
    if not frame.validation_status.isin(SLICES.values()).all():
        raise ValueError("Unknown disposition")
    if frame.loc[~frame.volume_eligible, "total_attempts_est"].notna().any():
        raise ValueError("Unsupported attempt count")

    eligible = frame[frame.rate_eligible]
    checks = ["identity_valid", "source_verified", "numeric_valid", "structural_valid"]
    if (
        eligible.duplicated(["bank_id", "reporting_month"]).any()
        or not eligible[checks].all().all()
        or eligible[list(RATES)].isna().any().any()
    ):
        raise ValueError("Invalid eligible bank-month")

    # Compare the same banks each month so a change in membership cannot
    # move the monthly average by itself.
    months_per_bank = eligible.groupby("bank_id").reporting_month.nunique()
    complete_banks = months_per_bank[months_per_bank.eq(dates.nunique())].index
    frame["in_balanced_cohort"] = frame.rate_eligible & frame.bank_id.isin(complete_banks)

    ordered = list(DEFINITIONS)
    if set(frame) != set(ordered):
        raise ValueError(f"Review field definitions: {set(frame) ^ set(ordered)}")
    return frame[ordered].reset_index(drop=True)


def read_release(root: Path) -> dict[str, pd.DataFrame]:
    """Return the worksheet data after checking source hashes and monthly counts."""
    data = root / "data"
    reports = root / "reports"
    facts = pd.read_parquet(data / "processed/fact_execution.parquet")

    # Check each source version once, even when it supplied many rows.
    for path, digest in (
        facts[["source_path", "source_hash"]].drop_duplicates().itertuples(index=False)
    ):
        if hashlib.sha256((root / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Changed source file: {path}")

    # Keep disputed observations visible. Only superseded rows leave the master.
    frame = prepare(facts)
    active = frame[frame.validation_status.ne("excluded")].reset_index(drop=True)
    expected = dict.fromkeys(PERIODS, ROWS_PER_MONTH)
    if active.groupby("filename_month").size().to_dict() != expected:
        raise ValueError("Unexpected release coverage. Review the file inventory.")

    frames = {"Master_Data": active}
    for name, status in SLICES.items():
        frames[name] = frame[frame.validation_status.eq(status)].reset_index(drop=True)
    frames["Bank_Mapping"] = pd.read_csv(data / "reference/bank_mapping.csv", keep_default_na=False)

    # One source row may have several issues. Validate its key before
    # attaching a suggested action to each issue.
    issues = pd.read_csv(reports / "data_quality_issues.csv", keep_default_na=False)
    if set(issues.loc[issues.level.eq("record"), "record_id"]) - set(frame.record_id):
        raise ValueError("Issue register is from a different release")
    guidance = issues.issue_code.map(lambda code: ISSUES.get(code, DEFAULT_ISSUE))
    issues["severity"] = guidance.str[0]
    issues["resolution_status"] = issues.issue_code.map(
        lambda k: "Archived" if k == "SUPERSEDED" else "Open"
    )
    issues["next_action"] = guidance.str[1]
    frames["Data_Quality"] = (
        issues[
            [
                "filename_month",
                "issue_code",
                "severity",
                "resolution_status",
                "next_action",
                "level",
                "source_sheet",
                "source_row",
                "record_id",
                "source_path",
            ]
        ]
        .sort_values(["severity", "filename_month", "issue_code"], kind="stable")
        .reset_index(drop=True)
    )

    def kind(column: str) -> str:
        if column in RATES:
            return "Numeric percent"
        if column == "reporting_month":
            return "Excel date"
        return {"b": "Boolean", "i": "Integer", "f": "Decimal"}.get(
            frame[column].dtype.kind, "Text"
        )

    frames["Data_Dictionary"] = pd.DataFrame(
        [(c, kind(c), DEFINITIONS[c]) for c in frame],
        columns=["field", "data_type", "definition_and_limits"],
    )

    # Recount the active rows so an older coverage report cannot slip into a new release.
    coverage = pd.read_csv(reports / "period_coverage.csv", dtype={"period": str})
    register = pd.read_csv(reports / "source_verification_register.csv", keep_default_na=False)
    coverage = coverage.rename(
        columns={"period": "filename_month", "eligible_rows": "rate_eligible_rows"}
    )
    coverage = coverage.merge(
        register[
            ["filename_month", "workbook_month", "source_verification_status", "resolution_action"]
        ],
        on="filename_month",
        validate="one_to_one",
    )
    coverage["active_rows"] = coverage.filename_month.map(active.filename_month.value_counts())
    for col, mask in {
        "rate_eligible_rows": active.rate_eligible,
        "verified_rows": active.source_verified,
        "provisional": active.validation_status.eq("provisional"),
        "quarantined": active.validation_status.eq("quarantined"),
    }.items():
        if (
            not coverage.set_index("filename_month")[col]
            .eq(active[mask].groupby("filename_month").size().reindex(PERIODS, fill_value=0))
            .all()
        ):
            raise ValueError("Stale monthly coverage")
    frames["Monthly_Coverage"] = coverage[
        [
            "filename_month",
            "workbook_month",
            "source_verification_status",
            "active_rows",
            "verified_rows",
            "rate_eligible_rows",
            "provisional",
            "quarantined",
            "excluded",
            "volume_eligible_rows",
            "resolution_action",
        ]
    ]
    return frames


def data_sheet(book: xlsxwriter.Workbook, name: str, df: pd.DataFrame, formats: dict) -> None:
    """Write one filterable table with typed dates, rates and status colors."""
    ws = book.add_worksheet(name)
    ws.hide_gridlines(2)
    ws.set_zoom(85)
    ws.freeze_panes(1, 2 if "record_id" in df else 1)
    ws.set_row(0, 30)
    ws.set_default_row(19)
    ws.set_landscape()
    ws.repeat_rows(0)
    ws.set_footer("&LAutoPay Radar    /    Internal use&R&P of &N")
    if name in SLICES:
        ws.set_tab_color("#" + COLORS[SLICES[name]][1])
    status_col = "validation_status" if "validation_status" in df else None
    columns = []
    for j, key in enumerate(df):
        fmt = (
            "percent"
            if key in RATES or (name == "Eligibility_Transition" and key.removeprefix("previous_") in RATES)
            else (
                "date"
                if key == "reporting_month"
                else ("volume" if key == "total_volume" else "body")
            )
        )
        columns.append(dict(header=key, header_format=formats["heading"]))
        maximum = max([len(key) + 5, *df[key].dropna().astype(str).str.len().tolist()])
        width = max(14, min(90, maximum + 3))
        if key in ("source_hash", "superseded_by_hash", "record_id"):
            width = 78
        if key == "bank_name":
            width = 39
        if key in ("historical_notes", "definition_and_limits", "evidence", "resolution_action"):
            width = 88
        if key in ("total_volume_raw", "reporting_month", "filename_month"):
            width = len(key) + 6
        wrap = maximum > width - 2 and key not in RATES
        ws.set_column(j, j, width, formats["wrapped" if wrap and fmt == "body" else fmt])
    for i, row in enumerate(df.itertuples(index=False, name=None), 1):
        vals = [None if pd.isna(x) else x.item() if hasattr(x, "item") else x for x in row]
        ws.write_row(i, 0, vals)
        if name == "Bank_Mapping":
            ws.set_row(i, 48)
        elif name in ("Source_Evidence", "Eligibility_Transition"):
            ws.set_row(i, 64)
        elif name in ("Data_Dictionary", "Monthly_Coverage"):
            ws.set_row(i, 34)
        elif name == "Data_Quality":
            ws.set_row(i, 32)
        elif status_col:
            ws.set_row(i, 38)
    ws.add_table(
        0,
        0,
        len(df),
        len(df.columns) - 1,
        dict(
            name="t" + name.replace("_", ""),
            style="Table Style Light 9",
            columns=columns,
            banded_rows=True,
        ),
    )
    if status_col:
        pos = df.columns.get_loc(status_col)
        for status in COLORS:
            ws.conditional_format(
                1,
                0,
                len(df),
                pos + 1,
                dict(
                    type="formula",
                    criteria=f'=${xl_col_to_name(pos)}2="{status}"',
                    format=formats[status],
                ),
            )
    if name == "Monthly_Coverage":
        ws.conditional_format(
            1,
            2,
            len(df),
            2,
            dict(
                type="text",
                criteria="containing",
                value="unresolved",
                format=formats["provisional"],
            ),
        )
    if name == "Data_Quality":
        ws.conditional_format(
            1,
            2,
            len(df),
            2,
            dict(
                type="text", criteria="containing", value="Critical", format=formats["quarantined"]
            ),
        )


def summary(book: xlsxwriter.Workbook, frames: dict[str, pd.DataFrame], formats: dict) -> None:
    """Compare all eligible banks with the fixed cohort on the opening sheet."""
    ws = book.add_worksheet("KPI_Summary")
    ws.activate()
    ws.hide_gridlines(2)
    ws.set_tab_color(NAVY)
    ws.set_zoom(90)
    ws.freeze_panes(7, 0)
    ws.set_column("A:A", 2)
    ws.set_column("B:H", 19)
    ws.set_column("B:B", 22)
    ws.set_column("I:I", 2)
    ws.set_default_row(21)
    title = book.add_format(
        dict(font_name="Calibri", bold=True, font_size=21, font_color=NAVY, valign="vcenter")
    )
    label = book.add_format(
        dict(font_size=11, bold=True, font_color=TEAL, bottom=1, bottom_color="#B3D7D1")
    )
    note = book.add_format(dict(font_color=INK, font_size=11, valign="vcenter"))
    ws.set_row(1, 34)
    ws.merge_range("B2:H2", "AutoPay Radar     /     Mandate execution", title)
    ws.merge_range(
        "B3:H3",
        f"Top 50 remitter banks     ·     January 2025 to {pd.Timestamp(frames['Master_Data'].filename_month.max() + '-01'):%B %Y} inventory     ·     Internal rate analysis only",
        note,
    )
    eligible = frames["Rate_Eligible"]
    dates = sorted(eligible.reporting_month.unique())
    ws.merge_range("B5:H5", "Monthly bank averages for confirmed reporting periods", label)
    ws.merge_range(
        "B6:H6",
        "Each bank has equal weight. The fixed cohort includes only banks with an eligible observation in every month below.",
        note,
    )
    headers = [
        "Reporting month",
        "Eligible banks",
        "All approval",
        "Fixed banks",
        "Fixed approval",
        "Fixed BD",
        "Fixed TD",
    ]
    ws.add_table(
        6,
        1,
        6 + len(dates),
        7,
        dict(
            name="tRateSummary",
            style="Table Style Light 9",
            columns=[dict(header=h, header_format=formats["heading"]) for h in headers],
        ),
    )
    ws.set_row(6, 27)

    def address(field: str) -> str:
        col = xl_col_to_name(eligible.columns.get_loc(field))
        return f"'Rate_Eligible'!${col}$2:${col}${len(eligible)+1}"

    # Supply the Pandas result alongside each formula so readers without
    # Excel's calculation engine can still display the monthly figures.
    for i, date in enumerate(dates, 7):
        ws.write_datetime(i, 1, date, formats["date"])
        group = eligible[eligible.reporting_month.eq(date)]
        fixed = group[group.in_balanced_cohort]
        criteria = f"{address('reporting_month')},$B{i+1}"
        cohort = f"{criteria},{address('in_balanced_cohort')},TRUE"
        for j, subset, condition in ((2, group, criteria), (4, fixed, cohort)):
            ws.write_formula(i, j, f"=COUNTIFS({condition})", formats["count"], len(subset))
        for j, field in [
            (3, "approval_rate"),
            (5, "approval_rate"),
            (6, "bd_rate"),
            (7, "td_rate"),
        ]:
            subset, condition = (group, criteria) if j == 3 else (fixed, cohort)
            ws.write_formula(
                i,
                j,
                f"=AVERAGEIFS({address(field)},{condition})",
                formats["percent"],
                subset[field].mean(),
            )
    top = 8 + len(dates)
    ws.merge_range(top, 1, top, 7, "Record coverage and permitted use", label)
    for i, (sheet, desc) in enumerate(
        [
            (
                "Master_Data",
                f"Active rows across all {frames['Master_Data'].filename_month.nunique()} filename months. Unconfirmed reporting dates are blank.",
            ),
            (
                "Rate_Eligible",
                "Eligible for internal rate analysis. No transaction weights have been applied.",
            ),
            ("Provisional_Data", "Awaiting evidence for the reporting period or bank identity."),
            (
                "Quarantined_Data",
                "Held for a source, duplication or numeric problem. See Data_Quality.",
            ),
            (
                "Superseded_Archive",
                "Older versions retained for audit. Excluded from all active totals.",
            ),
        ],
        top + 1,
    ):
        ws.write_url(i, 1, f"internal:'{sheet}'!A1", formats["link"], sheet)
        n = len(frames[sheet])
        ws.write_formula(i, 2, f"=COUNTA('{sheet}'!A2:A{n+1})", formats["count"], n)
        ws.merge_range(i, 3, i, 7, desc, note)
    ws.merge_range(top + 7, 1, top + 7, 7, "Reading the rates", label)
    for j, text in enumerate(
        [
            "BD means business decline. TD means technical decline. Neither identifies the cause of an individual failure.",
            "Volume units are unverified. Attempt estimates and volume-weighted rates are unavailable.",
            "Source: NPCI AutoPay Ecosystem Statistics, Top 50 Remitter Banks, Mandate Execution. See source hashes in Master_Data.",
        ],
        top + 8,
    ):
        ws.merge_range(j, 1, j, 7, text, note)
    for j, name in enumerate(
        ["Monthly_Coverage", "Data_Quality", "Bank_Mapping", "Data_Dictionary"], 1
    ):
        ws.write_url(top + 12, j, f"internal:'{name}'!A1", formats["link"], name)
    ws.set_landscape()
    ws.fit_to_pages(1, 1)


def workbook(path: Path, frames: dict[str, pd.DataFrame]) -> None:
    """Write the Excel snapshot without interpreting source text as formulas or links."""
    with xlsxwriter.Workbook(
        path, {"strings_to_formulas": False, "strings_to_urls": False}
    ) as book:
        book.set_properties(
            {"title": "AutoPay Radar | Execution master", "author": "AutoPay Radar"}
        )

        def style(**opts):
            return book.add_format(
                dict(font_name="Calibri", font_size=11, valign="vcenter", font_color=INK) | opts
            )

        formats = dict(
            body=style(),
            wrapped=style(text_wrap=True),
            heading=style(bg_color=NAVY, font_color="white", bold=True, align="left"),
            percent=style(num_format="0.00%"),
            date=style(num_format="mmm yyyy"),
            volume=style(num_format="#,##0.00####"),
            count=style(num_format="#,##0", bold=True),
            link=style(font_color=TEAL, underline=1, bold=True),
        )
        for status, (bg, fg) in COLORS.items():
            formats[status] = book.add_format({"bg_color": "#" + bg, "font_color": "#" + fg})
        for name, frame in frames.items():
            if name == "Data_Dictionary":
                summary(book, frames, formats)
            data_sheet(book, name, frame, formats)


def next_version(excel: Path) -> Path:
    """Return the first unused workbook path, preserving every previous release."""
    target = excel / (STEM + ".xlsx")
    number = 1
    while target.exists():
        number += 1
        target = excel / f"{STEM}_v{number}.xlsx"
    return target


def build(root: Path = ROOT) -> Path:
    """Write the three reconciled exports and return the new workbook path."""
    frames = read_release(root)
    active = frames["Master_Data"]

    excel = root / "Excel"
    excel.mkdir(exist_ok=True)
    processed = root / "data/processed"
    target = next_version(excel)

    # Stage all formats together. A failed comparison leaves the previous
    # release untouched.
    with TemporaryDirectory(dir=processed) as folder:
        base = Path(folder) / STEM
        active.to_csv(base.with_suffix(".csv"), index=False)
        active.to_parquet(base.with_suffix(".parquet"), index=False)
        workbook(base.with_suffix(".xlsx"), frames)
        reconcile_exports(base.with_suffix(".xlsx"), base, frames)

        # Exclusive creation also protects a workbook created during this run.
        with target.open("xb") as out, base.with_suffix(".xlsx").open("rb") as src:
            shutil.copyfileobj(src, out)
        for suffix in (".csv", ".parquet"):
            base.with_suffix(suffix).replace(processed / (STEM + suffix))

    print(f"Wrote {target} with {len(active):,} active rows and {len(active.columns)} columns")
    return target


if __name__ == "__main__":
    build()
