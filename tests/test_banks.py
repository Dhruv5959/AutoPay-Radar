import pandas as pd
import pytest

from src.banks import map_banks


def test_unknown_and_stable(tmp_path):
    (tmp_path / "reports").mkdir()
    data = pd.DataFrame({"bank_name_raw": ["A BANK", "A Bank", "A Bank Ltd", None]})
    _, first = map_banks(tmp_path, data)
    assert not first.identity_valid.any()
    assert first.bank_id[0] == first.bank_id[1] != first.bank_id[2]
    _, second = map_banks(tmp_path, data.iloc[::-1])
    assert first.bank_id[0] == second.bank_id.iloc[-1]


def test_manual_review_persists(tmp_path):
    (tmp_path / "reports").mkdir()
    data = pd.DataFrame({"bank_name_raw": ["A Bank"]})
    ref, _ = map_banks(tmp_path, data)
    path = tmp_path / "data/reference/bank_mapping.csv"
    ref.loc[0, "mapping_status"] = "verified"
    ref.to_csv(path, index=False)
    with pytest.raises(ValueError):
        map_banks(tmp_path, data)
    ref.loc[0, "evidence"] = "Test fixture directory, 2025"
    ref.to_csv(path, index=False)
    assert map_banks(tmp_path, data)[1].identity_valid.all()
