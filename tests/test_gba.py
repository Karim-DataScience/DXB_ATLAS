import json

import pytest

import gba
import logic


def test_mercator_roundtrip():
    lon, lat = 55.1383, 25.0805
    x, y = gba.lonlat_to_merc(lon, lat)
    assert gba.merc_to_lonlat(x, y) == pytest.approx((lon, lat), abs=1e-9)
    assert gba.lonlat_to_merc(0, 0) == pytest.approx((0, 0), abs=1e-6)


def square3857(lon, lat, side=30.0):
    x, y = gba.lonlat_to_merc(lon, lat)
    return [[[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]]]


def test_geometry_to_wkt_converts_to_lonlat():
    wkt = gba.geometry_to_wkt({"type": "Polygon", "coordinates": square3857(55.14, 25.08)})
    assert wkt.startswith("POLYGON((55.14") and "25.08" in wkt
    multi = gba.geometry_to_wkt({"type": "MultiPolygon", "coordinates": [square3857(55.14, 25.08), square3857(55.15, 25.09)]})
    assert multi.startswith("MULTIPOLYGON(((") and multi.count(")),((") == 1
    assert gba.geometry_to_wkt({"type": "Point", "coordinates": [0, 0]}) is None


def test_iter_features_streams_only_features_in_the_area(tmp_path):
    pytest.importorskip("ijson")
    feats = [{"type": "Feature", "properties": {"height": 30.0, "var": 2.0},
              "geometry": {"type": "Polygon", "coordinates": square3857(55.14, 25.08)}},
             {"type": "Feature", "properties": {"height": 12.0},
              "geometry": {"type": "Polygon", "coordinates": square3857(56.5, 24.0)}},         # hors zone
             {"type": "Feature", "properties": {}, "geometry": None}]
    f = tmp_path / "t.geojson"
    f.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    zone = {"west": 55.125, "south": 25.065, "east": 55.160, "north": 25.100}
    got = list(gba.iter_features(str(f), zone))
    assert len(got) == 1 and got[0]["properties"]["height"] == 30.0


def wkt_square(lon, lat, d=0.0003):
    return f"POLYGON(({lon} {lat},{lon + d} {lat},{lon + d} {lat + d},{lon} {lat + d},{lon} {lat}))"


def test_fill_heights_never_overwrites_known_and_measures_error(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, height DOUBLE, geom GEOMETRY)")
    con.execute("INSERT INTO buildings VALUES ('b1', NULL, ST_GeomFromText(?))", [wkt_square(55.14, 25.08)])
    con.execute("INSERT INTO buildings VALUES ('b2', 20.0, ST_GeomFromText(?))", [wkt_square(55.15, 25.08)])
    con.execute("INSERT INTO buildings VALUES ('b3', NULL, ST_GeomFromText(?))", [wkt_square(55.16, 25.08)])
    con.execute("CREATE TABLE gba_heights (source VARCHAR, id VARCHAR, height DOUBLE, var DOUBLE, geom GEOMETRY)")
    con.execute("INSERT INTO gba_heights VALUES ('g', '1', 30.0, 2.0, ST_GeomFromText(?))", [wkt_square(55.14, 25.08)])
    con.execute("INSERT INTO gba_heights VALUES ('g', '2', 25.0, 2.0, ST_GeomFromText(?))", [wkt_square(55.15, 25.08)])
    stats = logic.fill_heights_from_gba(con, 0.5)
    rows = {r[0]: r[1:] for r in con.execute("SELECT id, height, height_source FROM buildings").fetchall()}
    assert rows["b1"] == (30.0, "gba") and rows["b2"] == (20.0, "osm_overture") and rows["b3"] == (None, None)
    assert stats["height_filled"] == 1 and stats["height_null_after"] == 1 and stats["gba_matched"] == 2
    assert stats["vs_known_n"] == 1 and stats["vs_known_bias"] == 5.0 and stats["vs_known_rmse"] == 5.0


def test_gba_derived_towers_are_marked_as_less_reliable(con):
    con.execute("""CREATE TABLE buildings (id VARCHAR, raw_class VARCHAR, raw_subtype VARCHAR, height DOUBLE,
                   num_floors INTEGER, name VARCHAR, geom GEOMETRY, height_source VARCHAR)""")
    con.execute("INSERT INTO buildings VALUES ('g', NULL, NULL, 150.0, NULL, NULL, ST_GeomFromText(?), 'gba')", [wkt_square(55.14, 25.08)])
    con.execute("INSERT INTO buildings VALUES ('o', NULL, NULL, 150.0, NULL, NULL, ST_GeomFromText(?), 'osm_overture')", [wkt_square(55.15, 25.08)])
    logic.add_area(con, "EPSG:32640")
    logic.classify_buildings(con)
    m = {r[0]: r[1:] for r in con.execute("SELECT id, class, class_method, confidence FROM buildings").fetchall()}
    assert m["g"] == ("tour", "gba_height_rule", 0.6) and m["o"] == ("tour", "height_rule", 0.8)


def test_degrees_are_detected_and_not_reprojected():
    deg = {"type": "Polygon", "coordinates": [[[55.14, 25.08], [55.141, 25.08], [55.141, 25.081], [55.14, 25.08]]]}
    assert gba.looks_like_degrees(55.14, 25.08) and not gba.looks_like_degrees(*gba.lonlat_to_merc(55.14, 25.08))
    assert gba.geometry_to_wkt(deg).startswith("POLYGON((55.1400000 25.0800000")


def test_raw_files_ignores_directories_and_state_files(tmp_path):
    import importlib
    manifest = importlib.import_module("07_manifest")
    (tmp_path / "a.parquet").write_bytes(b"abc")
    (tmp_path / "a.parquet.state").write_bytes(b"x")
    (tmp_path / "gba").mkdir()
    (tmp_path / "gba" / "big.geojson").write_bytes(b"0123456789")
    files = manifest.raw_files(str(tmp_path))
    assert list(files) == ["a.parquet"] and files["a.parquet"]["bytes"] == 3
    assert manifest.tree_sizes(str(tmp_path / "gba")) == {"big.geojson": 10}
    assert manifest.tree_sizes(str(tmp_path / "absent")) == {}
