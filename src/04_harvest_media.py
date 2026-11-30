"""Étape 3 : moissonne Mapillary, Panoramax et Wikidata sur la zone active -> tables photos / landmarks.

Mapillary : export MAPILLARY_TOKEN=MLY|xxxx|yyyy  (token gratuit : mapillary.com/dashboard/developers)
KartaView : non inclus dans cette V1 (API à vérifier avant de l'intégrer).
"""
import os
import sys
import requests
from common import load_config, bbox, connect

cfg = load_config()
b = bbox(cfg)
con = connect(cfg)
con.execute("""
CREATE TABLE IF NOT EXISTS photos (
  id VARCHAR PRIMARY KEY, source VARCHAR, lon DOUBLE, lat DOUBLE,
  compass_angle DOUBLE, captured_at VARCHAR, url VARCHAR, is_pano BOOLEAN);
CREATE TABLE IF NOT EXISTS landmarks (
  qid VARCHAR PRIMARY KEY, label VARCHAR, lon DOUBLE, lat DOUBLE,
  height_m DOUBLE, image VARCHAR, type_label VARCHAR);
""")


def save_photos(rows):
    if rows:
        con.executemany("INSERT OR REPLACE INTO photos VALUES (?,?,?,?,?,?,?,?)", rows)


# ---------------- Mapillary : requête par tuiles, subdivision récursive si saturée ------------
def mapillary(w, s, e, n, depth=0):
    token = os.environ.get("MAPILLARY_TOKEN")
    if not token:
        print("MAPILLARY_TOKEN absent : Mapillary ignoré.")
        return 0
    if (e - w) > cfg["media"]["mapillary_tile_deg"] or (n - s) > cfg["media"]["mapillary_tile_deg"]:
        mx, my = (w + e) / 2, (s + n) / 2
        return sum(mapillary(*q, depth + 1) for q in
                   [(w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)])
    r = requests.get("https://graph.mapillary.com/images", params={
        "access_token": token, "bbox": f"{w},{s},{e},{n}", "limit": 2000,
        "fields": "id,geometry,compass_angle,captured_at,thumb_1024_url,is_pano"}, timeout=60)
    r.raise_for_status()
    data = r.json().get("data", [])
    if len(data) >= 2000 and depth < 6:                    # tuile saturée -> on découpe
        mx, my = (w + e) / 2, (s + n) / 2
        return sum(mapillary(*q, depth + 1) for q in
                   [(w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)])
    rows = [("mly/" + d["id"], "mapillary", d["geometry"]["coordinates"][0], d["geometry"]["coordinates"][1],
             d.get("compass_angle"), str(d.get("captured_at")), d.get("thumb_1024_url"), bool(d.get("is_pano")))
            for d in data if d.get("geometry")]
    save_photos(rows)
    return len(rows)


# ---------------- Panoramax : API STAC (instance fédérée) --------------------------------------
def panoramax():
    url = "https://api.panoramax.xyz/api/search"
    params = {"bbox": f"{b['west']},{b['south']},{b['east']},{b['north']}", "limit": 1000}
    total = 0
    while url:
        r = requests.get(url, params=params, timeout=60)
        if r.status_code != 200:
            print("Panoramax : réponse", r.status_code, "- ignoré.")
            break
        js = r.json()
        rows = []
        for f in js.get("features", []):
            p = f.get("properties", {})
            lon, lat = f["geometry"]["coordinates"][:2]
            href = (f.get("assets", {}).get("sd") or f.get("assets", {}).get("hd") or {}).get("href")
            rows.append(("pnx/" + f["id"], "panoramax", lon, lat, p.get("view:azimuth"),
                         p.get("datetime"), href, False))
        save_photos(rows)
        total += len(rows)
        nxt = [l for l in js.get("links", []) if l.get("rel") == "next"]
        url, params = (nxt[0]["href"], None) if nxt else (None, None)
    return total


# ---------------- Wikidata : monuments / tours géolocalisés dans la zone -----------------------
def wikidata():
    q = f"""
    SELECT ?item ?itemLabel ?loc ?h ?img ?typeLabel WHERE {{
      SERVICE wikibase:box {{ ?item wdt:P625 ?loc .
        bd:serviceParam wikibase:cornerSouthWest "Point({b['west']} {b['south']})"^^geo:wktLiteral ;
                        wikibase:cornerNorthEast "Point({b['east']} {b['north']})"^^geo:wktLiteral . }}
      ?item wdt:P31/wdt:P279* wd:Q41176 .                 # instance de "bâtiment" (ou sous-classe)
      OPTIONAL {{ ?item wdt:P2048 ?h }} OPTIONAL {{ ?item wdt:P18 ?img }} OPTIONAL {{ ?item wdt:P31 ?type }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,fr,ar". }}
    }}"""
    r = requests.get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"},
                     headers={"User-Agent": "dubai-atlas/0.1 (projet perso)"}, timeout=120)
    r.raise_for_status()
    rows = {}
    for x in r.json()["results"]["bindings"]:
        qid = x["item"]["value"].rsplit("/", 1)[-1]
        coords = x["loc"]["value"].replace("Point(", "").replace(")", "").split()
        rows[qid] = (qid, x.get("itemLabel", {}).get("value"), float(coords[0]), float(coords[1]),
                     float(x["h"]["value"]) if "h" in x else None,
                     x.get("img", {}).get("value"), x.get("typeLabel", {}).get("value"))
    con.executemany("INSERT OR REPLACE INTO landmarks VALUES (?,?,?,?,?,?,?)", list(rows.values()))
    return len(rows)


if __name__ == "__main__":
    for name, fn in [("Mapillary", lambda: mapillary(b["west"], b["south"], b["east"], b["north"])),
                     ("Panoramax", panoramax), ("Wikidata", wikidata)]:
        try:
            print(name, fn(), "éléments")
        except Exception as ex:
            print(f"{name} : erreur {ex}", file=sys.stderr)
