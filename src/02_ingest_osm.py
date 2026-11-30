"""Étape 1b : OSM via Overpass (zone pilote). Pour tout Dubaï, préférer l'extrait Geofabrik GCC + ogr2ogr."""
import csv
import json
import requests
from common import load_config, bbox, path

OVERPASS = "https://overpass-api.de/api/interpreter"
cfg = load_config()
b = bbox(cfg)
BB = f"{b['south']},{b['west']},{b['north']},{b['east']}"   # ordre Overpass : S,W,N,E


def query(q):
    r = requests.post(OVERPASS, data={"data": q}, timeout=300)
    r.raise_for_status()
    return r.json()["elements"]


def poly_wkt(geom):
    pts = [(p["lon"], p["lat"]) for p in geom]
    if len(pts) < 4 or pts[0] != pts[-1]:
        return None
    return "POLYGON((" + ",".join(f"{x} {y}" for x, y in pts) + "))"


def line_wkt(geom):
    pts = [(p["lon"], p["lat"]) for p in geom]
    return "LINESTRING(" + ",".join(f"{x} {y}" for x, y in pts) + ")" if len(pts) > 1 else None


def dump(name, rows):
    out = path("data", "raw", f"osm_{name}_{cfg['area']}.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["osm_id", "wkt", "tags"])
        w.writerows(rows)
    print(f"{name}: {len(rows)} objets -> {out}")


# Bâtiments (ways ; les relations multipolygones sont ignorées dans cette V1)
els = query(f'[out:json][timeout:240];way["building"]({BB});out geom tags;')
rows = [(e["id"], poly_wkt(e["geometry"]), json.dumps(e.get("tags", {}), ensure_ascii=False))
        for e in els if "geometry" in e]
dump("buildings", [r for r in rows if r[1]])

# Routes, ponts, viaducs
els = query(f'[out:json][timeout:240];way["highway"]({BB});out geom tags;')
rows = [(e["id"], line_wkt(e["geometry"]), json.dumps(e.get("tags", {}), ensure_ascii=False))
        for e in els if "geometry" in e]
dump("roads", [r for r in rows if r[1]])

# Arbres individuels
els = query(f'[out:json][timeout:240];node["natural"="tree"]({BB});out tags;')
dump("trees", [(e["id"], f"POINT({e['lon']} {e['lat']})", json.dumps(e.get("tags", {})))
               for e in els])
