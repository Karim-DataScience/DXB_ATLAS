import importlib

mod = importlib.import_module("11_vision_classify")


def setup(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, geom GEOMETRY)")
    con.execute("INSERT INTO buildings VALUES ('b1', ST_GeomFromText('POLYGON((55.0 25.0,55.001 25.0,55.001 25.001,55.0 25.0))'))")
    con.execute("""CREATE TABLE photos (id VARCHAR, source VARCHAR, lon DOUBLE, lat DOUBLE, compass_angle DOUBLE,
                   captured_at VARCHAR, url VARCHAR, is_pano BOOLEAN)""")
    con.execute("CREATE TABLE photo_building (photo_id VARCHAR, source VARCHAR, building_id VARCHAR, dist_m DOUBLE)")
    con.execute("CREATE TEMP TABLE vision_targets (id VARCHAR)")
    con.execute("INSERT INTO vision_targets VALUES ('b1')")
    for i, d in enumerate([10, 20, 30, 40, 50, 60, 70, 80, 300]):
        con.execute("INSERT INTO photos VALUES (?, 'mapillary', 55.0, 25.0, 90.0, '1', 'http://x', false)", [f"p{i}"])
        con.execute("INSERT INTO photo_building VALUES (?, 'mapillary', 'b1', ?)", [f"p{i}", float(d)])
    con.execute("INSERT INTO photos VALUES ('pano', 'mapillary', 55.0, 25.0, 90.0, '1', 'http://x', true)")
    con.execute("INSERT INTO photo_building VALUES ('pano', 'mapillary', 'b1', 15.0)")


def test_nearest_takes_the_closest_photos_within_range_and_skips_panoramas(con):
    setup(con)
    rows = mod.select_rows(con, {"mode": "nearest", "k": 3, "min_dist_m": 8, "max_dist_m": 250})
    assert sorted(r[1] for r in rows) == ["p0", "p1", "p2"]
    assert rows[0][0] == "b1" and rows[0][6].startswith("POLYGON") and rows[0][5] == 90.0


def test_spread_takes_one_photo_per_distance_band(con):
    setup(con)
    rows = mod.select_rows(con, {"mode": "spread", "k": 4, "min_dist_m": 8, "max_dist_m": 250})
    assert sorted(r[1] for r in rows) == ["p0", "p2", "p4", "p6"]        # 10, 30, 50, 70 m
    few = mod.select_rows(con, {"mode": "spread", "k": 20, "min_dist_m": 8, "max_dist_m": 250})
    assert len(few) == 8                                                  # moins de photos que de tranches : toutes
