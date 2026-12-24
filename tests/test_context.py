import json

import context


def _square(lon, lat, side_deg):
    ring = [[lon, lat], [lon + side_deg, lat], [lon + side_deg, lat + side_deg], [lon, lat + side_deg], [lon, lat]]
    return json.dumps({"type": "Polygon", "coordinates": [ring]})


def test_expand_bbox_adds_margin_on_each_side():
    b = {"west": 55.0, "south": 25.0, "east": 55.1, "north": 25.1}
    e = context.expand_bbox(b, 1113.2)
    assert abs(e["south"] - 24.99) < 1e-9 and abs(e["north"] - 25.11) < 1e-9
    assert e["west"] < 54.99 and e["east"] > 55.11


def test_height_falls_back_to_floors_then_default():
    assert context.height_of(40.0, 3) == 40.0
    assert abs(context.height_of(None, 10) - 33.0) < 1e-9
    assert context.height_of(float("nan"), None) == context.DEFAULT_H
    assert context.height_of(2000.0, None) == 850.0


def test_build_skips_tiny_footprints_and_minor_roads():
    meshes = {}
    line = json.dumps({"type": "LineString", "coordinates": [[55.0, 25.0], [55.001, 25.0]]})
    m = context.build(meshes, [(20.0, None, _square(55.0, 25.0, 0.0002)), (20.0, None, _square(55.01, 25.0, 0.00002))],
                      [("a", "primary", line), ("b", "service", line)], 55.0, 25.0)
    assert m == {"context_buildings": 1, "context_small_skipped": 1, "context_road_segments": 1}
    assert meshes["contexte"].n_tris == 10 and "road" in meshes
