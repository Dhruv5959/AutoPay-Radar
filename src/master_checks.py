"""Reopen delivered files and compare every source field and KPI to the ETL."""
from datetime import datetime
import math

from openpyxl import load_workbook
import pandas as pd

from .config import RATES


def same(expected, actual):
    if pd.isna(expected) or expected == "":
        return actual is None or actual == ""
    if isinstance(actual, datetime):
        return actual.date() == expected
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return isinstance(actual, (int, float)) and not isinstance(actual,bool) and math.isclose(
            expected,actual,rel_tol=1e-13,abs_tol=1e-14)
    return actual == expected


def reconcile_exports(path, base, frames):
    active = frames["Master_Data"]
    parquet = pd.read_parquet(base.with_suffix(".parquet"))
    pd.testing.assert_frame_equal(active, parquet, check_exact=True)
    csv = pd.read_csv(base.with_suffix(".csv"), dtype=str, keep_default_na=False)
    pd.testing.assert_frame_equal(csv, active.astype("string").fillna("").astype(str))
    book = load_workbook(path, data_only=True)
    try:
        if set(book.sheetnames) != set(frames) | {"KPI_Summary"}:
            raise ValueError("Missing or unexpected sheets")
        for sheet in book:
            if not sheet.freeze_panes or len(sheet.tables)!=1 or not next(iter(sheet.tables.values())).autoFilter:
                raise ValueError(f"Missing Excel controls on {sheet.title}")
        for name, df in frames.items():
            sheet = book[name]
            if sheet.max_row != len(df)+1 or [c.value for c in sheet[1]] != list(df):
                raise ValueError(f"Unexpected layout in {name}")
            for cells, row in zip(sheet.iter_rows(min_row=2),df.itertuples(index=False,name=None),strict=True):
                for field, cell, value in zip(df, cells, row, strict=True):
                    if not same(value,cell.value):
                        raise ValueError(f"{name}!{cell.coordinate} {field} differs from {value!r}: {cell.value!r}")
                    if field in RATES and cell.value is not None:
                        if cell.data_type != "n" or cell.number_format != "0.00%":
                            raise ValueError(f"Bad rate type or format in {name}!{cell.coordinate}")
                    if field=="reporting_month" and cell.value is not None and not cell.is_date:
                        raise ValueError("Date stored as text")
            if "validation_status" in df and not sheet.conditional_formatting:
                raise ValueError("Missing status colors")
        kpi=book["KPI_Summary"]
        for i,(month,g) in enumerate(frames["Rate_Eligible"].groupby("reporting_month"),8):
            cohort=g[g.in_balanced_cohort]
            values=[month,len(g),g.approval_rate.mean(),len(cohort),*cohort[list(RATES)].mean()]
            if not all(same(value,kpi.cell(i,j).value) for j,value in enumerate(values,2)):
                raise ValueError(f"KPI mismatch in row {i}")
    finally:
        book.close()
    print(f"Reconciled {len(active)} rows and {len(active.columns)} columns in Excel, CSV and Parquet.")
