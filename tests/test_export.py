import importlib.util
import json
import os

import pytest

import logic

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_step():
    spec = importlib.util.spec_from_file_location("export3d", os.path.join(HERE, "..", "src", "14_export_3d.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def setup(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, class VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY, name VARCHAR)")
    sq = "POLYGON((55.1000 25.0000, 55.1003 25.0000, 55.1003 25.0003, 55.1000 25.0003, 55.1000 25.0000))"
    sq2 = "POLYGON((55.1010 25.0000, 55.1013 25.0000, 55.1013 25.0003, 55.1010 25.0003, 55.1010 25.0000))"
    con.execute("INSERT INTO buildings VALUES ('a', 'tour', 150.0, 'dewa', ST_GeomFromText(?), 'Tour A'), ('b', NULL, NULL, NULL, ST_GeomFromText(?), NULL), "
                "('c', 'villa_maison', 8.0, NULL, NULL, NULL)", [sq, sq2])


def test_export_rows_fill_defaults_and_skip_missing_geometry(con):
    setup(con)
    rows = {r[0]: r[1:4] for r in logic.export_rows(con)}
    assert set(rows) == {"a", "b"}                                                   # 'c' sans géométrie : absent
    assert rows["a"] == ("tour", 150.0, "dewa") and rows["b"] == ("inconnu", None, "aucune")
    gj = [r[4] for r in logic.export_rows(con)][0]
    assert "Polygon" in gj


def test_build_meshes_from_database_rows(con):
    setup(con)
    mod = _load_step()
    meshes, m = mod.build_meshes(logic.export_rows(con), 55.1005, 25.00015, 6.0, 3.0, 600.0, "class")
    assert m["buildings"] == 2 and m["default_height_used"] == 1 and m["triangulation_failures"] == 0 and m["max_height_m"] == 150.0
    assert set(meshes) == {"tour", "inconnu"} and m["height_sources"] == {"dewa": 1, "defaut": 1}
    assert m["extent_m"][0] > 100                                                    # deux bâtiments espacés de ~100 m


def test_overlap_pairs_report_inner_outer_and_ratios(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, geom GEOMETRY)")
    sq = lambda x, y, d: f"POLYGON(({x} {y}, {x + d} {y}, {x + d} {y + d}, {x} {y + d}, {x} {y}))"      # noqa: E731
    con.execute("INSERT INTO buildings VALUES ('a', ST_GeomFromText(?)), ('b', ST_GeomFromText(?)), ('c', ST_GeomFromText(?)), "
                "('d', ST_GeomFromText(?)), ('e', ST_GeomFromText(?))",
                [sq(0, 0, 2), sq(1, 0, 2), sq(10, 10, 1), sq(-1, 0, 1), sq(0.5, 0.5, 1)])   # a/b : moitié recouverte ; d touche a ; e dans a et b
    pairs = {(i, o): (r, q) for i, o, r, q in logic.overlap_pairs(con, 0.1)}
    assert pairs[("a", "b")][0] == pytest.approx(0.5) and pairs[("a", "b")][1] == pytest.approx(1.0)     # aires égales : inner = plus petit id
    assert pairs[("e", "a")][0] == pytest.approx(1.0) and pairs[("e", "a")][1] == pytest.approx(0.25)    # e (aire 1) contenue dans a (aire 4)
    assert not any("c" in k or "d" in k for k in pairs)                                                   # disjointe / simple contact


def test_build_meshes_skips_hidden_ids():
    mod = _load_step()
    sq = lambda x: json.dumps({"type": "Polygon", "coordinates": [[[x, 25.0], [x + 0.0003, 25.0], [x + 0.0003, 25.0003], [x, 25.0003], [x, 25.0]]]})   # noqa: E731
    rows = [("a", "tour", 100.0, "dewa", sq(55.1)), ("b", "tour", 100.0, "dewa", sq(55.101))]
    meshes, m = mod.build_meshes(rows, 55.1, 25.0, 6.0, 3.0, 600.0, "class", hidden={"b"})
    assert m["buildings"] == 1 and m["hidden_pruned"] == 1 and m["polygons"] == 1


def test_export_rows_carry_name_and_build_meshes_ranks_tallest():
    mod = _load_step()
    sq = lambda x: json.dumps({"type": "Polygon", "coordinates": [[[x, 25.0], [x + 0.0003, 25.0], [x + 0.0003, 25.0003], [x, 25.0003], [x, 25.0]]]})   # noqa: E731
    rows = [("a", "tour", 100.0, "dewa", sq(55.1), "Tour A"), ("b", "tour", 300.0, "osm_overture", sq(55.101), "Tour B"), ("c", "inconnu", None, "aucune", sq(55.102), None)]
    _, m = mod.build_meshes(rows, 55.1, 25.0, 6.0, 3.0, 600.0, "class")
    assert [t[1] for t in m["_tall"]] == ["b", "a", "c"] and m["_tall"][0][2] == "Tour B" and m["_tall"][2][4] == "defaut"


def test_scene_queries_filter_rail_clip_water_and_read_trees(con):
    con.execute("CREATE TABLE roads (id VARCHAR, subtype VARCHAR, class VARCHAR, geom GEOMETRY)")
    con.execute("INSERT INTO roads VALUES ('a', 'road', 'primary', ST_GeomFromText('LINESTRING(0 0, 1 1)')), "
                "('b', 'rail', NULL, ST_GeomFromText('LINESTRING(0 0, 2 2)')), ('c', NULL, 'service', ST_GeomFromText('LINESTRING(0 0, 0 1)'))")
    assert sorted(r[0] for r in logic.scene_roads(con)) == ["a", "c"]                         # rail exclu ; subtype NULL = route
    con.execute("CREATE TABLE trees (id VARCHAR, geom GEOMETRY)")
    con.execute("INSERT INTO trees VALUES ('t', ST_GeomFromText('POINT(55.1 25.2)'))")
    assert logic.scene_trees(con) == [(55.1, 25.2)]
    con.execute("CREATE TABLE water (id VARCHAR, geom GEOMETRY)")
    con.execute("INSERT INTO water VALUES ('sea', ST_GeomFromText('POLYGON((50 20, 60 20, 60 30, 50 30, 50 20))')), "
                "('far', ST_GeomFromText('POLYGON((10 10, 11 10, 11 11, 10 11, 10 10))'))")
    rows = logic.scene_water(con, 55.0, 25.0, 55.1, 25.1)
    assert [r[0] for r in rows] == ["sea"]                                                   # 'far' hors zone ; 'sea' rogné à la zone
    xs = [p[0] for ring in json.loads(rows[0][1])["coordinates"] for p in ring]
    ys = [p[1] for ring in json.loads(rows[0][1])["coordinates"] for p in ring]
    assert min(xs) >= 55.0 - 1e-9 and max(xs) <= 55.1 + 1e-9 and min(ys) >= 25.0 - 1e-9 and max(ys) <= 25.1 + 1e-9
