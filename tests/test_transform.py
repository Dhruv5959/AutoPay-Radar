import pytest

from src.extract import clean
from src.transform import numeric, rate, volume
from src.extract import extract
from test_extract import workbook


def test_unicode():
    assert clean("  A\u200b\u00a0  Bank\t") == "A Bank"


def test_text_percentage():
    assert rate(" 27.03 %", "s", "@")[0] == pytest.approx(.2703)


def test_numeric_percentage():
    assert rate(.2703, "n", "0.00%") == (.2703, "")
    assert rate(27.03, "n", "General", "points")[0] == pytest.approx(.2703)


@pytest.mark.parametrize("value,kind", [("0.24", "s"), (.24, "n"), (24, "n")])
def test_ambiguous(value, kind):
    assert rate(value, kind, "General") == (None, "AMBIGUOUS")


def test_blank():
    assert rate(None, "n", "General") == (None, "MISSING")
    assert volume(" ", "s") == (None, "MISSING_VOLUME")


def test_negative_volume():
    assert volume(-2, "n") == (None, "NEGATIVE_VOLUME")


def test_grouping():
    assert volume("1,23,456.70", "s")[0] == 123456.7
    assert volume("1,2,345", "s")[0] is None


def test_range():
    assert rate("110%", "s", "General")[1] == "OUT_OF_RANGE"
    assert rate(-.1, "n", "0%")[0] is None


def test_totals_and_unknown_units(tmp_path):
    workbook(tmp_path, rows=[[1, "A", 2, "90%", "9%", "1.02%"],
                             [2, "B", 3, "90%", "9%", "1.03%"]])
    df = numeric(extract(tmp_path)[2])
    assert df.numeric_valid.tolist() == [True, False]
    assert df.td_rate[0] == pytest.approx(.0102)
    assert df.volume_unit.eq("unknown").all() and df.total_attempts_est.isna().all()
