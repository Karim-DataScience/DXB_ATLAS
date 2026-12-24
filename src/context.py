"""Couronne de contexte : bâtiments simplifiés et grandes routes AUTOUR de la zone, pour que la ville ne s'arrête pas net sur un sol nu.

Décor lointain : pas de classes, pas de parties, pas de GBA ni DEWA. Hauteur = Overture (OSM), sinon étages x 3,3 m, sinon 6 m.
Les tours lointaines sans hauteur dans Overture apparaîtront donc basses.
"""
import math

import mesh3d
import scene_layers

FLOOR_M = 3.3
DEFAULT_H = 6.0
MIN_AREA_M2 = 80.0        # en dessous : invisible à 2 km, et cela fait beaucoup de triangles
ROAD_CLASSES = {"motorway", "trunk", "primary", "secondary", "tertiary"}


def expand_bbox(b, margin_m):
    """Boîte {west, south, east, north} agrandie de `margin_m` mètres de chaque côté."""
    dlat = margin_m / 111320.0
    dlon = margin_m / (111320.0 * math.cos(math.radians((b["south"] + b["north"]) / 2)))
    return {"west": b["west"] - dlon, "south": b["south"] - dlat, "east": b["east"] + dlon, "north": b["north"] + dlat}


def height_of(height, floors, max_h=850.0):
    for v in (height, floors * FLOOR_M if floors else None):
        if v is not None and v == v and v > 0:
            return min(float(v), max_h)
    return DEFAULT_H


def area_m2(ring):
    return abs(mesh3d.signed_area(ring))


def build(meshes, buildings, roads, lon0, lat0, max_h=850.0):
    """buildings : (hauteur, étages, GeoJSON) ; roads : (id, classe, GeoJSON). Ajoute la clé « contexte » et les routes. Retourne des métriques."""
    n = small = 0
    for h, floors, gj in buildings:
        for outer, _holes in mesh3d.polygons_from_geojson(gj, lon0, lat0):
            if area_m2(outer) < MIN_AREA_M2:
                small += 1
                continue
            v, t, _ok = mesh3d.extrude(outer, [], height_of(h, floors, max_h))
            meshes.setdefault("contexte", mesh3d.Mesh()).add(v, t)
            n += 1
    r = scene_layers.build_roads(meshes, [x for x in roads if x[1] in ROAD_CLASSES], lon0, lat0)
    return {"context_buildings": n, "context_small_skipped": small, "context_road_segments": r["road_segments"]}


def files(path, area):
    return (path("data", "raw", f"context_building_{area}.parquet"), path("data", "raw", f"context_segment_{area}.parquet"))


def read(con, geom_expr, building_file, segment_file, inner):
    """Lit les deux fichiers et retire ce qui touche la zone (déjà dessiné en détail). NON TESTÉ hors DuckDB spatial."""
    env = "ST_MakeEnvelope(?, ?, ?, ?)"
    box = [inner["west"], inner["south"], inner["east"], inner["north"]]
    gb, gs = geom_expr(con, building_file), geom_expr(con, segment_file)
    buildings = con.execute(f"""SELECT height, num_floors, ST_AsGeoJSON(ST_Simplify(g, 0.00002))
                                FROM (SELECT height, num_floors, {gb} AS g FROM read_parquet('{building_file}'))
                                WHERE NOT ST_Intersects(g, {env})""", box).fetchall()
    roads = con.execute(f"""SELECT id, class, ST_AsGeoJSON(d) FROM (
                              SELECT id, class, ST_Difference(g, {env}) AS d
                              FROM (SELECT id, class, subtype, {gs} AS g FROM read_parquet('{segment_file}'))
                              WHERE subtype = 'road') WHERE NOT ST_IsEmpty(d)""", box).fetchall()
    return buildings, roads
