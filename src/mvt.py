"""Décodeur minimal de tuiles vectorielles Mapbox (MVT) pour des couches de POINTS, sans dépendance externe.

Utilisé pour les tuiles vectorielles Mapillary (zoom 14, couche « image ») : une seule requête couvre ~2 km,
contre des milliers de requêtes bbox pour une grande zone.
"""
import gzip
import math
import struct


def _varint(buf, pos):
    shift = result = 0
    while True:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7


def _fields(buf):
    """Itère (numéro de champ, type de fil, valeur) sur un message protobuf."""
    pos, n = 0, len(buf)
    while pos < n:
        key, pos = _varint(buf, pos)
        num, wt = key >> 3, key & 7
        if wt == 0:
            val, pos = _varint(buf, pos)
        elif wt == 2:
            ln, pos = _varint(buf, pos)
            val = bytes(buf[pos:pos + ln])
            pos += ln
        elif wt == 1:
            val = bytes(buf[pos:pos + 8])
            pos += 8
        elif wt == 5:
            val = bytes(buf[pos:pos + 4])
            pos += 4
        else:
            raise ValueError(f"type de fil protobuf non géré : {wt}")
        yield num, wt, val


def _packed(buf):
    pos, out = 0, []
    while pos < len(buf):
        v, pos = _varint(buf, pos)
        out.append(v)
    return out


def _zigzag(n):
    return (n >> 1) ^ -(n & 1)


def _value(buf):
    for num, _wt, val in _fields(buf):
        if num == 1:
            return val.decode("utf-8")
        if num == 2:
            return struct.unpack("<f", val)[0]
        if num == 3:
            return struct.unpack("<d", val)[0]
        if num in (4, 5):
            return val
        if num == 6:
            return _zigzag(val)
        if num == 7:
            return bool(val)
    return None


def tile_to_lonlat(z, x, y, fx, fy):
    """Coin (fx, fy) en fraction [0,1] de la tuile z/x/y (y vers le bas) -> (lon, lat)."""
    n = 2 ** z
    lon = (x + fx) / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + fy) / n))))
    return lon, lat


def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def tile_bounds(z, x, y):
    """(ouest, sud, est, nord)."""
    w, n = tile_to_lonlat(z, x, y, 0, 0)
    e, s = tile_to_lonlat(z, x, y, 1, 1)
    return w, s, e, n


def tiles_for_bbox(b, z):
    x0, y1 = lonlat_to_tile(b["west"], b["south"], z)
    x1, y0 = lonlat_to_tile(b["east"], b["north"], z)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def decode_points(data, layer, z, x, y):
    """Points d'une couche : liste de dicts {propriétés..., 'lon', 'lat'}."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    out = []
    for num, _wt, lbuf in _fields(data):
        if num != 3:
            continue
        name, keys, values, feats, extent = None, [], [], [], 4096
        for n2, _w2, v2 in _fields(lbuf):
            if n2 == 1:
                name = v2.decode("utf-8")
            elif n2 == 2:
                feats.append(v2)
            elif n2 == 3:
                keys.append(v2.decode("utf-8"))
            elif n2 == 4:
                values.append(_value(v2))
            elif n2 == 5:
                extent = v2
        if name != layer:
            continue
        for fb in feats:
            tags, gtype, geom = [], None, []
            for n3, w3, v3 in _fields(fb):
                if n3 == 2:
                    tags += _packed(v3) if w3 == 2 else [v3]
                elif n3 == 3:
                    gtype = v3
                elif n3 == 4:
                    geom += _packed(v3) if w3 == 2 else [v3]
            if gtype != 1 or not geom:
                continue
            props = {keys[tags[k]]: values[tags[k + 1]] for k in range(0, len(tags) - 1, 2)}
            count, i, px, py = geom[0] >> 3, 1, 0, 0
            for _ in range(count):
                px += _zigzag(geom[i])
                py += _zigzag(geom[i + 1])
                i += 2
                lon, lat = tile_to_lonlat(z, x, y, px / extent, py / extent)
                out.append({**props, "lon": lon, "lat": lat})
    return out
