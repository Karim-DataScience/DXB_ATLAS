import numpy as np
import pytest

import vision_clip as vc


def test_class_logits_averages_prompts_per_class():
    L = np.array([[1.0, 3.0, 10.0]])               # 3 prompts : 2 pour la classe 0, 1 pour la classe 1
    out = vc.class_logits(L, owner=[0, 0, 1], n_classes=2)
    assert out.tolist() == [[2.0, 10.0]]


def test_softmax_rows_sum_to_one_and_keep_order():
    p = vc.softmax(np.array([[1.0, 2.0, 3.0], [0.0, 0.0, 0.0]]))
    assert np.allclose(p.sum(axis=1), 1.0) and p[0].argmax() == 2 and np.allclose(p[1], 1 / 3)


def test_aggregate_averages_photos():
    cls, proba, P = vc.aggregate([np.array([0.9, 0.1]), np.array([0.3, 0.7])], ["tour", "autre"])
    assert cls == "tour" and proba == pytest.approx(0.6) and P.sum() == pytest.approx(1.0)


def test_evaluate_accuracy_confusion_and_unsure_ignored():
    pred = {"a": ("tour", 0.9), "b": ("autre", 0.4), "c": ("tour", 0.8), "d": ("autre", 0.99)}
    labels = {"a": "tour", "b": "tour", "c": "tour", "d": "je_ne_sais_pas", "zzz": "tour"}
    m = vc.evaluate(pred, labels, accept=0.6)
    assert m["n"] == 3 and m["accuracy"] == pytest.approx(0.667, abs=1e-3)
    assert m["confusion_human_to_pred"] == {"tour": {"tour": 2, "autre": 1}}
    assert m["accuracy_when_confident"] == 1.0 and m["coverage_when_confident"] == pytest.approx(0.667, abs=1e-3)
    assert vc.evaluate({}, {"a": "tour"}) == {"n": 0}


def test_mean_embedding_is_unit_norm():
    v = vc.mean_embedding([np.array([1.0, 0.0]), np.array([0.0, 1.0])])
    assert np.linalg.norm(v) == pytest.approx(1.0)


def test_linear_probe_learns_separable_embeddings():
    pytest.importorskip("sklearn")
    rng = np.random.default_rng(0)
    centers = {"tour": rng.normal(size=16), "villa_maison": rng.normal(size=16), "autre": rng.normal(size=16)}
    X = np.stack([c + 0.15 * rng.normal(size=16) for c in centers.values() for _ in range(20)])
    y = np.array([k for k in centers for _ in range(20)])
    pred, proba = vc.probe_cv(X, y, C=0.1, n_splits=5)
    assert (pred == y).mean() > 0.9 and ((proba >= 0) & (proba <= 1)).all()
    cls, p = vc.probe_fit_predict(X, y, X[:5], C=0.1)
    assert list(cls) == ["autre"] * 5 or set(cls) <= set(centers)
    assert vc.probe_cv(X[:3], np.array(["a", "b", "c"])) is None          # classes trop rares : pas de validation croisée


def test_aggregate_visible_ignores_photos_where_building_is_hidden():
    classes = ["tour", "villa_maison", "autre"]               # « autre » = bâtiment non visible
    hidden = np.array([0.02, 0.02, 0.96])
    tower = np.array([0.80, 0.10, 0.10])
    cls, proba, vec = vc.aggregate_visible([hidden, hidden, tower], classes, nv=2)
    assert cls == "tour" and vec.sum() == pytest.approx(1.0) and proba < 0.9      # la moyenne simple dirait « autre »
    assert vc.aggregate([hidden, hidden, tower], classes)[0] == "autre"
    cls2, p2, _ = vc.aggregate_visible([hidden, hidden], classes, nv=2)
    assert cls2 == "autre" and p2 == pytest.approx(0.96)


def test_photo_weights_and_weighted_embedding():
    w = vc.photo_weights([np.array([0.0, 1.0]), np.array([1.0, 0.0])], nv=1)
    assert w[0] == pytest.approx(0.02) and w[1] == pytest.approx(1.0)
    v = vc.weighted_mean_embedding([np.array([1.0, 0.0]), np.array([0.0, 1.0])], [0.02, 1.0])
    assert np.linalg.norm(v) == pytest.approx(1.0) and v[1] > v[0]


def test_stack_uses_extra_features_to_fix_a_weak_embedding_signal():
    pytest.importorskip("sklearn")
    rng = np.random.default_rng(1)
    y = np.array(["tour"] * 25 + ["villa_maison"] * 25)
    X = rng.normal(size=(50, 16))                              # embeddings sans information
    extra = np.where(y[:, None] == "tour", 3.0, -3.0) + 0.3 * rng.normal(size=(50, 2))   # ex. géométrie informative
    pred, proba = vc.stack_cv(X, y, extra, C1=0.1, C2=1.0)
    assert (pred == y).mean() > 0.9 and ((proba >= 0) & (proba <= 1)).all()
    cls, p = vc.stack_fit_predict(X, y, extra, X[:4], extra[:4])
    assert list(cls) == ["tour"] * 4 and len(p) == 4


def _pts_ahead(dist_m, half_width_m, lat0=25.0, lon0=55.0, heading_east=False):
    kx, ky = 111320.0 * np.cos(np.radians(lat0)), 110574.0
    if heading_east:
        return [(lon0 + dist_m / kx, lat0 + s * half_width_m / ky) for s in (-1, 1)]
    return [(lon0 + s * half_width_m / kx, lat0 + dist_m / ky) for s in (-1, 1)]


def test_crop_box_building_straight_ahead_is_centered_and_narrower_when_farther():
    near = vc.crop_box(55.0, 25.0, 0.0, _pts_ahead(30, 10))
    far = vc.crop_box(55.0, 25.0, 0.0, _pts_ahead(150, 10))
    assert near[0] < 0.5 < near[1] and far[0] < 0.5 < far[1]
    assert (near[0] + near[1]) / 2 == pytest.approx(0.5, abs=0.01)
    assert (far[1] - far[0]) < (near[1] - near[0])
    assert (far[1] - far[0]) >= 0.25 - 1e-9                      # largeur minimale


def test_crop_box_respects_heading_and_rejects_buildings_behind_or_aside():
    east = _pts_ahead(60, 10, heading_east=True)
    assert vc.crop_box(55.0, 25.0, 90.0, east) is not None                 # cap est : le bâtiment est devant
    assert vc.crop_box(55.0, 25.0, 270.0, east) is None                    # cap ouest : il est derrière
    assert vc.crop_box(55.0, 25.0, 0.0, east) is None                      # cap nord : il est à 90 degrés, hors champ


def test_polygon_points_parses_wkt():
    pts = vc.polygon_points("POLYGON((55.1 25.0, 55.2 25.0, 55.2 25.1, 55.1 25.0))")
    assert pts[0] == (55.1, 25.0) and len(pts) == 4
    assert len(vc.polygon_points("MULTIPOLYGON(((1 2, 3 4, 5 6, 1 2)))")) == 4


def test_mcnemar_exact_and_binomial_tail():
    p, a, b = vc.mcnemar_exact([True] * 10 + [False] * 2, [False] * 10 + [True] * 2)
    assert (a, b) == (10, 2) and 0.03 < p < 0.04                      # 10 contre 2 : exact bilatéral = 0.0386
    assert vc.mcnemar_exact([True, False], [True, False]) == (1.0, 0, 0)
    assert vc.mcnemar_exact([True] * 5, [False] * 5)[0] == pytest.approx(0.0625)
    assert vc.binom_ge(29, 48, 20 / 48) == pytest.approx(0.0069, abs=5e-4)
    assert vc.binom_ge(0, 10, 0.3) == pytest.approx(1.0)


def test_evaluate_reports_majority_baseline_and_recall_by_class():
    labels = {f"a{i}": "autre" for i in range(6)} | {f"t{i}": "tour" for i in range(4)}
    pred = {b: ("autre", 0.9) for b in labels}
    pred["t0"] = ("tour", 0.9)
    m = vc.evaluate(pred, labels)
    assert m["majority_baseline"] == pytest.approx(0.6) and m["accuracy"] == pytest.approx(0.7)
    assert m["recall_by_class"]["autre"] == {"n": 6, "recall": 1.0}
    assert m["recall_by_class"]["tour"] == {"n": 4, "recall": 0.25}
    assert 0 <= m["p_vs_majority"] <= 1
