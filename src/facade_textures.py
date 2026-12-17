r"""Étape 2 (roadmap) : textures de façade redressées depuis les photos Mapillary, pour UN bâtiment (0.12.1 : pose SfM + vraie caméra).

  python src\facade_textures.py --building "Marina 101" [--k 2] [--cam-h 2.5] [--max-photos 300] [--radius 0.0013]
  python src\facade_textures.py --id overture/xxxx

Principe : toutes les photos Mapillary non panoramiques autour du bâtiment (fenêtre de ~140 m, PAS seulement celles dont le cap brut vise l'empreinte : le cap brut
se trompe de 20 à 200 degrés) -> pose et caméra calculées par l'API (computed_rotation, camera_parameters...) -> pour chaque mur, les photos où le mur ENTIER est dans
l'image, classées par part d'image occupée x cos(incidence) -> mur redressé en tenant compte de la distorsion (perspective et fisheye ; panoramas ignorés).

Sortie : exports\facades\<bâtiment>\ : wall<i>_<photo>.jpg (mur redressé), overlay_wall<i>_<photo>.jpg (contour du mur sur la photo : JUGE le calage), facades.csv.
Caches : data\media\mapillary\<id>.json (pose) et <id>_2048.jpg (image).

NON TESTÉ sur ta base (SQL, réseau, jeton). Les maths sont testées, dont la convention de rotation sur 4 photos réelles (tests\test_facade_tex.py).
Hauteur d'objectif : 2,5 m supposée (voiture ; vélo/piéton plus bas) : `--cam-h`. Licence : Mapillary = CC BY-SA ; les textures dérivées restent une RÉFÉRENCE pour l'œil
tant que la question n'est pas tranchée (docs\SOURCES.md).
"""
import argparse
import csv
import math
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facade_tex as ft  # noqa: E402
from common import connect, http, load_config, path  # noqa: E402
from mly_info import fetch_info  # noqa: E402
from vision_clip import polygon_points  # noqa: E402


def nearby_photos(con, ring, radius_deg=0.0013, limit=300):
    """Photos Mapillary non panoramiques dans la fenêtre de l'empreinte (+ rayon), les plus proches du centre d'abord : [(id, lon, lat)]."""
    lons, lats = [p[0] for p in ring], [p[1] for p in ring]
    clon, clat = sum(lons) / len(lons), sum(lats) / len(lats)
    rows = con.execute("""SELECT id, lon, lat FROM photos WHERE source = 'mapillary' AND NOT coalesce(is_pano, false)
                          AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?""",
                       [min(lons) - radius_deg, max(lons) + radius_deg, min(lats) - radius_deg, max(lats) + radius_deg]).fetchall()
    kx, ky = 111320.0 * math.cos(math.radians(clat)), 110574.0
    rows.sort(key=lambda r: math.hypot((r[1] - clon) * kx, (r[2] - clat) * ky))
    return rows[:limit]


def find(con, name, bid):
    if bid:
        sql, arg = "SELECT id, name, height, ST_AsText(geom) FROM buildings WHERE id = ?", bid
    else:
        sql, arg = "SELECT id, name, height, ST_AsText(geom) FROM buildings WHERE name ILIKE ? ORDER BY height DESC NULLS LAST LIMIT 5", f"%{name}%"
    return con.execute(sql, [arg]).fetchall()


def fetch_2048(pid, token, dest):
    """Image 2048 px (lien signé redemandé à l'API) avec cache disque."""
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return True
    try:
        r = http().get(f"https://graph.mapillary.com/{pid}", params={"access_token": token, "fields": "thumb_2048_url"}, timeout=30)
        url = r.json().get("thumb_2048_url") if r.status_code == 200 else None
        if not url:
            return False
        r = http().get(url, timeout=60)
        if r.status_code == 200 and len(r.content) > 1000:
            with open(dest, "wb") as f:
                f.write(r.content)
            return True
    except Exception:  # noqa: BLE001  (réseau : on ignore cette photo)
        return False
    return False


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--building")
    g.add_argument("--id")
    ap.add_argument("--k", type=int, default=2, help="photos gardées par mur")
    ap.add_argument("--cam-h", type=float, default=2.5, help="hauteur de l'objectif au-dessus du sol (m)")
    ap.add_argument("--max-photos", type=int, default=300, help="photos voisines examinées (appels API, mis en cache)")
    ap.add_argument("--radius", type=float, default=0.0013, help="marge de recherche autour de l'empreinte, en degrés (~140 m)")
    ap.add_argument("--px-per-m", type=int, default=40)
    args = ap.parse_args()
    token = os.environ.get("MAPILLARY_TOKEN", "")
    if not token or "xxxx" in token:
        sys.exit("MAPILLARY_TOKEN absent ou factice (.env).")
    cfg = load_config()
    con = connect(cfg)
    found = find(con, args.building, args.id)
    if not found:
        sys.exit("Bâtiment introuvable.")
    if len(found) > 1:
        print("Plusieurs bâtiments, le plus haut est pris :", [(r[0], r[1], r[2]) for r in found])
    bid, name, height, wkt = found[0]
    height = float(height or 30.0)
    ring = ft.outer_ring(polygon_points(wkt))
    near = nearby_photos(con, ring, args.radius, args.max_photos)
    print(f"{name or bid} : {height:.0f} m, {len(ring)} sommets, {len(near)} photos voisines : lecture des poses (cache)...")
    with ThreadPoolExecutor(max_workers=8) as ex:
        infos = list(ex.map(lambda r: fetch_info(str(r[0]).split("/")[-1], token), near))
    cams = [c for c in (ft.make_camera(i, args.cam_h) for i in infos if i) if c]
    types = {t: sum(c["type"] == t for c in cams) for t in ("perspective", "fisheye")}
    print(f"  {len(cams)} caméras utilisables (panoramas et poses manquantes écartés) : {types}")
    stats = {}
    plan = ft.plan_cameras(ring, height, cams, k=args.k, stats=stats)
    if not plan:
        print("  entonnoir (paires mur x photo) :", stats)
        print("  longueurs de murs (m) :", [round(w['length']) for w in ft.walls(ring)])
        sys.exit("Aucun mur n'est entièrement visible sur une photo voisine (essaie --radius 0.002 ou --max-photos 600).")

    from PIL import Image
    import numpy as np
    by_id = {c["id"]: c for c in cams}
    walls = ft.walls(ring)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", name or bid).strip("_")
    out_dir = os.path.dirname(path("exports", "facades", slug, "x"))
    rows = []
    for c in plan:
        pid = c["photo"]
        dest = path("data", "media", "mapillary", pid + "_2048.jpg")
        if not fetch_2048(pid, token, dest):
            print(f"  photo {pid} non téléchargeable : ignorée")
            continue
        pil = Image.open(dest).convert("RGB")
        cam, wall = by_id[pid], walls[c["wall"]]
        ow, oh = ft.output_size(wall["length"], c["z0"], c["z1"], args.px_per_m)
        Image.fromarray(ft.render_wall(np.asarray(pil), cam, wall, c["z0"], c["z1"], ow, oh)).save(os.path.join(out_dir, f"wall{c['wall']}_{pid}.jpg"), quality=92)
        ft.draw_wall_outline(pil, cam, wall, c["z0"], c["z1"]).save(os.path.join(out_dir, f"overlay_wall{c['wall']}_{pid}.jpg"), quality=85)
        rows.append([c["wall"], pid, cam["type"], round(c["score"], 3), round(c["area"], 3), round(c["dist_m"], 1), round(c["z0"], 1), round(c["z1"], 1), ow, oh])
        print(f"  mur {c['wall']} <- {pid} ({cam['type']}) : {100 * c['area']:.0f} % de l'image, {c['dist_m']:.0f} m, z {c['z0']:.0f}-{c['z1']:.0f} m")
    with open(os.path.join(out_dir, "facades.csv"), "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["wall", "photo", "camera", "score", "area_frac", "dist_m", "z0", "z1", "px_w", "px_h"])
        wr.writerows(rows)
    print(f"{len(rows)} textures dans {out_dir} ; OUVRE les overlay_*.jpg pour juger le calage avant d'aller plus loin.")


if __name__ == "__main__":
    main()
