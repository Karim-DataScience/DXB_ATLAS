import numpy as np
import pytest

import calib


def test_huber_exact_on_perfect_data():
    x = np.array([22.0, 32.0, 42.0, 62.0])
    s, c, scale = calib.huber_line(x, x - 2)
    assert s == pytest.approx(1.0, abs=1e-9) and c == pytest.approx(-2.0, abs=1e-9)


def test_huber_resists_outliers_where_ols_does_not():
    rng = np.random.default_rng(0)
    x = np.linspace(10, 300, 200)
    y = x + rng.normal(0, 3, 200)
    y[::10] = 20.0                                              # 10 % de points aberrants (toit manquant)
    s_ols, c_ols = calib.ols_line(x, y)
    s_h, c_h, _ = calib.huber_line(x, y)
    assert s_ols < 0.93                                          # OLS tiré par les aberrants
    assert 0.97 <= s_h <= 1.03 and abs(c_h) < 3 and abs(s_h - 1) < abs(s_ols - 1) / 2


def test_negative_relation_gives_negative_slope():
    x = np.array([22.0, 32.0, 42.0, 62.0])
    assert calib.huber_line(100 - x, x - 2)[0] < 0


def test_within_tol_uses_max_of_absolute_and_relative():
    # tolérance : max(5, 15 %) -> 5 m à 20 m, 15 m à 100 m
    assert calib.within_tol([4.9, 5.1, 14.0, 16.0], [20, 20, 100, 100]) == pytest.approx(0.5)


def test_wilson_lower_bound_known_values():
    assert calib.wilson_lower(4, 4) == pytest.approx(0.51, abs=0.01)
    assert calib.wilson_lower(251, 369) == pytest.approx(0.631, abs=0.005)
    assert calib.wilson_lower(0, 0) == 0.0


def test_cv_is_out_of_sample_and_picks_the_better_estimator():
    rng = np.random.default_rng(1)
    k = rng.uniform(10, 300, 120)
    good = k + rng.normal(0, 3, 120)
    bad = rng.uniform(10, 300, 120)
    tab = {"good": calib.evaluate_estimator(good, k), "bad": calib.evaluate_estimator(bad, k)}
    assert calib.pick_estimator(tab) == "good"
    assert tab["good"]["cv_tol"] > 0.8 > tab["bad"]["cv_tol"]


def test_evaluation_is_independent_of_row_order():
    rng = np.random.default_rng(3)
    k = rng.uniform(5, 300, 150)
    x = k + rng.normal(0, 12, 150)
    x[::9] += 120                                               # aberrants
    a = calib.evaluate_estimator(x, k)
    perm = rng.permutation(150)
    b = calib.evaluate_estimator(x[perm], k[perm])
    assert a["cv_tol"] == b["cv_tol"] and a["cv_tol_lower"] == b["cv_tol_lower"] and a["slope"] == b["slope"]


def test_challenger_needs_proof_to_replace_base_estimator():
    base = {"z_abs_max": {"cv_tol": 0.662, "cv_med_ae": 7.9}, "z_abs_p98": {"cv_tol": 0.660, "cv_med_ae": 7.9}}
    tie = dict(base, h_ent_max={"cv_tol": 0.6621, "cv_med_ae": 7.9})
    assert calib.pick_with_burden_of_proof(tie) == "z_abs_max"                     # ex æquo : on garde l'estimateur de base
    better = dict(base, h_ent_max={"cv_tol": 0.80, "cv_med_ae": 5.0})
    assert calib.pick_with_burden_of_proof(better) == "h_ent_max"                  # gain net : le challenger passe
    assert calib.pick_with_burden_of_proof(base) == "z_abs_max"
