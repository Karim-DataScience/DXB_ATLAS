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
