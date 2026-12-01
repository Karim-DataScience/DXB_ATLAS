"""Étape 1b : OSM via Overpass (zone pilote). Pour tout Dubaï : extrait Geofabrik GCC + ogr2ogr.

Correctif v0.2 : User-Agent identifiable (Overpass renvoyait 406 au client Python par défaut) + miroirs de secours.
"""
import argparse
import csv
import json
import os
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


def tags(e):
    return json.dumps(e.get("tags", {}), ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="ignorer les CSV OSM déjà téléchargés")
    args, _ = ap.parse_known_args()
    cfg = load_config()
    b = bbox(cfg)
    BB = f"{b['south']},{b['west']},{b['north']},{b['east']}"  # ordre Overpass : S,W,N,E
    # `out body` (et non `out tags`) : sans lui les nœuds n'ont ni lat ni lon (cause du KeyError 'lon' en v0.2.0)
    layers = [
        ("buildings", f'[out:json][timeout:240];way["building"]({BB});out geom tags;',
         lambda e: (e["id"], poly_wkt(e["geometry"]), tags(e)) if "geometry" in e else None),
        ("roads", f'[out:json][timeout:240];way["highway"]({BB});out geom tags;',
         lambda e: (e["id"], line_wkt(e["geometry"]), tags(e)) if "geometry" in e else None),
        ("trees", f'[out:json][timeout:240];node["natural"="tree"]({BB});out body;',
         lambda e: (e["id"], f"POINT({e['lon']} {e['lat']})", tags(e)) if "lon" in e and "lat" in e else None),
    ]

    with step("02_ingest_osm") as rec:
        ok = 0
        for name, q, build in layers:       # chaque couche est isolée : l'échec de l'une ne perd pas les autres
            out = path("data", "raw", f"osm_{name}_{cfg['area']}.csv")
            if os.path.exists(out) and not args.force:
                rec["metrics"][name] = "cached"
                ok += 1
                continue
            try:
                rows = [r for r in map(build, query(q)) if r and r[1]]
                with open(out, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["osm_id", "wkt", "tags"])
                    w.writerows(rows)
                rec["metrics"][name] = len(rows)
                ok += 1
            except Exception as ex:  # noqa: BLE001
                log.exception("couche OSM %s en échec", name)
                rec["metrics"][name] = 0
                rec["warnings"].append(f"OSM {name} en échec : {type(ex).__name__}: {ex}")
            time.sleep(2)
        if ok == 0:
            raise RuntimeError("Aucune couche OSM récupérée")
        if rec["metrics"].get("buildings", 0) == 0:
            rec["warnings"].append("OSM : 0 bâtiment renvoyé (zone vide ou réponse tronquée ?)")


if __name__ == "__main__":
    main()
