"""Étape 3 : Mapillary, Panoramax, Wikidata -> tables photos / landmarks.

Chaque source est isolée : une panne n'arrête pas les autres, elle passe l'étape en statut 'degraded'.
Mapillary : MAPILLARY_TOKEN dans .env (jamais dans le code). KartaView : non intégré.
Correctif v0.2 : tuiles adaptatives (subdivision sur HTTP 5xx ou saturation), erreurs journalisées sans fuite du token.
"""
import math
import os
import time

from common import bbox, connect, get_logger, http, load_config, step

log = get_logger("04_harvest_media")
S = http()


def save_photos(con, rows):
    if rows:
        con.executemany("INSERT OR REPLACE INTO photos VALUES (?,?,?,?,?,?,?,?)", rows)


def grid(b, deg):
    nx = max(1, math.ceil((b["east"] - b["west"]) / deg))
    ny = max(1, math.ceil((b["north"] - b["south"]) / deg))
    dx, dy = (b["east"] - b["west"]) / nx, (b["north"] - b["south"]) / ny
    return [(b["west"] + i * dx, b["south"] + j * dy, b["west"] + (i + 1) * dx, b["south"] + (j + 1) * dy)
            for i in range(nx) for j in range(ny)]


# ------------------------------------------------------------------ Mapillary
def mapillary_tile(con, cfg, tile, depth, stats):
    w, s, e, n = tile
    m = cfg["media"]
    r = S.get("https://graph.mapillary.com/images", params={
        "access_token": os.environ["MAPILLARY_TOKEN"], "bbox": f"{w},{s},{e},{n}", "limit": m["mapillary_limit"],
        "fields": "id,geometry,compass_angle,captured_at,thumb_1024_url,is_pano"}, timeout=60)
    if r.status_code in (401, 403):
        raise RuntimeError(f"Token Mapillary refusé (HTTP {r.status_code}) : régénère-le sur mapillary.com/dashboard")
    data = r.json().get("data", []) if r.status_code == 200 else None
    saturated = data is not None and len(data) >= m["mapillary_limit"]
    if data is None or saturated:
        if depth < m["mapillary_max_split_depth"]:
            mx, my = (w + e) / 2, (s + n) / 2
            return sum(mapillary_tile(con, cfg, t, depth + 1, stats)
                       for t in [(w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)])
        if data is None:
            stats["failed_tiles"] += 1
            log.warning("tuile abandonnée %s : HTTP %s %s", tile, r.status_code, r.text[:150].replace("\n", " "))
            return 0
        stats["saturated_tiles"] += 1
    rows = [("mly/" + d["id"], "mapillary", d["geometry"]["coordinates"][0], d["geometry"]["coordinates"][1],
             d.get("compass_angle"), str(d.get("captured_at")), d.get("thumb_1024_url"), bool(d.get("is_pano")))
            for d in data if d.get("geometry")]
    save_photos(con, rows)
    time.sleep(0.1)
    return len(rows)


def mapillary(con, cfg, b, rec):
    if not os.environ.get("MAPILLARY_TOKEN"):
        rec["warnings"].append("MAPILLARY_TOKEN absent : Mapillary ignoré (voir .env.example)")
        return 0
    if "xxxx" in os.environ["MAPILLARY_TOKEN"]:
        rec["warnings"].append("MAPILLARY_TOKEN est encore la valeur d'exemple de .env.example : Mapillary ignoré")
        return 0
    stats = {"failed_tiles": 0, "saturated_tiles": 0}
    total = sum(mapillary_tile(con, cfg, t, 0, stats) for t in grid(b, cfg["media"]["mapillary_tile_deg"]))
    rec["metrics"]["mapillary_stats"] = stats
    if stats["failed_tiles"]:
        rec["warnings"].append(f"Mapillary : {stats['failed_tiles']} tuile(s) en échec définitif (couverture partielle)")
    return total


# ------------------------------------------------------------------ Panoramax
def panoramax(con, b, rec):
    url = "https://api.panoramax.xyz/api/search"
    params = {"bbox": f"{b['west']},{b['south']},{b['east']},{b['north']}", "limit": 1000}
    total, pages = 0, 0
    while url and pages < 50:
        r = S.get(url, params=params, timeout=60)
        if r.status_code != 200:
            rec["warnings"].append(f"Panoramax : HTTP {r.status_code}")
            break
        js = r.json()
        rows = []
        for f in js.get("features", []):
            p = f.get("properties", {})
            lon, lat = f["geometry"]["coordinates"][:2]
            assets = f.get("assets", {})
            href = (assets.get("sd") or assets.get("hd") or {}).get("href")
            rows.append(("pnx/" + f["id"], "panoramax", lon, lat, p.get("view:azimuth"),
                         p.get("datetime"), href, False))
        save_photos(con, rows)
        total += len(rows)
        pages += 1
        nxt = [x for x in js.get("links", []) if x.get("rel") == "next"]
        url, params = (nxt[0]["href"], None) if nxt else (None, None)
    if total == 0:
        log.info("Panoramax : aucune image dans la zone (couverture probablement inexistante)")
    return total


# ------------------------------------------------------------------ Wikidata
def wikidata(con, b):
    q = f"""
    SELECT ?item ?itemLabel ?loc ?h ?img ?typeLabel WHERE {{
      SERVICE wikibase:box {{ ?item wdt:P625 ?loc .
        bd:serviceParam wikibase:cornerSouthWest "Point({b['west']} {b['south']})"^^geo:wktLiteral ;
                        wikibase:cornerNorthEast "Point({b['east']} {b['north']})"^^geo:wktLiteral . }}
      ?item wdt:P31/wdt:P279* wd:Q41176 .
      OPTIONAL {{ ?item wdt:P2048 ?h }} OPTIONAL {{ ?item wdt:P18 ?img }} OPTIONAL {{ ?item wdt:P31 ?type }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,fr,ar". }}
    }}"""
    r = S.get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"}, timeout=120)
    r.raise_for_status()
    rows = {}
    for x in r.json()["results"]["bindings"]:
        qid = x["item"]["value"].rsplit("/", 1)[-1]
        c = x["loc"]["value"].replace("Point(", "").replace(")", "").split()
        rows[qid] = (qid, x.get("itemLabel", {}).get("value"), float(c[0]), float(c[1]),
                     float(x["h"]["value"]) if "h" in x else None,
                     x.get("img", {}).get("value"), x.get("typeLabel", {}).get("value"))
    con.executemany("INSERT OR REPLACE INTO landmarks VALUES (?,?,?,?,?,?,?)", list(rows.values()))
    return len(rows)


def main():
    cfg = load_config()
    b = bbox(cfg)
    with step("04_harvest_media") as rec:
        con = connect(cfg)
        con.execute("""
        CREATE TABLE IF NOT EXISTS photos (id VARCHAR PRIMARY KEY, source VARCHAR, lon DOUBLE, lat DOUBLE,
          compass_angle DOUBLE, captured_at VARCHAR, url VARCHAR, is_pano BOOLEAN);
        CREATE TABLE IF NOT EXISTS landmarks (qid VARCHAR PRIMARY KEY, label VARCHAR, lon DOUBLE, lat DOUBLE,
          height_m DOUBLE, image VARCHAR, type_label VARCHAR);""")
        for name, fn in [("mapillary", lambda: mapillary(con, cfg, b, rec)),
                         ("panoramax", lambda: panoramax(con, b, rec)),
                         ("wikidata", lambda: wikidata(con, b))]:
            try:
                rec["metrics"][name] = fn()
            except Exception as ex:  # noqa: BLE001  (source isolée)
                log.exception("%s en échec", name)
                rec["metrics"][name] = 0
                rec["warnings"].append(f"{name} en échec : {type(ex).__name__}")
        con.close()


if __name__ == "__main__":
    main()
