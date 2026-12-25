import numpy as np
import pandas as pd
import pytest

from src.reconcile import weighted, reconcile


def test_weighted():
    assert weighted(np.array([.1, .5]), np.array([1, 3])) == pytest.approx(.4)
    assert np.isnan(weighted(np.array([.4]), np.array([0])))


def test_missing_period():
    report = reconcile(pd.DataFrame({"filename_month": ["2025-10"]}))
    assert report.status.eq("review").all() and report.calculated_pct.isna().all()
