import json

import shapes

SQUARE = [(0, 0), (20, 0), (20, 20), (0, 20)]


def _zs(part):
    return [v[2] for v in part[0]]


def test_default_tower_has_relief_and_keeps_height():
    walls, relief = shapes.build(SQUARE, 0, 100, shapes.default("balcons", 100))
    assert max(_zs(walls)) == 100 and min(_zs(walls)) == 0 and len(relief[1]) > 100
    assert max(v[0] for v in relief[0]) > 20.5                      # les dalles dépassent l'emprise


def test_taper_setback_and_twist_follow_the_formula():
    p = dict(shapes.default(None, 100), dalle=0, couronne="plat", fuselage=0.5)
    walls, _ = shapes.build(SQUARE, 0, 100, p)
    top = [v for v in walls[0] if v[2] == 100]
    assert abs(max(v[0] for v in top) - 15) < 1e-6                   # demi-largeur 10 -> 5 autour du centre (10, 10)
    p = dict(p, fuselage=1.0, retraits=[(0.5, 0.5)])
    walls, _ = shapes.build(SQUARE, 0, 100, p)
    assert abs(max(v[0] for v in walls[0] if v[2] == 100) - 15) < 1e-6 and max(v[0] for v in walls[0] if v[2] == 0) == 20
    p = dict(p, retraits=[], torsion=45.0)
    walls, _ = shapes.build(SQUARE, 0, 100, p)
    assert max(v[0] for v in walls[0] if v[2] == 100) > 23           # le carré a tourné de 45 degrés


def test_every_crown_builds_and_stays_near_the_height():
    for crown in shapes.COURONNES:
        walls, relief = shapes.build(SQUARE, 0, 150, dict(shapes.default("lames", 150), couronne=crown))
        assert walls[1] and 149 <= max(_zs(walls)) <= 150.1 and max(_zs(relief)) <= 150 + 0.09 * 150 + 1e-6


def test_csv_row_is_validated():
    p, warns = shapes.parse_row({"nom": "T", "fuselage": "0,8", "retraits": "0.7:0.8/x", "couronne": "igloo"}, shapes.default(None, 100))
    assert p["fuselage"] == 0.8 and p["retraits"] == [(0.7, 0.8)] and p["couronne"] == "edicule" and len(warns) == 2


def test_export_shapes_listed_towers_only():
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location("e_s", os.path.join(os.path.dirname(__file__), "..", "src", "14_export_3d.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    geo = json.dumps({"type": "Polygon", "coordinates": [[[55.27, 25.19], [55.2703, 25.19], [55.2703, 25.1903], [55.27, 25.1903], [55.27, 25.19]]]})
    rows = [("a", "tour", 100.0, "dewa", geo, "A"), ("b", "tour", 100.0, "dewa", geo, "B")]
    meshes, m = mod.build_meshes(rows, 55.27, 25.19, 6.0, 3.0, 850.0, "class", formes={"a": shapes.default("balcons", 100)})
    assert m["volumes_shaped"] == 1 and meshes["toiture"].n_tris > 0
