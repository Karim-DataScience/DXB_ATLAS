import json
import math

import numpy as np
import pytest

import dronepath
import mesh3d
import scene_layers as sl


def area_xy(verts, tris):
    return sum(abs(mesh3d._cross(verts[a][:2], verts[b][:2], verts[c][:2])) / 2 for a, b, c in tris)


def test_ribbon_straight_line_has_expected_area_and_faces_up():
    v, t = sl.ribbon([(0, 0), (10, 0), (30, 0)], 6.0, 0.35)
    assert area_xy(v, t) == pytest.approx(30 * 6.0) and all(p[2] == 0.35 for p in v)
    for a, b, c in t:
        n = np.cross(np.array(v[b]) - np.array(v[a]), np.array(v[c]) - np.array(v[a]))
        assert n[2] > 0                                                              # vers le haut, quel que soit le sens de la ligne
    v2, t2 = sl.ribbon([(30, 0), (10, 0), (0, 0)], 6.0, 0.0)
    assert area_xy(v2, t2) == pytest.approx(180.0) and all(np.cross(np.array(v2[b]) - np.array(v2[a]), np.array(v2[c]) - np.array(v2[a]))[2] > 0 for a, b, c in t2)


def test_ribbon_corner_is_mitered_and_limited():
    v, t = sl.ribbon([(0, 0), (10, 0), (10, 10)], 4.0, 0.0)                         # angle droit
    assert len(v) == 6 and len(t) == 4 and 70 < area_xy(v, t) * 1 / 1 < 100
    v, t = sl.ribbon([(0, 0), (10, 0), (0.1, 0.5)], 4.0, 0.0)                       # presque demi-tour : biseau plafonné
    far = max(math.hypot(x - 10, y) for x, y, _ in v[2:4])                           # les deux sommets du coude
    assert far <= 2.0 * 2.0 + 1e-9                                                   # biseau plafonné à 2 x demi-largeur : pas de pointe à l'infini
    assert sl.ribbon([(1, 1)], 3.0, 0.0) == ([], []) and sl.ribbon([(1, 1), (1, 1)], 3.0, 0.0) == ([], [])


def test_flat_polygon_area_with_hole():
    v, t, ok = sl.flat_polygon([(0, 0), (10, 0), (10, 10), (0, 10)], [[(3, 3), (3, 7), (7, 7), (7, 3)]], 0.0)
    assert ok and area_xy(v, t) == pytest.approx(84.0)


def test_tree_is_closed_outward_and_small():
    (tv, tt), (cv, ct) = sl.tree(0, 0, 7.0, 2.0)
    assert len(tt) + len(ct) < 40 and max(p[2] for p in cv) == pytest.approx(7.0)
    for a, b, c in ct:                                                               # couronne : normales vers l'extérieur (loin de son centre)
        p = [np.array(cv[i]) for i in (a, b, c)]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        assert np.dot(n, sum(p) / 3 - np.array([0, 0, 4.3])) > 0


def lonlat_line(coords):
    return json.dumps({"type": "LineString", "coordinates": coords})


def test_build_layers_counts_and_keys():
    meshes = {}
    lon0, lat0 = 55.14, 25.08
    d = 0.001
    roads = [("r1", "primary", lonlat_line([[lon0, lat0], [lon0 + d, lat0], [lon0 + d, lat0 + d]])),
             ("r2", "footway", lonlat_line([[lon0, lat0], [lon0, lat0 + d]])), ("r3", None, json.dumps({"type": "Point", "coordinates": [0, 0]}))]
    m = sl.build_roads(meshes, roads, lon0, lat0)
    assert m["road_segments"] == 1 and m["path_segments"] == 1 and m["road_by_class"] == {"primary": 1, "footway": 1} and set(meshes) == {"road", "path"}
    poly = json.dumps({"type": "Polygon", "coordinates": [[[lon0, lat0], [lon0 + d, lat0], [lon0 + d, lat0 + d], [lon0, lat0 + d], [lon0, lat0]]]})
    ring = [[lon0 + 0.01 * math.cos(2 * math.pi * i / 5000), lat0 + 0.01 * math.sin(2 * math.pi * i / 5000)] for i in range(5000)]
    big = json.dumps({"type": "Polygon", "coordinates": [ring + [ring[0]]]})
    w = sl.build_water(meshes, [("w1", poly), ("w2", lonlat_line([[lon0, lat0], [lon0 + d, lat0]])), ("w3", big)], lon0, lat0)
    assert w["water_polygons"] == 1 and w["water_lines"] == 1 and w["water_skipped"] == 1 and "water" in meshes
    tr = sl.build_trees(meshes, [(lon0, lat0), (lon0 + d, lat0)], lon0, lat0)
    assert tr["trees"] == 2 and meshes["tree"].n_tris == 24 and meshes["trunk"].n_tris == 2 * 10
    g = sl.build_ground(meshes, (-500, -400, 500, 400), margin=100)
    assert g["ground_extent_m"] == [1200, 1000] and meshes["ground"].n_tris == 2


def test_layers_have_colors_and_glb_roundtrip(tmp_path):
    meshes = {}
    sl.build_ground(meshes, (-50, -50, 50, 50))
    sl.build_trees(meshes, [(55.0, 25.0)], 55.0, 25.0)
    b = mesh3d.Mesh()
    b.add(*mesh3d.extrude([(0, 0), (10, 0), (10, 10), (0, 10)], [], 30.0)[:2])
    meshes["tour"] = b
    g = tmp_path / "s.glb"
    mesh3d.write_glb(str(g), meshes)
    doc, _ = mesh3d.read_glb_header(str(g))
    names = [x["name"] for x in doc["materials"]]
    assert set(names) == {"ground", "tree", "trunk", "tour"}
    col = {x["name"]: x["pbrMetallicRoughness"]["baseColorFactor"][:3] for x in doc["materials"]}
    assert col["tree"] == list(mesh3d.LAYER_COLORS["tree"]) and col["tour"] == list(mesh3d.CLASS_COLORS["tour"])


def test_landmarks_centre_radius_and_order():
    sq = lambda x, d: json.dumps({"type": "Polygon", "coordinates": [[[x, 25.0], [x + d, 25.0], [x + d, 25.0 + d], [x, 25.0 + d], [x, 25.0]]]})   # noqa: E731
    rows = [("a", "Petite", "tour", 100.0, "dewa", sq(55.0, 0.0002)), ("b", None, "tour", 400.0, "osm_overture", sq(55.001, 0.0004)), ("c", "X", "inconnu", 5.0, "gba", None)]
    out = sl.landmarks(rows, 55.0, 25.0, top=2)
    assert [o["id"] for o in out] == ["b", "a"] and out[0]["name"] == "" and out[0]["height_m"] == 400.0
    assert 90 < out[0]["east_m"] < 130 and out[0]["radius_m"] > 25


def test_spiral_descent_endpoints_turns_and_look_target():
    pts = dronepath.spiral_descent(100, 200, 420, 5, 90, 60, turns=2, n=61)
    assert pts[0][2] == pytest.approx(420) and pts[-1][2] == pytest.approx(5)
    assert math.hypot(pts[0][0] - 100, pts[0][1] - 200) == pytest.approx(90) and math.hypot(pts[-1][0] - 100, pts[-1][1] - 200) == pytest.approx(60)
    zs = [p[2] for p in pts]
    assert all(b <= a + 1e-9 for a, b in zip(zs, zs[1:]))                            # descente monotone
    assert dronepath.look_target(pts[-1], 100, 200, 420, 5)[2] == 5                  # jamais sous le sol
    assert dronepath.look_target((0, 0, 300), 100, 200, 420, 5)[2] == pytest.approx(288) and dronepath.frames(20, 30) == 600


def test_geometry_collection_from_clipping_is_supported():
    poly = {"type": "Polygon", "coordinates": [[[55.0, 25.0], [55.001, 25.0], [55.001, 25.001], [55.0, 25.001], [55.0, 25.0]]]}
    line = {"type": "LineString", "coordinates": [[55.0, 25.0], [55.002, 25.0]]}
    gc = json.dumps({"type": "GeometryCollection", "geometries": [poly, line]})
    assert len(mesh3d.polygons_from_geojson(gc, 55.0, 25.0)) == 1 and len(sl.lines_from_geojson(gc, 55.0, 25.0)) == 1
