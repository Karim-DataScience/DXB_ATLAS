import numpy as np
import pytest

pytest.importorskip("scipy")
pytest.importorskip("sklearn")
import ml_classify as mc  # noqa: E402


def synthetic(n=300, seed=0):
    rng = np.random.default_rng(seed)
    cx, cy = rng.uniform(0, 4000, n), rng.uniform(0, 4000, n)
    big = rng.random(n) < 0.5
    side = np.where(big, 45.0, 12.0) * rng.uniform(0.9, 1.1, n)
    area, perim = side * side, 4 * side
    y = np.where(big, "immeuble_residentiel", "villa_maison")
    X = mc.build_features(area, perim, side, side, [None] * n, [None] * n, cx, cy)
    groups = (cx // 500).astype(int) * 100 + (cy // 500).astype(int)
    return X, y, groups


def test_feature_matrix_shape_and_compactness():
    X, _, _ = synthetic(50)
    assert X.shape == (50, len(mc.FEATURES))
    comp = X[:, mc.FEATURES.index("compactness")]
    assert np.allclose(comp, np.pi / 4, atol=1e-6)       # un carré : 4*pi*s^2 / (4s)^2 = pi/4


def test_spatial_cv_beats_baseline_on_separable_classes():
    X, y, g = synthetic()
    m = mc.train_eval(X, y, g)
    assert m["accuracy"] > 0.9 and m["accuracy"] > m["baseline_accuracy"]


def test_fit_predict_returns_probabilities():
    X, y, _ = synthetic()
    _, pred, proba = mc.fit_predict(X, y, X[:10])
    assert len(pred) == 10 and (proba >= 0.5).all()


def test_constant_and_all_nan_columns_do_not_crash():
    X, y, g = synthetic()
    X = X.copy()
    X[:, mc.FEATURES.index("floors")] = 7.0       # colonne constante (en plus de height entièrement vide)
    m = mc.train_eval(X, y, g)
    assert "per_class" in m and set(m["per_class"]) == {"immeuble_residentiel", "villa_maison"}
