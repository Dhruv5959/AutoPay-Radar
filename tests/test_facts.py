import pytest

from src.facts import consolidate, FACT_SCHEMA
from src.validate import validate
from test_validate import sample


def test_fact_schema(tmp_path):
    d, review = sample(tmp_path)
    source, fact = consolidate(d, validate(d, review))
    assert source.num_rows == fact.num_rows == 50
    assert fact.schema.equals(FACT_SCHEMA)
    assert fact["reporting_month"].null_count == 50
    assert fact["approval_rate_raw"][0].as_py() == "50%"


def test_missing_disposition(tmp_path):
    d, review = sample(tmp_path)
    with pytest.raises(ValueError, match="Fact rows"):
        consolidate(d, validate(d, review).iloc[1:])
