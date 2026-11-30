"""Étape 1b : OSM via Overpass (zone pilote). Pour tout Dubaï : extrait Geofabrik GCC + ogr2ogr.

Correctif v0.2 : User-Agent identifiable (Overpass renvoyait 406 au client Python par défaut) + miroirs de secours.
"""
import csv
import json
import time

from common import bbox, get_logger, http, load_config, path, step

MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
log = get_logger("02_ingest_osm")
S = http()


def query(q):
    errs = []
    for url in MIRRORS:
        r = S.post(url, data={"data": q}, timeout=300)
        if r.status_code == 200:
            return r.json()["elements"]
        errs.append(f"{url} -> HTTP {r.status_code} {r.text[:120]!r}")
        log.warning("miroir en échec : %s", errs[-1])
    raise RuntimeError("Tous les miroirs Overpass ont échoué : " + " | ".join(errs))


def poly_wkt(geom):
    pts = [(p["lon"], p["lat"]) for p in geom]
    if len(pts) < 4 or pts[0] != pts[-1]:
        return None
    return "POLYGON((" + ",".join(f"{x} {y}" for x, y in pts) + "))"


def line_wkt(geom):
    pts = [(p["lon"], p["lat"]) for p in geom]
    return "LINESTRING(" + ",".join(f"{x} {y}" for x, y in pts) + ")" if len(pts) > 1 else None


def main():
    cfg = load_config()
    b = bbox(cfg)
    BB = f"{b['south']},{b['west']},{b['north']},{b['east']}"  # ordre Overpass : S,W,N,E

    def dump(rec, name, rows):
        rows = [r for r in rows if r[1]]
        out = path("data", "raw", f"osm_{name}_{cfg['area']}.csv")
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["osm_id", "wkt", "tags"])
            w.writerows(rows)
        rec["metrics"][name] = len(rows)

    with step("02_ingest_osm") as rec:
        els = query(f'[out:json][timeout:240];way["building"]({BB});out geom tags;')
        dump(rec, "buildings", [(e["id"], poly_wkt(e["geometry"]), json.dumps(e.get("tags", {}), ensure_ascii=False))
                                for e in els if "geometry" in e])
        time.sleep(2)
        els = query(f'[out:json][timeout:240];way["highway"]({BB});out geom tags;')
        dump(rec, "roads", [(e["id"], line_wkt(e["geometry"]), json.dumps(e.get("tags", {}), ensure_ascii=False))
                            for e in els if "geometry" in e])
        time.sleep(2)
        els = query(f'[out:json][timeout:240];node["natural"="tree"]({BB});out tags;')
        dump(rec, "trees", [(e["id"], f"POINT({e['lon']} {e['lat']})", json.dumps(e.get("tags", {})))
                            for e in els])
        if rec["metrics"].get("buildings", 0) == 0:
            rec["warnings"].append("OSM : 0 bâtiment renvoyé (zone vide ou réponse tronquée ?)")


if __name__ == "__main__":
    main()
