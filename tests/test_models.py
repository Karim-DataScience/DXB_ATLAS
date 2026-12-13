import json
import math

import models

IDX = [{"name": "Princess Tower", "height_m": 414.0, "east_m": 430.7, "north_m": 684.2}, {"name": "Dusit Princess Residence", "height_m": 174.0, "east_m": 10.0, "north_m": 20.0}]


def test_manifest_validation_reports_bad_entries_and_keeps_good_ones():
    ok, errs = models.load_manifest(json.dumps({"models": [{"building": "A", "file": "a.glb"}, {"file": "b.glb"}, {"building": "C", "file": "c.glb", "height_m": 5000},
                                                           {"building": "D", "file": "d.glb", "offset_m": [1]}, {"building": "E", "file": "e.glb", "height_m": "native", "offset_m": [2, 3]}]}))
    assert [e["building"] for e in ok] == ["A", "E"] and len(errs) == 3 and ok[1]["offset_m"] == [2.0, 3.0]
    assert models.load_manifest("{pas du json")[1] and models.load_manifest("[]") == ([], [])


def test_resolve_building_prefers_exact_name_over_a_taller_partial_match():
    assert models.resolve_building(IDX, "Princess Tower")["height_m"] == 414.0
    assert models.resolve_building(IDX + [{"name": "Princess Tower Annex", "height_m": 600.0}], "princess tower")["height_m"] == 414.0   # exact avant le plus haut
    assert models.resolve_building(IDX, "Inconnu") is None


def test_replaced_ids_matches_exact_name_and_takes_the_tallest_homonym():
    rows = [("a", "tour", 414.0, "wikidata", "{}", "Princess Tower"), ("b", "tour", 10.0, "x", "{}", "Princess Tower"), ("c", "tour", 174.0, "x", "{}", "Dusit Princess Residence"),
            ("d", "tour", 5.0, "x", "{}", None)]
    assert models.replaced_ids(rows, [{"building": "princess tower"}]) == {"a"}


def test_body_metrics_ignores_podium_and_spire_by_using_the_middle_band():
    pts = [(0, 0, 0), (30, 30, 1), (-30, -30, 2)] + [(x, y, z) for z in (100, 120, 140) for x, y in ((9, 4), (11, 6), (10, 5))] + [(500, 500, 200)]
    (cx, cy), zmin, h = models.body_metrics(pts)
    assert (zmin, h) == (0, 200) and (round(cx, 1), round(cy, 1)) == (10.0, 5.0)


def test_choose_scale_and_placement():
    assert models.choose_scale(414.9, 414.0) == 1.0 and abs(models.choose_scale(200.0, 400.0) - 2.0) < 1e-9 and models.choose_scale(0, 400.0) == 1.0
    p = models.placement((10.0, 0.0), -0.9, (100.0, 200.0), 2.0, 90.0, (1.0, 0.0))
    x, y, z = p["location"]
    assert (round(x, 6), round(y, 6), round(z, 6)) == (101.0, 180.0, 1.8) and p["scale"] == 2.0 and abs(p["rotation_z"] - math.pi / 2) < 1e-12
    # contrôle de sens : le centre du corps (10, 0), tourné de 90° et ×2, retombe bien sur la cible + décalage
    th, s = p["rotation_z"], p["scale"]
    cx = x + s * (math.cos(th) * 10.0)
    cy = y + s * (math.sin(th) * 10.0)
    assert (round(cx, 6), round(cy, 6)) == (101.0, 200.0)


def test_build_meshes_skips_replaced_buildings_but_counts_them():
    import test_parts as tp
    ex = tp._export()
    rows = [("b1", "tour", 150.0, "osm_overture", tp.sq(), "Tour A"), ("b2", "tour", 80.0, "osm_overture", tp.sq(0.001), "Tour B")]
    _, base = ex.build_meshes(rows, tp.LON0, tp.LAT0, 6.0, 3.0, 600.0, "class", (), None)
    _, m = ex.build_meshes(rows, tp.LON0, tp.LAT0, 6.0, 3.0, 600.0, "class", (), None, {"b1"})
    assert m["replaced_by_model"] == 1 and m["triangles"] < base["triangles"] and base["replaced_by_model"] == 0
    assert m["max_height_m"] == 150.0                                           # la hauteur reste dans les statistiques (tallest5, export_digest)
