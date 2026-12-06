import math
import random

import numpy as np
import pytest

import mesh3d as m

SQ = [(0, 0), (10, 0), (10, 10), (0, 10)]
HOLE = [(3, 3), (3, 7), (7, 7), (7, 3)]


def tri_area(poly, tris):
    return sum(abs(m._cross(poly[a], poly[b], poly[c])) / 2 for a, b, c in tris)


def test_triangulation_preserves_area_for_square_concave_and_holes():
    for outer, holes, area in [(SQ, [], 100.0), ([(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)], [], 64.0), (SQ, [HOLE], 84.0),
                               (SQ, [[(1, 1), (1, 3), (3, 3), (3, 1)], [(6, 6), (6, 8), (8, 8), (8, 6)]], 92.0)]:
        poly, tris, ok = m.triangulate(outer, holes)
        assert ok and tri_area(poly, tris) == pytest.approx(area, abs=1e-6)
        assert all(m._cross(poly[a], poly[b], poly[c]) > 0 for a, b, c in tris)         # toit vu d'en haut : antihoraire


def test_triangulation_is_orientation_independent():
    poly, tris, ok = m.triangulate(list(reversed(SQ)), [list(reversed(HOLE))])
    assert ok and tri_area(poly, tris) == pytest.approx(84.0)


def test_random_star_polygons_triangulate_exactly():
    bad = 0
    for s in range(150):
        rnd = random.Random(s)
        n = rnd.randint(6, 50)
        angs = [2 * math.pi * i / n for i in range(n)]
        ring = m._clean([(math.cos(a) * q, math.sin(a) * q) for a, q in ((a, rnd.uniform(3, 10)) for a in angs)])
        poly, tris, ok = m.triangulate(ring)
        bad += not (ok and abs(tri_area(poly, tris) - abs(m.signed_area(ring))) < 1e-6)
    assert bad == 0


def test_extrusion_walls_face_outward_and_wall_area_matches_perimeter():
    verts, tris, ok = m.extrude(SQ, [HOLE], 12.0)
    assert ok
    wall = 0.0
    for a, b, c in tris:
        p = [np.array(verts[i]) for i in (a, b, c)]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if all(abs(q[2] - 12) < 1e-9 for q in p):
            assert n[2] > 0                                                              # toit vers le haut
            continue
        wall += np.linalg.norm(n) / 2
        cen = sum(p) / 3
        inside_hole = 3 - 1e-9 <= cen[0] <= 7 + 1e-9 and 3 - 1e-9 <= cen[1] <= 7 + 1e-9      # les murs du trou sont sur son bord
        sign = np.dot(n, [cen[0] - 5, cen[1] - 5, 0])
        assert (sign < 0) if inside_hole else (sign > 0)                                 # trou : murs tournés vers le vide
    assert wall == pytest.approx((40 + 16) * 12)


def test_geojson_projection_and_multipolygon():
    d = 0.0009
    gj = {"type": "MultiPolygon", "coordinates": [[[[55.0, 25.0], [55.0 + d, 25.0], [55.0 + d, 25.0 + d], [55.0, 25.0 + d], [55.0, 25.0]]],
                                                    [[[55.01, 25.0], [55.01 + d, 25.0], [55.01 + d, 25.0 + d], [55.01, 25.0]]]]}
    polys = m.polygons_from_geojson(gj, 55.0, 25.0)
    assert len(polys) == 2 and len(polys[0][0]) == 4 and not polys[0][1]
    side = abs(polys[0][0][1][0] - polys[0][0][0][0])
    assert 85 < side < 95                                                                # 0,0009 deg ~ 90 m de large à 25 N
    assert m.polygons_from_geojson(None, 55, 25) == [] and m.polygons_from_geojson({"type": "Point", "coordinates": [0, 0]}, 0, 0) == []


def test_resolve_height_rules():
    assert m.resolve_height(None) == (6.0, True) and m.resolve_height(0) == (6.0, True) and m.resolve_height(float("nan")) == (6.0, True)
    assert m.resolve_height(1.2) == (3.0, False) and m.resolve_height(2000) == (600.0, False) and m.resolve_height(88) == (88.0, False)


def test_color_key_modes():
    assert m.color_key("tour", "dewa", False, "class") == "tour" and m.color_key("???", "dewa", False, "class") == "inconnu"
    assert m.color_key("tour", "dewa", False, "source") == "dewa" and m.color_key("tour", "gba", True, "source") == "defaut"


def test_glb_and_obj_are_consistent(tmp_path):
    ms = {"tour": m.Mesh(), "villa_maison": m.Mesh()}
    ms["tour"].add(*m.extrude(SQ, [HOLE], 100.0)[:2])
    ms["villa_maison"].add(*m.extrude(SQ, [], 5.0)[:2])
    g = tmp_path / "a.glb"
    n = m.write_glb(str(g), ms)
    doc, bl = m.read_glb_header(str(g))
    assert n == g.stat().st_size and [x["name"] for x in doc["meshes"]] == ["tour", "villa_maison"] and bl == doc["buffers"][0]["byteLength"]
    pos = doc["accessors"][0]
    assert pos["max"][1] == pytest.approx(100.0)                                         # Y vers le haut : la hauteur est sur l'axe Y
    for a in doc["accessors"]:
        assert doc["bufferViews"][a["bufferView"]]["byteOffset"] % 4 == 0
    m.write_obj(str(tmp_path / "a.obj"), str(tmp_path / "a.mtl"), ms)
    text = (tmp_path / "a.obj").read_text()
    n_v = text.count("\nv ")
    assert n_v == sum(len(x.v) // 3 for x in ms.values()) and "usemtl tour" in text and "mtllib a.mtl" in text
    max_ref = max(int(i) for line in text.splitlines() if line.startswith("f ") for i in line.split()[1:])
    assert max_ref == n_v
    with pytest.raises(ValueError):
        (tmp_path / "bad.glb").write_bytes(b"x" * 40)
        m.read_glb_header(str(tmp_path / "bad.glb"))


def test_hidden_inner_keeps_taller_parts_and_hides_covered_ones():
    pairs = [("pod_in", "pod", 1.0, 0.2), ("tower", "podium", 1.0, 0.1), ("twin", "twin_big", 1.0, 0.95), ("edge", "big", 0.6, 0.3),
             ("unk", "pod", None, 0.5)]
    h = {"pod_in": 20.0, "pod": 20.0, "tower": 150.0, "podium": 30.0, "twin": 80.0, "twin_big": 100.0, "edge": 5.0, "big": 50.0, "unk": 1.0}
    assert m.hidden_inner(pairs, h) == {"pod_in", "twin"}        # tour sur podium gardée ; recouvrement partiel ou inconnu : gardé
