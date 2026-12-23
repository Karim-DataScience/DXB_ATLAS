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


def test_split_by_file_keeps_building_boxes_whose_model_file_is_missing():
    man = [{"building": "A", "file": "a/model.glb"}, {"building": "B", "file": "b/model.glb"}]
    ok, missing = models.split_by_file(man, lambda rel: rel.startswith("a/"))
    assert [e["building"] for e in ok] == ["A"] and [e["building"] for e in missing] == ["B"]


def test_proxy_geometry_is_closed_outward_and_validated():
    v, f = models.cylinder_mesh((10.0, 5.0), 0.0, 100.0, 20.0, segments=8)
    assert len(v) == 16 and len(f) == 9 and max(p[2] for p in v) == 100.0
    assert all(abs(math.hypot(x - 10.0, y - 5.0) - 20.0) < 1e-9 for x, y, _ in v)
    x0, y0, x1, y1 = v[0][0], v[0][1], v[1][0], v[1][1]                              # face latérale 0 : normale (e_z x ...) dirigée vers l'extérieur
    nx, ny = (y1 - y0), -(x1 - x0)
    assert nx * (x0 - 10.0) + ny * (y0 - 5.0) > 0
    bv, bf = models.box_mesh((0.0, 0.0), 0.0, 10.0, 3.0, 2.0)
    assert len(bv) == 8 and len(bf) == 5
    pts = [(math.cos(a) * 25.0, math.sin(a) * 25.0, z) for a in (0.0, 1.0, 2.0, 3.0) for z in (0.0, 50.0, 100.0)]
    assert abs(models.body_radius(pts, (0.0, 0.0)) - 25.0) < 1e-9
    ok, errs = models.load_manifest(json.dumps({"models": [{"building": "A", "file": "a", "proxy": {"shape": "cone"}}, {"building": "B", "file": "b", "proxy": {"radius_scale": 0.9}}]}))
    assert [e["building"] for e in ok] == ["B"] and len(errs) == 1


def test_hide_opaque_manifest_keys_and_cli_pairs():
    ok, errs = models.load_manifest(json.dumps({"models": [
        {"building": "A", "file": "a", "hide": ["mesh_17.001"], "opaque": ["mesh_15"], "flip": ["mesh_3.002"]},
        {"building": "B", "file": "b", "hide": "mesh_1"}]}))
    assert len(ok) == 1 and ok[0]["hide"] == ["mesh_17"] and ok[0]["opaque"] == ["mesh_15"] and ok[0]["flip"] == ["mesh_3"]
    assert len(errs) == 1 and "hide" in errs[0]
    assert models.base_name("mesh_17.003") == "mesh_17" and models.base_name("mesh_17") == "mesh_17" and models.base_name("a.b") == "a.b"
    assert models.parse_cli_pairs(["Princess Tower=mesh_17, mesh_16.001", "Princess Tower=mesh_15"]) == {"Princess Tower": ["mesh_17", "mesh_16", "mesh_15"]}
    import pytest
    with pytest.raises(ValueError):
        models.parse_cli_pairs(["Princess Tower"])


def test_material_from_manifest_key_and_cli_map():
    ok, errs = models.load_manifest(json.dumps({"models": [
        {"building": "A", "file": "a", "material_from": {"mesh_2.001": "mesh_3"}},
        {"building": "B", "file": "b", "material_from": ["mesh_2"]}]}))
    assert len(ok) == 1 and ok[0]["material_from"] == {"mesh_2": "mesh_3"}
    assert len(errs) == 1 and "material_from" in errs[0]
    assert models.parse_cli_map(["Princess Tower=mesh_2:mesh_3,mesh_5:mesh_3.001"]) == {"Princess Tower": {"mesh_2": "mesh_3", "mesh_5": "mesh_3"}}
    import pytest
    for bad in ("Princess Tower", "Princess Tower=mesh_2", "Princess Tower=mesh_2:"):
        with pytest.raises(ValueError):
            models.parse_cli_map([bad])


def test_exact_only_never_places_a_model_on_a_partial_match():
    idx = [{"name": "Address Dubai Mall (2009-2023)", "height_m": 45.0}, {"name": "Canal Crown", "height_m": 6.0}]
    for name in ("23 Marina", "Marina Crown"):
        assert models.resolve_building(idx, name, exact_only=True) is None
    assert models.resolve_building(idx, "canal crown", exact_only=True)["height_m"] == 6.0
