"""Étape 14 : export 3D LoD1 (emprise extrudée jusqu'à la hauteur) -> exports/<zone>_lod1.glb (+ .obj / .mtl).

Un maillage par classe (ou par origine de hauteur avec --color-by source : bleu = OSM/Overture, vert = DEWA, orange = GBA, rouge = hauteur par
défaut). Sol plat à z = 0 (pas de terrain). Les bâtiments sans hauteur prennent `export.default_height` et sont comptés dans les métriques.
Import Blender : File > Import > glTF 2.0 (.glb) ; échelle : 1 unité = 1 m, centre = centre de la zone.
    python src\\14_export_3d.py                    # ou .\\run.ps1 export
    python src\\14_export_3d.py --color-by source   # contrôler d'où vient chaque hauteur
"""
import argparse
import os
from collections import Counter

import mesh3d
from common import bbox, connect, get_logger, load_config, path, step, table_exists
from logic import export_rows, overlap_pairs

log = get_logger("14_export_3d")


def build_meshes(rows, lon0, lat0, default_h, min_h, max_h, mode, hidden=()):
    """rows : (id, classe, hauteur, source, GeoJSON) ; hidden : identifiants non dessinés. Retourne (maillages par clé, métriques)."""
    meshes, src_count = {}, Counter()
    m = {"buildings": 0, "polygons": 0, "no_geometry": 0, "triangulation_failures": 0, "default_height_used": 0, "max_height_m": 0.0, "hidden_pruned": 0, "tallest": None}
    xs, ys = [], []
    tall = []
    for row in rows:
        _id, cls, h, src, gj = row[:5]
        name = row[5] if len(row) > 5 else None
        if _id in hidden:
            m["hidden_pruned"] += 1
            continue
        polys = mesh3d.polygons_from_geojson(gj, lon0, lat0)
        if not polys:
            m["no_geometry"] += 1
            continue
        hv, dflt = mesh3d.resolve_height(h, default_h, min_h, max_h)
        key = mesh3d.color_key(cls, src, dflt, mode)
        mesh = meshes.setdefault(key, mesh3d.Mesh())
        m["buildings"] += 1
        m["default_height_used"] += int(dflt)
        if hv > m["max_height_m"]:
            m["max_height_m"], m["tallest"] = hv, [_id, src, "defaut" if dflt else "mesuree"]
        src_count["defaut" if dflt else src] += 1
        tall.append((hv, _id, name, cls, "defaut" if dflt else src))
        for outer, holes in polys:
            v, t, ok = mesh3d.extrude(outer, holes, hv)
            m["polygons"] += 1
            m["triangulation_failures"] += int(not ok)
            mesh.add(v, t)
            xs += [p[0] for p in outer]
            ys += [p[1] for p in outer]
    m["_tall"] = sorted(tall, key=lambda t: -t[0])[:20]
    m["triangles"] = sum(x.n_tris for x in meshes.values())
    m["height_sources"] = dict(src_count)
    m["extent_m"] = [round(max(xs) - min(xs)), round(max(ys) - min(ys))] if xs else [0, 0]
    return meshes, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--color-by", choices=["class", "source"])
    ap.add_argument("--default-height", type=float)
    ap.add_argument("--no-obj", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    ec = cfg.get("export", {})
    mode = args.color_by or ec.get("color_by", "class")
    with step("14_export_3d") as rec:
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        rows = export_rows(con)
        pairs = []
        try:                                    # diagnostic (murs superposés = scintillement en 3D) : une panne ici ne bloque pas l'export
            pairs = overlap_pairs(con, 0.1)
            m_overlap = {"overlap_pairs_ge10pct": len(pairs), "overlap_pairs_ge50pct": sum(1 for p in pairs if p[2] >= 0.5),
                         "overlap_near_equal_area": sum(1 for p in pairs if p[2] >= 0.99 and (p[3] or 0) >= 0.9)}
            with open(path("reports", "overlaps.csv"), "w", encoding="utf-8") as f:
                f.write("inner_id,outer_id,overlap_of_inner,area_ratio\n" + "".join(f"{a},{b},{r:.3f},{q or 0:.3f}\n" for a, b, r, q in pairs))
        except Exception as e:                  # noqa: BLE001
            m_overlap = {}
            rec["warnings"].append(f"diagnostic de chevauchement indisponible : {type(e).__name__}: {e}")
        con.close()
        dflt, mn, mx = ec.get("default_height", 6.0), ec.get("min_height", 3.0), ec.get("max_height", 600.0)
        if args.default_height is not None:
            dflt = args.default_height
        hidden = set()
        if pairs and ec.get("prune_hidden", True):
            hidden = mesh3d.hidden_inner(pairs, {r[0]: mesh3d.resolve_height(r[2], dflt, mn, mx)[0] for r in rows})
        b = bbox(cfg)
        lon0, lat0 = (b["west"] + b["east"]) / 2, (b["south"] + b["north"]) / 2
        meshes, m = build_meshes(rows, lon0, lat0, dflt, mn, mx, mode, hidden)
        if not m["buildings"]:
            rec["warnings"].append("Aucun bâtiment exporté")
            return
        suffix = "" if mode == "class" else f"_{mode}"
        glb = path("exports", f"{cfg['area']}_lod1{suffix}.glb")
        m["glb_bytes"] = mesh3d.write_glb(glb, meshes, mode)
        mesh3d.read_glb_header(glb)                                     # relecture : en-tête et blocs cohérents
        m["glb"] = os.path.relpath(glb, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).replace("\\", "/")
        if ec.get("obj", True) and not args.no_obj:
            mesh3d.write_obj(glb[:-4] + ".obj", glb[:-4] + ".mtl", meshes, mode)
        m["color_by"], m["center_lonlat"] = mode, [round(lon0, 5), round(lat0, 5)]
        share = m["default_height_used"] / m["buildings"]
        m["default_height_share"] = round(share, 3)
        if share > 0.2:
            rec["warnings"].append(f"{m['default_height_used']} bâtiments ({share:.0%}) sans hauteur : hauteur par défaut {ec.get('default_height', 6.0)} m")
        if m["triangulation_failures"]:
            rec["warnings"].append(f"{m['triangulation_failures']} emprises mal triangulées (toit partiel) : géométrie invalide ou auto-intersectée")
        tall = m.pop("_tall")
        with open(path("reports", "tallest.csv"), "w", encoding="utf-8") as f:       # les 20 plus hauts : nom, source, hauteur utilisée
            f.write("id,name,class,height_used_m,height_source\n" + "".join(
                f'{i},"{(n or "").replace(chr(34), "")}",{c},{h:.1f},{src}\n' for h, i, n, c, src in tall))
        sus = ec.get("suspect_height", 450.0)
        # un chantier porte la hauteur PRÉVUE (OSM) : légitime, comptée à part ; seul un bâtiment non chantier au-dessus du seuil est suspect
        m["above_suspect_height"] = sum(1 for t in tall if t[0] > sus and t[3] != "chantier")
        m["chantier_above_suspect_height"] = sum(1 for t in tall if t[0] > sus and t[3] == "chantier")
        if m["above_suspect_height"]:
            rec["warnings"].append(f"{m['above_suspect_height']} bâtiment(s) hors chantier au-dessus de {sus:.0f} m : voir reports/tallest.csv (hauteur erronée ?)")
        rec["metrics"].update(m)
        rec["metrics"].update(m_overlap)


if __name__ == "__main__":
    main()
