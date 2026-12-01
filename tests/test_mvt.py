import gzip
import struct

import pytest

import mvt


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def fld(num, wt, payload):
    key = varint((num << 3) | wt)
    return key + (varint(len(payload)) + payload if wt == 2 else payload)


def zz(n):
    return (n << 1) ^ (n >> 63)


def build_tile(points, extent=4096):
    """Une couche 'image' avec des points (px, py, id, angle, pano)."""
    keys = [b"id", b"compass_angle", b"is_pano"]
    values, feats = [], []
    for px, py, pid, angle, pano in points:
        base = len(values)
        values += [fld(4, 0, varint(pid)), fld(3, 1, struct.pack("<d", angle)), fld(7, 0, varint(int(pano)))]
        tags = b"".join(varint(v) for v in (0, base, 1, base + 1, 2, base + 2))
        geom = b"".join(varint(v) for v in ((1 << 3) | 1, zz(px), zz(py)))
        feats.append(fld(1, 0, varint(1)) + fld(2, 2, tags) + fld(3, 0, varint(1)) + fld(4, 2, geom))
    layer = fld(1, 2, b"image") + b"".join(fld(2, 2, f) for f in feats)
    layer += b"".join(fld(3, 2, k) for k in keys) + b"".join(fld(4, 2, v) for v in values)
    layer += fld(5, 0, varint(extent)) + fld(15, 0, varint(2))
    return fld(3, 2, layer)


def test_decode_center_point_and_properties():
    z, x, y = 14, 10700, 7000
    tile = build_tile([(2048, 2048, 1234567890123456, 90.5, True)])
    pts = mvt.decode_points(tile, "image", z, x, y)
    assert len(pts) == 1
    p = pts[0]
    w, s, e, n = mvt.tile_bounds(z, x, y)
    assert p["id"] == 1234567890123456 and p["compass_angle"] == pytest.approx(90.5) and p["is_pano"] is True
    assert w < p["lon"] < e and s < p["lat"] < n
    assert p["lon"] == pytest.approx((w + e) / 2, abs=1e-9)


def test_gzip_and_other_layers_and_deltas():
    z, x, y = 14, 100, 100
    tile = gzip.compress(build_tile([(0, 0, 1, 0.0, False), (4096, 4096, 2, 1.0, False)]))
    pts = mvt.decode_points(tile, "image", z, x, y)
    w, s, e, n = mvt.tile_bounds(z, x, y)
    assert (pts[0]["lon"], pts[0]["lat"]) == pytest.approx((w, n))
    assert (pts[1]["lon"], pts[1]["lat"]) == pytest.approx((e, s))
    assert mvt.decode_points(tile, "sequence", z, x, y) == []


def test_tile_roundtrip_and_bbox_cover():
    lon, lat = 55.14, 25.08
    x, y = mvt.lonlat_to_tile(lon, lat, 14)
    w, s, e, n = mvt.tile_bounds(14, x, y)
    assert w <= lon <= e and s <= lat <= n
    b = {"west": 55.125, "south": 25.065, "east": 55.160, "north": 25.100}
    tiles = mvt.tiles_for_bbox(b, 14)
    assert (x, y) in tiles and 1 <= len(tiles) <= 9
