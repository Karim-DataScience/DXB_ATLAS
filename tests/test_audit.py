import importlib

import pytest

audit = importlib.import_module("audit_score")


def test_wilson_interval_contains_estimate_and_narrows_with_n():
    lo1, hi1 = audit.wilson(8, 10)
    lo2, hi2 = audit.wilson(80, 100)
    assert lo1 < 0.8 < hi1 and lo2 < 0.8 < hi2
    assert (hi2 - lo2) < (hi1 - lo1)
    assert audit.wilson(0, 0) == (0.0, 0.0)


def test_wilson_bounds_are_valid_probabilities():
    lo, hi = audit.wilson(10, 10)
    assert 0.0 <= lo <= hi <= 1.0 + 1e-9
    assert hi == pytest.approx(1.0)
