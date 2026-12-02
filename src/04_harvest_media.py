"""Étape 3 : Mapillary, Panoramax, Wikidata -> tables photos / landmarks.

Chaque source est isolée : une panne n'arrête pas les autres, elle passe l'étape en statut 'degraded'.
Mapillary : MAPILLARY_TOKEN dans .env. Requêtes en parallèle, tuiles adaptatives, et CACHE des tuiles déjà récupérées
(table mapillary_tiles) : un nouveau lancement ne refait que ce qui manque. `--refresh` pour tout re-moissonner.
KartaView : non intégré.
"""
import argparse
import math
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import mvt
from common import bbox, connect, get_logger, http, load_config, now, step

log = get_logger("04_harvest_media")
S = http()                      # session du thread principal (Panoramax, Wikidata)
_local = threading.local()
MLY_URL = "https://graph.mapillary.com/images"


def session():
    """Une session HTTP par thread de travail."""
    if not hasattr(_local, "s"):
        _local.s = http()
    return _local.s


def save_photos(con, rows, keep_existing=False):
    """Insertion EN MASSE (Arrow). `executemany` ligne par ligne coûtait ~4 ms/ligne : 97 min pour 290 000 photos.

    keep_existing : ne pas écraser une ligne déjà présente (ex. celle qui a une URL de miniature).
    """
    if not rows:
        return
    import pyarrow as pa
    rows = list({r[0]: r for r in rows}.values())            # dédoublonnage par id
    cols = list(zip(*rows))
    schema = pa.schema([("id", pa.string()), ("source", pa.string()), ("lon", pa.float64()), ("lat", pa.float64()),
                        ("compass_angle", pa.float64()), ("captured_at", pa.string()), ("url", pa.string()),
                        ("is_pano", pa.bool_())])
    cur = con.cursor()          # connexion dédiée : un résultat non consommé sur `con` (ex. fetchone) bloquerait register()
    cur.register("_photos_batch", pa.table(dict(zip(schema.names, cols)), schema=schema))
    try:
        verb = "INSERT OR IGNORE" if keep_existing else "INSERT OR REPLACE"
        cur.execute(f"{verb} INTO photos SELECT * FROM _photos_batch")
    finally:
        cur.unregister("_photos_batch")
        cur.close()


def grid(b, deg):
    nx = max(1, math.ceil((b["east"] - b["west"]) / deg))
    ny = max(1, math.ceil((b["north"] - b["south"]) / deg))
    dx, dy = (b["east"] - b["west"]) / nx, (b["north"] - b["south"]) / ny
    return [(b["west"] + i * dx, b["south"] + j * dy, b["west"] + (i + 1) * dx, b["south"] + (j + 1) * dy)
            for i in range(nx) for j in range(ny)]


def children(tile):
    w, s, e, n = tile
    mx, my = (w + e) / 2, (s + n) / 2
    return [(w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)]


def key(tile):
    return ",".join(f"{v:.6f}" for v in tile)


# ------------------------------------------------------------------ Mapillary
def fetch_tile(tile, depth, token, m):
    """Exécuté dans un thread. Retourne (genre, charge) : rows | rows_saturated | split | fail. Ne touche pas à la base."""
    w, s, e, n = tile
    r = session().get(MLY_URL, params={
        "access_token": token, "bbox": f"{w},{s},{e},{n}", "limit": m["mapillary_limit"],
        "fields": "id,geometry,compass_angle,captured_at,thumb_1024_url,is_pano"}, timeout=60)
    elapsed = r.elapsed.total_seconds() if getattr(r, "elapsed", None) else 0.0
    if r.status_code in (401, 403):
        raise RuntimeError(f"Token Mapillary refusé (HTTP {r.status_code}) : régénère-le sur mapillary.com/dashboard")
    data = r.json().get("data", []) if r.status_code == 200 else None
    saturated = data is not None and len(data) >= m["mapillary_limit"]
    # Constat sur Marina : les grosses tuiles répondent en dizaines de secondes avec des résultats PARTIELS
    # (rappel de 32 % au contrôle) sans jamais atteindre `limit`. Une réponse lente est donc suspecte.
    slow = data is not None and elapsed > m.get("mapillary_slow_s", 8)
    if data is None or saturated or slow:
        if depth < m["mapillary_max_split_depth"]:
            return "split", [(c, depth + 1) for c in children(tile)], elapsed
        if data is None:
            return "fail", f"tuile {tile} : HTTP {r.status_code} {r.text[:150]!r}", elapsed
    rows = [("mly/" + d["id"], "mapillary", d["geometry"]["coordinates"][0], d["geometry"]["coordinates"][1],
             d.get("compass_angle"), str(d.get("captured_at")), d.get("thumb_1024_url"), bool(d.get("is_pano")))
            for d in data if d.get("geometry")]
    return ("rows_saturated" if saturated else "rows_slow" if slow else "rows"), rows, elapsed


def mapillary(con, cfg, b, rec, refresh=False):
    token = os.environ.get("MAPILLARY_TOKEN")
    if not token:
        rec["warnings"].append("MAPILLARY_TOKEN absent : Mapillary ignoré (voir .env.example)")
        return 0
    if "xxxx" in token:
        rec["warnings"].append("MAPILLARY_TOKEN est encore la valeur d'exemple de .env.example : Mapillary ignoré")
        return 0
    m = cfg["media"]
    con.execute("""CREATE TABLE IF NOT EXISTS mapillary_tiles (tile_key VARCHAR PRIMARY KEY, status VARCHAR,
                   n INTEGER, fetched_at VARCHAR)""")
    if refresh:
        con.execute("DELETE FROM mapillary_tiles")
    known = dict(con.execute("SELECT tile_key, status FROM mapillary_tiles").fetchall())
    stats, new_rows, latencies = Counter(), 0, []
    pending = [(t, 0) for t in grid(b, m["mapillary_tile_deg"])]
    with ThreadPoolExecutor(max_workers=m.get("mapillary_workers", 6)) as ex:
        while pending:
            batch, pending = pending, []
            futs = {}
            for tile, depth in batch:
                status = known.get(key(tile))
                if status == "leaf":
                    stats["cached_tiles"] += 1
                elif status == "split":
                    pending += [(c, depth + 1) for c in children(tile)]
                else:
                    futs[ex.submit(fetch_tile, tile, depth, token, m)] = (tile, depth)
            for f in as_completed(futs):
                tile, depth = futs[f]
                kind, payload, elapsed = f.result()   # une erreur d'authentification remonte et arrête l'étape
                latencies.append(elapsed)
                if kind == "split":
                    con.execute("INSERT OR REPLACE INTO mapillary_tiles VALUES (?,?,?,?)", [key(tile), "split", 0, now()])
                    pending += payload
                elif kind == "fail":
                    stats["failed_tiles"] += 1       # non mis en cache : sera retenté au prochain lancement
                    log.warning(payload)
                else:
                    if kind == "rows_saturated":
                        stats["saturated_tiles"] += 1
                    elif kind == "rows_slow":
                        stats["slow_tiles"] += 1
                    save_photos(con, payload)
                    new_rows += len(payload)
                    con.execute("INSERT OR REPLACE INTO mapillary_tiles VALUES (?,?,?,?)",
                                [key(tile), "leaf", len(payload), now()])
                    stats["fetched_tiles"] += 1
    rec["metrics"]["mapillary_stats"] = dict(stats)
    if latencies:
        lat = sorted(latencies)
        rec["metrics"]["latency_s"] = {"p50": round(lat[len(lat) // 2], 2),
                                       "p95": round(lat[int(len(lat) * 0.95)], 2), "max": round(lat[-1], 2)}
    rec["metrics"]["mapillary_total"] = con.execute(
        "SELECT count(*) FROM photos WHERE source = 'mapillary'").fetchone()[0]
    if stats["failed_tiles"]:
        rec["warnings"].append(f"Mapillary : {stats['failed_tiles']} tuile(s) en échec (réessayées au prochain lancement)")
    return new_rows


# ------------------------------------------------------------------ Mapillary : tuiles vectorielles z14
VT_URL = "https://tiles.mapillary.com/maps/vtp/mly1_public/2/{z}/{x}/{y}"


def fetch_vector_tile(z, x, y, token):
    """Exécuté dans un thread. (genre, charge, durée) ; contrôle de cohérence : les points doivent tomber dans la tuile."""
    r = session().get(VT_URL.format(z=z, x=x, y=y), params={"access_token": token}, timeout=120)
    elapsed = r.elapsed.total_seconds() if getattr(r, "elapsed", None) else 0.0
    if r.status_code in (401, 403):
        raise RuntimeError(f"Token Mapillary refusé (HTTP {r.status_code}) : régénère-le sur mapillary.com/dashboard")
    if r.status_code != 200:
        return "fail", f"tuile {z}/{x}/{y} : HTTP {r.status_code}", elapsed
    pts = mvt.decode_points(r.content, "image", z, x, y)
    w, s, e, n = mvt.tile_bounds(z, x, y)
    mx, my = (e - w) * 0.05, (n - s) * 0.05            # tolérance : marge de tampon de la tuile
    outside = sum(not (w - mx <= p["lon"] <= e + mx and s - my <= p["lat"] <= n + my) for p in pts)
    if pts and outside / len(pts) > 0.05:
        return "fail", f"tuile {z}/{x}/{y} : {outside}/{len(pts)} points hors tuile (décodage suspect)", elapsed
    rows = [("mly/" + str(int(p["id"])), "mapillary", p["lon"], p["lat"], p.get("compass_angle"),
             str(p.get("captured_at")), None, bool(p.get("is_pano"))) for p in pts if p.get("id") is not None]
    return "rows", rows, elapsed


def mapillary_vector(con, cfg, b, rec, refresh=False):
    token = os.environ.get("MAPILLARY_TOKEN")
    if not token or "xxxx" in token:
        rec["warnings"].append("MAPILLARY_TOKEN absent ou factice : Mapillary ignoré (voir .env.example)")
        return 0
    z = 14                                               # seul zoom où la couche « image » existe
    con.execute("""CREATE TABLE IF NOT EXISTS mapillary_tiles (tile_key VARCHAR PRIMARY KEY, status VARCHAR,
                   n INTEGER, fetched_at VARCHAR)""")
    if refresh:
        con.execute("DELETE FROM mapillary_tiles WHERE tile_key LIKE 'mvt/%'")
    known = dict(con.execute("SELECT tile_key, status FROM mapillary_tiles WHERE tile_key LIKE 'mvt/%'").fetchall())
    todo = [(x, y) for x, y in mvt.tiles_for_bbox(b, z) if known.get(f"mvt/{z}/{x}/{y}") != "leaf"]
    stats, new_rows, latencies = Counter(cached_tiles=len(mvt.tiles_for_bbox(b, z)) - len(todo)), 0, []
    with ThreadPoolExecutor(max_workers=m_workers(cfg)) as ex:
        futs = {ex.submit(fetch_vector_tile, z, x, y, token): (x, y) for x, y in todo}
        for f in as_completed(futs):
            x, y = futs[f]
            kind, payload, elapsed = f.result()
            latencies.append(elapsed)
            if kind == "fail":
                stats["failed_tiles"] += 1
                log.warning(payload)
                continue
            save_photos(con, payload, keep_existing=True)
            new_rows += len(payload)
            con.execute("INSERT OR REPLACE INTO mapillary_tiles VALUES (?,?,?,?)",
                        [f"mvt/{z}/{x}/{y}", "leaf", len(payload), now()])
            stats["fetched_tiles"] += 1
    rec["metrics"]["mapillary_stats"] = dict(stats)
    if latencies:
        lat = sorted(latencies)
        rec["metrics"]["latency_s"] = {"p50": round(lat[len(lat) // 2], 2), "max": round(lat[-1], 2)}
    rec["metrics"]["mapillary_total"] = con.execute("SELECT count(*) FROM photos WHERE source = 'mapillary'").fetchone()[0]
    if stats["failed_tiles"]:
        rec["warnings"].append(f"Mapillary (tuiles vectorielles) : {stats['failed_tiles']} tuile(s) en échec")
    return new_rows


def m_workers(cfg):
    return cfg["media"].get("mapillary_workers", 6)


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
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="ignorer le cache de tuiles Mapillary")
    ap.add_argument("--mode", choices=["bbox", "vector"], help="bbox : requêtes par boîtes ; vector : tuiles vectorielles z14")
    args, _ = ap.parse_known_args()
    cfg = load_config()
    b = bbox(cfg)
    with step("04_harvest_media") as rec:
        con = connect(cfg)
        con.execute("""
        CREATE TABLE IF NOT EXISTS photos (id VARCHAR PRIMARY KEY, source VARCHAR, lon DOUBLE, lat DOUBLE,
          compass_angle DOUBLE, captured_at VARCHAR, url VARCHAR, is_pano BOOLEAN);
        CREATE TABLE IF NOT EXISTS landmarks (qid VARCHAR PRIMARY KEY, label VARCHAR, lon DOUBLE, lat DOUBLE,
          height_m DOUBLE, image VARCHAR, type_label VARCHAR);""")
        mode = args.mode or cfg["media"].get("mapillary_mode", "bbox")
        rec["metrics"]["mapillary_mode"] = mode
        mly = mapillary_vector if mode == "vector" else mapillary
        for name, fn in [("mapillary", lambda: mly(con, cfg, b, rec, args.refresh)),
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
