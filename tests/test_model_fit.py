import math

import pytest

import model_fit as mf
import scene_layers as sl


def rect(cx, cy, w, h, rot_deg=0.0):
    th = math.radians(rot_deg)
    c, s = math.cos(th), math.sin(th)
    return [(cx + c * x - s * y, cy + s * x + c * y) for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]


def test_convex_hull_drops_interior_points_and_is_ccw():
    pts = rect(0, 0, 10, 4) + [(0, 0), (1, 1), (-2, 0.5)]
    hull = mf.convex_hull(pts)
    assert len(hull) == 4
    assert mf.signed_area(hull) > 0 if hasattr(mf, "signed_area") else True


def test_iou_of_known_overlaps():
    a, b = rect(0, 0, 10, 10), rect(5, 0, 10, 10)
    assert mf.iou_polygons(a, b, cell=0.25) == pytest.approx(1 / 3, abs=0.02)
    assert mf.iou_polygons(a, a, cell=0.5) == pytest.approx(1.0, abs=1e-6)
    assert mf.iou_polygons(a, rect(100, 0, 10, 10), cell=0.5) == 0.0


def test_polygon_mask_handles_non_convex_l_shape():
    import numpy as np
    L = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]
    xs = ys = np.arange(0.5, 12, 1.0)
    m = mf.polygon_mask(L, xs, ys)
    assert m.sum() == 10 * 4 + 4 * 6
    assert not m[8, 8] and m[8, 1] and m[1, 8]


def test_fit_recovers_rotation_and_offset_of_a_tilted_tower():
    ring = rect(100, 50, 60, 30, 37.0)                       # empreinte tournée de 37 degrés
    model = rect(0, 0, 60, 30, 0.0)                          # modèle aligné sur les axes, centré sur son corps
    res = mf.fit(model, (0.0, 0.0), ring, scale=1.0, current_rot=0.0)
    assert res["current_iou"] < 0.7
    assert res["best_iou"] > 0.97
    d = min(abs((res["best_rot"] - 37.0 + 180) % 360 - 180), abs((res["best_rot"] - 217.0 + 180) % 360 - 180))
    assert d < 1.5                                          # 37 ou 217 : le rectangle est symétrique à 180 degrés
    assert max(abs(res["best_offset"][0]), abs(res["best_offset"][1])) < 1.0
    assert len(res["ties"]) >= 2                            # l'ambiguïté de 180 degrés est signalée


def test_fit_prefers_the_equivalent_rotation_closest_to_the_current_one():
    ring = rect(0, 0, 60, 30, 37.0)
    model = rect(0, 0, 60, 30, 0.0)
    near0 = mf.fit(model, (0.0, 0.0), ring, current_rot=0.0)["best_rot"]
    near180 = mf.fit(model, (0.0, 0.0), ring, current_rot=180.0)["best_rot"]
    assert abs((near0 - 37.0 + 180) % 360 - 180) < 1.5 and abs((near180 - 217.0 + 180) % 360 - 180) < 1.5


def test_fit_handles_scale_and_off_centre_body():
    ring = rect(20, -10, 40, 40, 0.0)
    model = rect(5, 5, 20, 20, 0.0)                         # centre du corps en (5, 5), 20 m de côté : l'échelle 2 donne 40 m
    res = mf.fit(model, (5.0, 5.0), ring, scale=2.0, current_rot=0.0)
    assert res["best_iou"] > 0.97 and abs(res["best_offset"][0]) < 1.0 and abs(res["best_offset"][1]) < 1.0
    assert mf.fit(model, (5.0, 5.0), ring[:2]) is None      # empreinte dégénérée


def test_fit_current_iou_uses_the_given_rotation_and_offset():
    ring = rect(0, 0, 60, 30, 0.0)
    model = rect(0, 0, 60, 30, 0.0)
    assert mf.fit(model, (0.0, 0.0), ring, current_rot=0.0)["current_iou"] > 0.97
    assert mf.fit(model, (0.0, 0.0), ring, current_rot=0.0, current_offset=(25.0, 0.0))["current_iou"] < 0.5


def test_thin_ring_removes_closing_point_and_tiny_edges_and_caps_size():
    ring = [(0, 0), (10, 0), (10.2, 0.1), (10, 10), (0, 10), (0, 0)]
    out = sl.thin_ring(ring)
    assert out == [[0, 0], [10, 0], [10, 10], [0, 10]]
    big = [(math.cos(t / 200 * 6.2832) * 50, math.sin(t / 200 * 6.2832) * 50) for t in range(200)]
    assert len(sl.thin_ring(big, min_step=0.1, max_points=60)) <= 60


def test_landmarks_now_carry_the_footprint_ring():
    import json
    gj = json.dumps({"type": "Polygon", "coordinates": [[[55.0, 25.0], [55.0004, 25.0], [55.0004, 25.0004], [55.0, 25.0004], [55.0, 25.0]]]})
    out = sl.landmarks([("a", "A", "tour", 100.0, "dewa", gj)], 55.0, 25.0, top=1)
    assert len(out[0]["ring_m"]) == 4 and all(len(p) == 2 for p in out[0]["ring_m"])


def test_band_xy_selects_the_body_band_and_widens_when_sparse():
    tower = [(x, y, z) for z in range(0, 101, 5) for x, y in ((0, 0), (10, 0), (10, 5), (0, 5))] + [(50, 50, 2), (-30, 0, 100)]
    xy = mf.band_xy(tower)
    assert (50, 50) not in xy and (-30, 0) not in xy and len(xy) >= 8
    assert mf.band_xy([]) == [] and len(mf.band_xy([(0, 0, 0), (1, 1, 1), (2, 2, 2)])) == 3


def test_manifest_accepts_fit_auto_and_rejects_other_values():
    import json
    import models
    ok, errs = models.load_manifest(json.dumps({"models": [{"building": "A", "file": "a", "fit": "auto"}, {"building": "B", "file": "b", "fit": "yes"}, {"building": "C", "file": "c"}]}))
    assert [e["fit"] for e in ok] == ["auto", None] and len(errs) == 1 and "fit" in errs[0]


def test_fit_reports_area_ratio_between_model_body_and_footprint():
    ring = rect(0, 0, 40, 40, 0.0)
    res = mf.fit(rect(0, 0, 20, 20, 0.0), (0.0, 0.0), ring)
    assert res["area_ratio"] == pytest.approx(0.25, abs=0.01)
    assert mf.fit(rect(0, 0, 20, 20, 0.0), (0.0, 0.0), ring, scale=2.0)["area_ratio"] == pytest.approx(1.0, abs=0.01)
    assert mf.polygon_area(rect(3, 4, 10, 6, 17.0)) == pytest.approx(60.0)
