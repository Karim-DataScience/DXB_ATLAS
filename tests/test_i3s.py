import struct

import numpy as np
import pytest

import gba
import i3s_geom as g

SCHEMA = {"header": [{"property": "vertexCount", "type": "UInt32"}, {"property": "featureCount", "type": "UInt32"}],
          "ordering": ["position", "normal", "uv0", "color"],
          "vertexAttributes": {"position": {"valueType": "Float32", "valuesPerElement": 3},
                               "normal": {"valueType": "Float32", "valuesPerElement": 3},
                               "uv0": {"valueType": "Float32", "valuesPerElement": 2},
                               "color": {"valueType": "UInt8", "valuesPerElement": 4}},
          "featureAttributeOrder": ["id", "faceRange"],
          "featureAttributes": {"id": {"valueType": "UInt64", "valuesPerElement": 1},
                                "faceRange": {"valueType": "UInt32", "valuesPerElement": 2}}}


def build(positions, ids, ranges):
    vc = len(positions)
    b = struct.pack("<II", vc, len(ids)) + np.asarray(positions, "<f4").tobytes()
    b += np.zeros((vc, 3), "<f4").tobytes() + np.zeros((vc, 2), "<f4").tobytes() + np.zeros((vc, 4), "u1").tobytes()
    return b + np.asarray(ids, "<u8").tobytes() + np.asarray(ranges, "<u4").tobytes()


# entité 10 : 2 triangles (carré 10 x 10 m à z = 20..22) ; entité 11 : 1 triangle rectangle 4 x 6 m à z = 50
POS = [(0, 0, 20), (10, 0, 20), (10, 10, 22), (0, 0, 20), (10, 10, 22), (0, 10, 22),
       (100, 100, 50), (104, 100, 50), (100, 106, 50)]


def test_parse_geometry_roundtrip_and_short_buffer():
    buf = build(POS, [10, 11], [(0, 1), (2, 2)])
    geom = g.parse_geometry(buf, SCHEMA)
    assert geom["vertex_count"] == 9 and geom["feature_count"] == 2
    assert geom["ids"].tolist() == [10, 11] and geom["face_range"].tolist() == [[0, 1], [2, 2]]
    assert geom["position"][1].tolist() == [10.0, 0.0, 20.0]
    with pytest.raises(ValueError):
        g.parse_geometry(buf[:-40], SCHEMA)


def test_facets_use_node_center_for_relative_positions_and_measure_roof():
    geom = g.parse_geometry(build(POS, [10, 11], [(0, 1), (2, 2)]), SCHEMA)
    rows = {r[0]: r for r in g.facets(geom, (6154000.0, 2899000.0, 5.0))}
    fid, x, y, zmin, zmax, area, ntri = rows[10]
    assert (zmin, zmax, ntri) == (20.0, 22.0, 2) and area == pytest.approx(100.0)
    assert 6154000.0 < x < 6154010.0 and 2899000.0 < y < 2899010.0               # centre du nœud ajouté
    assert rows[11][5] == pytest.approx(12.0) and rows[11][4] == 50.0


def test_facets_leave_absolute_positions_untouched():
    pos = [(6154000.0 + dx, 2899000.0 + dy, z) for dx, dy, z in [(0, 0, 20), (10, 0, 20), (0, 10, 20)]]
    geom = {"position": np.array(pos), "ids": np.array([1]), "face_range": np.array([[0, 0]])}
    (_, x, y, *_), = g.facets(geom, (999.0, 999.0, 0.0))
    assert x == pytest.approx(6154000.0 + 10.0 / 3, abs=1e-6)


def test_merc_arrays_match_scalar_and_node_overlap():
    x, y = gba.lonlat_to_merc(55.14, 25.08)
    lon, lat = g.merc_to_lonlat_arrays([x], [y])
    assert (lon[0], lat[0]) == pytest.approx((55.14, 25.08), abs=1e-9)
    assert g.node_overlaps((x + 1000, y, 0, 600), (x, y), 500) and not g.node_overlaps((x + 5000, y, 0, 600), (x, y), 500)


def test_mesh_stats_separates_roofs_from_walls():
    # un toit horizontal (z = 30, aire 50) et un mur vertical (plan x = 0, aire 150), une entité chacun
    pos = np.array([[0, 0, 30], [10, 0, 30], [10, 10, 30], [0, 0, 0], [0, 10, 0], [0, 10, 30]], float)
    st = g.mesh_stats({"position": pos, "face_range": np.array([[0, 0], [1, 1]]), "ids": np.array([1, 2])})
    assert st["triangles"] == 2 and st["degenerate"] == 0
    assert st["area_up"] == pytest.approx(0.25) and st["area_wall"] == pytest.approx(0.75) and st["area_slanted"] == 0
    assert st["entities"] == 2 and st["entity_z_extent_median"] == pytest.approx(15.0)
