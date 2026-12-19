import math

import numpy as np
import pytest

import scatter as sc
import scene_layers as sl


def square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_road_quads_have_the_requested_width_and_one_quad_per_segment():
    quads = sc.road_quads([(0, 0), (10, 0), (10, 10)], 4.0)
    assert len(quads) == 2
    ys = [p[1] for p in quads[0][0]]
    assert max(ys) - min(ys) == pytest.approx(4.0)
    assert sc.road_quads([(0, 0), (0, 0)], 4.0) == []


def test_free_mask_keeps_grass_and_removes_buildings_roads_and_water():
    grass = [[square(0, 0, 100, 100)]][0]
    blocked = [[square(10, 10, 30, 30)], [square(0, 50, 100, 54)]]       # un bâtiment et une route
    free = sc.free_mask([grass], blocked, 0.0, 0.0, 1.0, 100, 100)
    assert free[70, 70] and not free[20, 20] and not free[52, 50]
    assert free.sum() == pytest.approx(100 * 100 - 20 * 20 - 100 * 4, abs=60)
    assert not sc.free_mask([], blocked, 0.0, 0.0, 1.0, 100, 100).any()


def test_scatter_respects_min_distance_stays_in_free_cells_and_is_deterministic():
    free = np.zeros((200, 200), bool)
    free[20:180, 20:180] = True
    a = sc.scatter_points(free, 0.0, 0.0, 1.0, 9.0, seed=7, max_points=5000)
    b = sc.scatter_points(free, 0.0, 0.0, 1.0, 9.0, seed=7, max_points=5000)
    c = sc.scatter_points(free, 0.0, 0.0, 1.0, 9.0, seed=8, max_points=5000)
    assert a == b and a != c and len(a) > 100
    pts = np.array(a)
    d = np.hypot(pts[:, None, 0] - pts[None, :, 0], pts[:, None, 1] - pts[None, :, 1]) + np.eye(len(pts)) * 1e9
    assert d.min() >= 9.0
    assert pts[:, 0].min() >= 19.4 and pts[:, 0].max() <= 180.6                    # reste dans les cellules libres (à la gigue d'une demi-cellule près)


def test_scatter_caps_the_number_of_points_and_handles_empty_masks():
    free = np.ones((300, 300), bool)
    assert len(sc.scatter_points(free, 0.0, 0.0, 1.0, 5.0, max_points=50)) == 50
    assert sc.scatter_points(np.zeros((10, 10), bool), 0.0, 0.0, 1.0, 5.0) == []


def test_plan_trees_is_deterministic_with_plausible_sizes_and_mix():
    pts = [(float(i), 0.0) for i in range(500)]
    a, b = sc.plan_trees(pts, 42), sc.plan_trees(pts, 42)
    assert a == b and len(a) == 500
    kinds = [t["kind"] for t in a]
    assert 0.6 < kinds.count("palm") / 500 < 0.8
    assert all(7.0 <= t["height"] <= 12.0 for t in a if t["kind"] == "palm") and all(5.0 <= t["height"] <= 9.0 for t in a if t["kind"] == "tree")


def test_palm_geometry_is_valid_and_build_scattered_fills_trunk_and_tree_meshes():
    (tv, tt), (cv, ct) = sl.palm(10.0, 20.0, 9.0, 0.3)
    assert len(tt) == 10 and len(ct) == 28
    assert max(i for t in tt for i in t) < len(tv) and max(i for t in ct for i in t) < len(cv)
    assert max(v[2] for v in cv) == pytest.approx(9.0 * 0.92 + 0.35) and min(v[2] for v in tv) == 0.0
    assert all(math.hypot(v[0] - 10.0, v[1] - 20.0) <= 9.0 * 0.42 + 0.01 for v in cv)       # palmes dans un rayon de 0,42 h
    meshes = {}
    out = sl.build_scattered(meshes, sc.plan_trees([(0.0, 0.0), (10.0, 0.0), (20.0, 0.0), (30.0, 0.0)], 3))
    assert out["scattered_palms"] + out["scattered_trees"] == 4 and "trunk" in meshes and "tree" in meshes


# ---------------------------------------------------------------- détails de routes
def test_dash_segments_on_a_straight_road_respect_dash_gap_and_end_margin():
    dashes = sl.dash_segments([(0, 0), (100, 0)], dash=3.0, gap=6.0, end_margin=8.0)
    starts = [d[0][0] for d in dashes]
    assert starts[0] == pytest.approx(8.0) and all(b - a == pytest.approx(9.0) for a, b in zip(starts, starts[1:]))
    assert all(math.hypot(d[-1][0] - d[0][0], d[-1][1] - d[0][1]) == pytest.approx(3.0) for d in dashes)
    assert dashes[-1][-1][0] <= 100 - 8.0 + 1e-6 and len(dashes) == 10
    assert sl.dash_segments([(0, 0), (10, 0)]) == [] and sl.dash_segments([(0, 0)]) == []


def test_dash_crossing_a_corner_follows_the_bend_and_keeps_its_length():
    dashes = sl.dash_segments([(0, 0), (10, 0), (10, 10)], dash=4.0, gap=3.0, end_margin=0.0)       # le tiret de 7 à 11 m franchit le coin
    bent = [d for d in dashes if len(d) == 3]
    assert bent and sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(bent[0], bent[0][1:])) == pytest.approx(4.0)


def test_build_road_details_adds_sidewalks_and_markings_only_where_plausible():
    import json
    line = json.dumps({"type": "LineString", "coordinates": [[55.0, 25.0], [55.002, 25.0]]})         # ~ 200 m
    meshes = {}
    feats = [("a", "secondary", line), ("b", "motorway", line), ("c", "service", line), ("d", "footway", line)]
    m = sl.build_road_details(meshes, feats, 55.0, 25.0)
    assert m["sidewalk_segments"] == 1 and m["marking_dashes"] > 10              # seule la secondaire reçoit trottoirs et tirets
    assert "marking" in meshes and "path" in meshes
    zs = [v[2] for v in meshes["path"].vertices] if hasattr(meshes["path"], "vertices") else [sl.Z_SIDEWALK]
    assert all(z == pytest.approx(sl.Z_SIDEWALK) for z in zs)
    assert sl.Z_SIDEWALK < sl.Z_PATH < sl.Z_ROAD
