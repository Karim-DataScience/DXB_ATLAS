"""Lecture de GlobalBuildingAtlas (GBA.LoD1) : conversions Web Mercator <-> WGS84, WKT, lecture en flux filtrée par zone.

Les fichiers GBA font ~1 Go par tuile de 5 degrés et sont en EPSG:3857 : on les lit en flux (ijson) et on ne garde
que les bâtiments de la zone. Licence des hauteurs : CC BY-NC 4.0 (usage non commercial) ; emprises ODbL : voir DATA_LICENSES.md.
"""
import math

R = 6378137.0


def lonlat_to_merc(lon, lat):
    return lon * R * math.pi / 180.0, R * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))


def merc_to_lonlat(x, y):
    return math.degrees(x / R), math.degrees(2.0 * math.atan(math.exp(y / R)) - math.pi / 2.0)


def looks_like_degrees(x, y):
    """Certains fichiers (GBA.ODbLPolygon) sont annoncés comme du WGS84 alors qu'ils sont en 3857, ou l'inverse : on détecte."""
    return abs(x) <= 180.0 and abs(y) <= 90.0


def _pt(p, degrees):
    return (p[0], p[1]) if degrees else merc_to_lonlat(p[0], p[1])


def _ring(ring, degrees):
    return "(" + ",".join("%.7f %.7f" % _pt(p, degrees) for p in ring) + ")"


def geometry_to_wkt(geom):
    """Polygon / MultiPolygon GeoJSON (EPSG:3857) -> WKT en lon/lat (EPSG:4326). None si non géré."""
    t, c = geom.get("type"), geom.get("coordinates")
    if t not in ("Polygon", "MultiPolygon"):
        return None
    deg = looks_like_degrees(*first_vertex(geom))
    if t == "Polygon":
        return "POLYGON(" + ",".join(_ring(r, deg) for r in c) + ")"
    return "MULTIPOLYGON(" + ",".join("(" + ",".join(_ring(r, deg) for r in poly) + ")" for poly in c) + ")"


def first_vertex(geom):
    c = geom["coordinates"]
    return tuple(c[0][0][:2]) if geom["type"] == "Polygon" else tuple(c[0][0][0][:2])


def iter_features(path, bbox, margin_deg=0.01):
    """Entités d'un GeoJSON (EPSG:3857) dont le premier sommet tombe dans la zone (+ marge), lues en flux."""
    import ijson
    x0, y0 = lonlat_to_merc(bbox["west"] - margin_deg, bbox["south"] - margin_deg)
    x1, y1 = lonlat_to_merc(bbox["east"] + margin_deg, bbox["north"] + margin_deg)
    lo0, la0, lo1, la1 = bbox["west"] - margin_deg, bbox["south"] - margin_deg, bbox["east"] + margin_deg, bbox["north"] + margin_deg
    with open(path, "rb") as f:
        for feat in ijson.items(f, "features.item", use_float=True):
            g = feat.get("geometry")
            if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            try:
                x, y = first_vertex(g)
            except (IndexError, TypeError, KeyError):
                continue
            inside = (lo0 <= x <= lo1 and la0 <= y <= la1) if looks_like_degrees(x, y) else (x0 <= x <= x1 and y0 <= y <= y1)
            if inside:
                yield feat
