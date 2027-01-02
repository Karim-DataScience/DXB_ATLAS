import duckdb
import pytest

import logic


def test_only_estimated_podiums_under_taller_towers():
    con = duckdb.connect()
    try:
        con.execute("LOAD spatial")
    except duckdb.Error:
        pytest.skip("extension spatiale absente")
    con.execute("CREATE TABLE buildings(id VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY)")

    def add(i, h, src, x, side):
        y = 25.2
        con.execute("INSERT INTO buildings VALUES (?, ?, ?, ST_GeomFromText(?))",
                    [i, h, src, f"POLYGON(({x} {y},{x + side} {y},{x + side} {y + side},{x} {y + side},{x} {y}))"])
    add("podium", 77, "gba", 55.27, .001)
    add("tower", 260, "osm_overture", 55.2701, .0003)
    add("measured", 150, "osm_overture", 55.28, .001)
    add("on_measured", 300, "osm_overture", 55.2801, .0003)
    add("alone", 77, "gba", 55.29, .001)
    assert logic.estimated_podiums(con) == ["podium"]


def test_complex_outline_around_its_own_towers():
    con = duckdb.connect()
    try:
        con.execute("LOAD spatial")
    except duckdb.Error:
        pytest.skip("extension spatiale absente")
    con.execute("CREATE TABLE buildings(id VARCHAR, name VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY)")

    def add(i, name, h, x, side):
        y = 25.2
        con.execute("INSERT INTO buildings VALUES (?, ?, ?, 'osm_overture', ST_GeomFromText(?))",
                    [i, name, h, f"POLYGON(({x} {y},{x + side} {y},{x + side} {y + side},{x} {y + side},{x} {y}))"])
    add("named", "The Lofts - Emaar", 134, 55.27, .001)
    add("t", "The Lofts East Tower", 134, 55.2701, .0003)
    add("two", "Bloc", 150, 55.28, .001)
    add("u1", None, 150, 55.2801, .0003)
    add("u2", None, 90, 55.2806, .0003)
    add("single", "Grande Tour", 150, 55.29, .001)
    add("v", "Autre", 150, 55.2901, .0003)
    assert logic.complex_outlines(con) == ["named", "two"]
    con.execute("CREATE TABLE building_parts(building_id VARCHAR, height DOUBLE)")
    con.execute("INSERT INTO building_parts VALUES ('two', 150)")
    assert logic.complex_outlines(con) == ["named"]
