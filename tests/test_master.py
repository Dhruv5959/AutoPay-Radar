"""Regression tests for the master projection and the private release, when present."""
import hashlib

import pandas as pd
import pytest

from src.config import BASELINE as ROOT
from src.facts import FACT_SCHEMA
from src.master import STEM, prepare, read_release
from src.master_checks import reconcile_exports


def fixture():
    row = dict.fromkeys(FACT_SCHEMA.names, None)
    row.update(record_id="one", bank_id="bank", source_path="mock.xlsx", source_row=3,
               reporting_month=None, filename_month="2025-03", source_verified=False,
               validation_status="provisional", rate_eligible=False, volume_eligible=False)
    return pd.DataFrame([row])


def test_unknown_date_does_not_use_filename():
    row = prepare(fixture()).iloc[0]
    assert row.date_status == "unresolved" and pd.isna(row.reporting_year)
    assert pd.isna(row.reporting_month_number) and not row.in_balanced_cohort


@pytest.mark.parametrize("field, value", [
    ("total_attempts_est", 1), ("reporting_month", "2025-03-01"),
    ("rate_eligible", True), ("validation_status", "unrecognized")
])
def test_master_fails_closed(field, value):
    data = fixture()
    data.loc[0, field] = value
    with pytest.raises(ValueError):
        prepare(data)


def test_master_cannot_duplicate_physical_rows():
    with pytest.raises(ValueError, match="unique key"):
        prepare(pd.concat([fixture(),fixture()], ignore_index=True))


def test_versioning_protects_existing_workbook(tmp_path):
    # Stop before authoring to check the destination choice with a synthetic file.
    from src import master
    folder = tmp_path / "Excel"
    folder.mkdir()
    original = folder / (STEM + ".xlsx")
    original.write_bytes(b"fixture")
    assert master.next_version(folder).name == STEM + "_v2.xlsx"
    assert original.read_bytes() == b"fixture"


@pytest.mark.skipif(not (ROOT / "Excel" / (STEM + ".xlsx")).is_file(), reason="Private release absent")
def test_released_workbook_matches_etl():
    frames = read_release(ROOT)
    reconcile_exports(ROOT / "Excel" / (STEM + ".xlsx"), ROOT / "data/processed" / STEM, frames)
    d = frames["Master_Data"]
    assert len(d) == 1100 and d.is_rate_eligible.sum() == 229
    assert d.in_balanced_cohort.sum() == 195
    assert d.reporting_month.isna().sum() == 850
    assert len(frames["Superseded_Archive"]) == 50


@pytest.mark.skipif(not (ROOT / "notebooks/02_exploratory_data_analysis.ipynb").exists(), reason="Private EDA absent")
def test_notebook_and_generated_figures():
    import nbformat
    import base64
    from PIL import Image
    notebook = nbformat.read(ROOT / "notebooks/02_exploratory_data_analysis.ipynb", as_version=4)
    nbformat.validate(notebook)
    cells = [c for c in notebook.cells if c.cell_type=="code"]
    assert [c.execution_count for c in cells] == list(range(1,len(cells)+1))
    embedded = set()
    for cell in cells:
        for output in cell.outputs:
            assert output.output_type != "error" and output.get("name") != "stderr"
            if "image/png" in output.get("data", {}):
                embedded.add(hashlib.sha256(base64.b64decode(output.data["image/png"])).hexdigest())
    charts = list((ROOT / "reports/eda_charts").glob("*.png"))
    assert len(charts) == len(embedded) == 12
    for chart in charts:
        with Image.open(chart) as im:
            assert im.width > 1000 and im.height > 600
            im.verify()
        assert hashlib.sha256(chart.read_bytes()).hexdigest() in embedded


@pytest.mark.skipif(not (ROOT / "notebooks/02_exploratory_data_analysis.ipynb").exists(), reason="Private EDA absent")
def test_td_fence_matches_decimal_audit():
    from decimal import Decimal
    import csv
    import nbformat
    with (ROOT / "data/processed" / (STEM + ".csv")).open(encoding="utf8", newline="") as src:
        td = sorted(Decimal(row["td_rate"]) for row in csv.DictReader(src) if row["is_rate_eligible"] == "True")
    # With 229 observations both quartiles fall exactly on ordered data points.
    assert len(td) == 229
    q1, q3 = td[57], td[171]
    cutoff = q3 + Decimal("1.5") * (q3-q1)
    assert cutoff == Decimal("0.021") and td.count(cutoff) == 1
    count = sum(value > cutoff for value in td)
    book = nbformat.read(ROOT / "notebooks/02_exploratory_data_analysis.ipynb", as_version=4)
    stdout = "".join(o.get("text","") for c in book.cells for o in c.get("outputs",[]))
    assert f"TD observations strictly outside the fences {count}\n" in stdout
