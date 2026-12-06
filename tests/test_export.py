import importlib.util
import os

import logic

HERE = os.path.dirname(os.path.abspath(__file__))


def _load_step():
    spec = importlib.util.spec_from_file_location("export3d", os.path.join(HERE, "..", "src", "14_export_3d.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def setup(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, class VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY)")
    sq = "POLYGON((55.1000 25.0000, 55.1003 25.0000, 55.1003 25.0003, 55.1000 25.0003, 55.1000 25.0000))"
    sq2 = "POLYGON((55.1010 25.0000, 55.1013 25.0000, 55.1013 25.0003, 55.1010 25.0003, 55.1010 25.0000))"
    con.execute("INSERT INTO buildings VALUES ('a', 'tour', 150.0, 'dewa', ST_GeomFromText(?)), ('b', NULL, NULL, NULL, ST_GeomFromText(?)), "
                "('c', 'villa_maison', 8.0, NULL, NULL)", [sq, sq2])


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


def test_overlap_pairs_reports_shared_area_of_the_smaller_footprint(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, geom GEOMETRY)")
    sq = lambda x, y, d: f"POLYGON(({x} {y}, {x + d} {y}, {x + d} {y + d}, {x} {y + d}, {x} {y}))"      # noqa: E731
    con.execute("INSERT INTO buildings VALUES ('a', ST_GeomFromText(?)), ('b', ST_GeomFromText(?)), ('c', ST_GeomFromText(?)), "
                "('d', ST_GeomFromText(?))", [sq(0, 0, 2), sq(1, 0, 2), sq(10, 10, 1), sq(-1, 0, 1)])   # a/b : moitié recouverte ; d touche a seulement
    pairs = logic.overlap_pairs(con, 0.1)
    assert [(a, b) for a, b, _ in pairs][0] == ("a", "b") and abs(pairs[0][2] - 0.5) < 1e-9
    assert all(r >= 0.1 for _, _, r in pairs) and not any("c" in (a, b) for a, b, _ in pairs)
