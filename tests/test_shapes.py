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


def test_rounding_waves_profile_and_lancet():
    assert max(x + y for x, y in shapes.round_corners(SQUARE, 5)) < 38          # le coin (20, 20) est arrondi
    assert shapes.profile([(0, 1), (0.5, 1.2), (1, 0.8)], 0.5) == 1.2
    p = dict(shapes.default("balcons", 100), arrondi=4.0, onde=1.5, couronne="plat")
    _, relief = shapes.build(SQUARE, 0, 100, p)
    radii = {round(((x - 10) ** 2 + (y - 10) ** 2) ** 0.5) for x, y, z in relief[0] if 3.4 < z < 3.6}
    assert len(radii) >= 4                                                       # la saillie varie le long du contour
    walls, _ = shapes.build([(0, 0), (40, 0), (40, 10), (0, 10)], 0, 100, dict(shapes.default(None, 100), dalle=0, couronne="lancette"))
    top = [v for v in walls[0] if v[2] > 99.9]
    assert max(v[0] for v in top) - min(v[0] for v in top) < 3 and max(v[1] for v in top) - min(v[1] for v in top) > 9
    assert "sin" in shapes.formula(p, 100) and "Arrondi_4m" in shapes.formula(p, 100)


def test_slot_fins_spacing_and_oversized_footprint():
    import parts
    ring = shapes.resample(SQUARE, 96)
    out, groups = shapes.slot(ring, 6, 3, [0])
    assert min(out[i][0] for i in groups[0][1:-1]) < 17.5 and out[groups[0][0]] == ring[groups[0][0]]
    p, warns = shapes.parse_row({"fente_m": "6", "fente_azimut": "0/180", "relief_couleur": "#CDBB95", "ailettes_pas": "4"}, shapes.default(None, 100))
    assert not warns and p["azimuts"] == [0, 180] and p["couleur"] == "cdbb95" and p["propre"]
    walls, relief = shapes.build(SQUARE, 0, 100, p)
    assert len(relief[1]) > 500
    by = {"a": (0.5, [("p", 356.0, None, "{}")]), "b": (0.5, [("q", 356.0, 300.0, "{}")])}
    rows, podium = parts.raise_towers([("a", "tour", 356.0, "osm", "{}", "A"), ("b", "tour", 356.0, "osm", "{}", "B")], by)
    assert podium == {"a": 24.0} and rows[0][2] == 356.0                        # b : partie haute flottante, pas un fût
