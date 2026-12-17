r"""Étape 2 (roadmap) : textures de façade redressées depuis les photos Mapillary, pour UN bâtiment.

  python src\facade_textures.py --building "Marina 101" [--k 2] [--fov 75] [--yaw 0] [--cam-h 2.5]
  python src\facade_textures.py --id overture/xxxx

Sortie : exports\facades\<bâtiment>\ : wall<i>_<photo>.jpg (mur redressé), overlay_wall<i>_<photo>.jpg (quadrilatère projeté sur la photo : CONTRÔLE le calage),
facades.csv (mur, photo, score, distance, plage d'altitude). Les photos sont téléchargées dans data\media\mapillary\ (cache partagé avec 11_vision_classify).

NON TESTÉ sur ta base (la partie SQL et le téléchargement n'ont pas pu être exécutés) ; les maths sont testées (tests\test_facade_tex.py).
Licence : photos Mapillary = CC BY-SA ; les textures dérivées restent une RÉFÉRENCE pour l'œil tant que la question n'est pas tranchée (docs\SOURCES.md).
"""
import argparse
import csv
import importlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facade_tex as ft  # noqa: E402
from common import connect, load_config, path  # noqa: E402
from vision_clip import polygon_points  # noqa: E402


def candidates(con, building_id, min_d=8.0, max_d=150.0):
    """Photos Mapillary non panoramiques rattachées au bâtiment (rayon de visée) : [{id, lon, lat, heading, dist_m}]."""
    rows = con.execute("""
        SELECT p.id, p.lon, p.lat, p.compass_angle, pb.dist_m FROM photo_building pb JOIN photos p ON p.id = pb.photo_id
        WHERE pb.building_id = ? AND p.source = 'mapillary' AND NOT coalesce(p.is_pano, false) AND p.compass_angle IS NOT NULL
          AND pb.dist_m BETWEEN ? AND ?""", [building_id, min_d, max_d]).fetchall()
    return [{"id": r[0], "lon": r[1], "lat": r[2], "heading": r[3], "dist_m": r[4]} for r in rows]


def find(con, name, bid):
    if bid:
        sql, arg = "SELECT id, name, height, ST_AsText(geom) FROM buildings WHERE id = ?", bid
    else:
        sql, arg = "SELECT id, name, height, ST_AsText(geom) FROM buildings WHERE name ILIKE ? ORDER BY height DESC NULLS LAST LIMIT 5", f"%{name}%"
    return con.execute(sql, [arg]).fetchall()


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--building")
    g.add_argument("--id")
    ap.add_argument("--k", type=int, default=2, help="photos gardées par mur")
    ap.add_argument("--fov", type=float, default=None, help="champ horizontal supposé (défaut : vision.fov_deg de config.yaml)")
    ap.add_argument("--yaw", type=float, default=0.0, help="correction de cap en degrés, ajoutée à tous les caps (caler le quadrilatère)")
    ap.add_argument("--cam-h", type=float, default=2.5, help="hauteur de la caméra au-dessus du sol (m)")
    ap.add_argument("--px-per-m", type=int, default=40)
    args = ap.parse_args()
    cfg = load_config()
    fov = args.fov or cfg.get("vision", {}).get("fov_deg", 75.0)
    con = connect(cfg)
    found = find(con, args.building, args.id)
    if not found:
        sys.exit("Bâtiment introuvable.")
    if len(found) > 1:
        print("Plusieurs bâtiments, le plus haut est pris :", [(r[0], r[1], r[2]) for r in found])
    bid, name, height, wkt = found[0]
    height = float(height or 30.0)
    ring = ft.outer_ring(polygon_points(wkt))
    photos = candidates(con, bid)
    print(f"{name or bid} : {height:.0f} m, {len(ring)} sommets, {len(photos)} photos candidates")
    plan = ft.plan(ring, height, photos, k=args.k, fov=fov, cam_h=args.cam_h, yaw_offset=args.yaw)
    if not plan:
        sys.exit("Aucun mur n'est entièrement visible sur une photo (essaie --fov plus grand ou --yaw).")

    vis = importlib.import_module("11_vision_classify")                      # fetch_image : cache + lien signé redemandé à l'API
    from PIL import Image
    token = os.environ.get("MAPILLARY_TOKEN", "")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", name or bid).strip("_")
    out = path("exports", "facades", slug, "x")
    out_dir = os.path.dirname(out)
    rows = []
    for c in plan:
        pid = c["photo"].split("/")[-1]
        dest = path("data", "media", "mapillary", pid + ".jpg")
        if not vis.fetch_image(c["photo"], None, token, dest):
            print(f"  photo {pid} non téléchargeable : ignorée")
            continue
        img = Image.open(dest).convert("RGB")
        w_px, h_px = img.size
        # le plan a supposé 1024 x 768 : on le refait avec la vraie taille pour cette photo
        wall = ft.walls(ring)[c["wall"]]
        p = next(x for x in photos if x["id"] == c["photo"])
        f = ft.focal_px(w_px, fov)
        lo, hi = ft.visible_z_range(c["dist_m"], f, h_px * 0.95, args.cam_h, height)
        quad = ft.wall_quad(wall, lo, hi, p["lon"], p["lat"], args.cam_h, p["heading"], f, w_px, h_px, args.yaw)
        if quad is None or not ft.quad_in_image(quad, w_px, h_px):
            print(f"  photo {pid} mur {c['wall']} : hors image avec la vraie taille ({w_px}x{h_px})")
            continue
        ow, oh = ft.output_size(wall["length"], lo, hi, args.px_per_m)
        ft.rectify(img, quad, ow, oh).save(os.path.join(out_dir, f"wall{c['wall']}_{pid}.jpg"), quality=92)
        ft.overlay_quad(img, quad).save(os.path.join(out_dir, f"overlay_wall{c['wall']}_{pid}.jpg"), quality=85)
        rows.append([c["wall"], c["photo"], round(c["score"], 3), round(c["dist_m"], 1), round(lo, 1), round(hi, 1), ow, oh])
        print(f"  mur {c['wall']} <- {pid} : score {c['score']:.2f}, {c['dist_m']:.0f} m, z {lo:.0f}-{hi:.0f} m")
    with open(os.path.join(out_dir, "facades.csv"), "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["wall", "photo", "score", "dist_m", "z0", "z1", "px_w", "px_h"])
        wr.writerows(rows)
    print(f"{len(rows)} textures dans {out_dir} ; OUVRE les overlay_*.jpg pour juger le calage avant d'aller plus loin.")


if __name__ == "__main__":
    main()
