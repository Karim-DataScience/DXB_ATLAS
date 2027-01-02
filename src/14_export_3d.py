"""Étape 14 : export 3D LoD1 (emprise extrudée jusqu'à la hauteur) -> exports/<zone>_lod1.glb (+ .obj / .mtl).

Un maillage par classe (ou par origine de hauteur avec --color-by source : bleu = OSM/Overture, vert = DEWA, orange = GBA, rouge = hauteur par
défaut). Sol plat à z = 0 (pas de terrain). Les bâtiments sans hauteur prennent `export.default_height` et sont comptés dans les métriques.
Import Blender : File > Import > glTF 2.0 (.glb) ; échelle : 1 unité = 1 m, centre = centre de la zone.
    python src\\14_export_3d.py                    # ou .\\run.ps1 export
    python src\\14_export_3d.py --color-by source   # contrôler d'où vient chaque hauteur
"""
import argparse
import hashlib
import json
import math
import os
from collections import Counter

import context
import fiches
import mesh3d
import models
import parts
import photo_textures
import shapes as forms
import rooftops
import scatter
import scene_layers
import water_depth
from common import bbox, connect, geom_from_parquet_expr, get_logger, load_config, path, step, table_exists
import logic
from logic import export_rows, overlap_pairs, scene_land, scene_roads, scene_trees, scene_water, scene_water_outer

log = get_logger("14_export_3d")


def build_meshes(rows, lon0, lat0, default_h, min_h, max_h, mode, hidden=(), parts_by=None, skip_ids=(), chantier_tower_m=None, roof_details=False, fiche_keys=None, podium=None, style_blocks=False, formes=None):
    """rows : (id, classe, hauteur, source, GeoJSON) ; hidden : identifiants non dessinés. Retourne (maillages par clé, métriques)."""
    meshes, src_count = {}, Counter()
    m = {"buildings": 0, "polygons": 0, "no_geometry": 0, "triangulation_failures": 0, "default_height_used": 0, "max_height_m": 0.0, "hidden_pruned": 0, "tallest": None,
         "buildings_with_parts": 0, "parts_drawn": 0, "replaced_by_model": 0, "parts_rejected": Counter(), "_parts_log": [], "roof_details": 0}
    xs, ys = [], []
    tall, drawn = [], []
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
        if chantier_tower_m and mode == "class" and cls == "chantier" and hv >= chantier_tower_m:
            key = "tour"                                    # grand chantier : rendu comme la tour achevée (fenêtres) plutôt qu'en béton nu aveugle
            m["chantier_as_tower"] = m.get("chantier_as_tower", 0) + 1
        if mode == "class" and fiche_keys and _id in fiche_keys and _id not in skip_ids:
            key = fiche_keys[_id]                           # façade saisie dans la fiche : maillage et matériau propres
            m["fiches_facade"] = m.get("fiches_facade", 0) + 1
        elif mode == "class" and style_blocks and _id not in skip_ids and not (podium and _id in podium):
            area = fiches.area_m2(polys)
            base_h = mesh3d.resolve_height(podium[_id], default_h, min_h, max_h)[0] if podium and _id in podium else hv
            block = fiches.block_key(_id, cls, area, base_h)
            if block:
                key = block
                m["blocks_styled"] = m.get("blocks_styled", 0) + 1
                if base_h >= 40.0 and area >= fiches.BLOCK_TALL_AREA:
                    m.setdefault("_big_blocks", []).append((_id, name, round(area), round(base_h, 1), src))
        mesh = meshes.setdefault(key, mesh3d.Mesh())
        m["buildings"] += 1
        m["default_height_used"] += int(dflt)
        if hv > m["max_height_m"]:
            m["max_height_m"], m["tallest"] = hv, [_id, src, "defaut" if dflt else "mesuree"]
        src_count["defaut" if dflt else src] += 1
        tall.append((hv, _id, name, cls, "defaut" if dflt else src))
        drawn.append((_id, int(round(hv))))                 # au mètre : des écarts de 0,1 m (flottants DuckDB) ne changent pas l'empreinte
        if _id in skip_ids:                                 # remplacé par un modèle 3D (assets/models) : compté, hauteur gardée dans les statistiques, pas dessiné
            m["replaced_by_model"] += 1
            continue
        shapes = [(o, hl, 0.0, hv) for o, hl in polys]
        stacked = None
        if podium and _id in podium:                        # tour sur socle : socle à sa hauteur, parties hautes par-dessus
            base = mesh3d.resolve_height(podium[_id], default_h, min_h, max_h)[0]
            stacked = parts.on_podium(parts.prepare(parts_by[_id][1], lon0, lat0, max_h), polys, base, hv)
        if stacked:
            shapes = stacked
            m["towers_on_podium"] = m.get("towers_on_podium", 0) + 1
        elif parts_by and _id in parts_by:                    # podium + tour : volumes séparés si les données sont cohérentes, sinon LoD1
            cov, prow = parts_by[_id]
            prep = parts.prepare(prow, lon0, lat0, max_h)
            used, why = parts.select(prep, hv, not dflt, cov)
            m["_parts_log"].append((_id, name, len(prow), round(cov, 2) if cov is not None else None, why, round(hv, 1),
                                    round(max(p[3] for p in prep), 1) if prep else None))
            if used:
                shapes = used
                m["buildings_with_parts"] += 1
                m["parts_drawn"] += len(used)
            else:
                m["parts_rejected"][why] += 1
        for outer, holes, z0, z1 in shapes:
            dest = meshes.setdefault("fleche", mesh3d.Mesh()) if len(shapes) > 1 and parts.is_spire(outer, z1) else mesh
            if podium and _id in podium and z0 == 0.0 and style_blocks and mode == "class" and _id not in (fiche_keys or {}):
                block = fiches.block_key(_id, cls, fiches.area_m2([(outer, holes)]), z1)        # le socle seul prend la façade « socle »
                if block:
                    dest = meshes.setdefault(block, mesh3d.Mesh())
            bridge = bool(formes and _id in formes and formes[_id].get("propre") and z0 >= 100 and z1 - z0 >= 6)     # passerelle, couronne
            shaped = (formes and _id in formes and mode == "class" and (dest is mesh or bridge) and not holes
                      and (z1 - z0 >= forms.MIN_HEIGHT or bridge) and not key.startswith("fiche~socle"))
            if shaped:                                          # silhouette et relief (src/shapes.py)
                (v, t), (rv, rt) = forms.build(outer, z0, z1, formes[_id], crown=z1 >= max(sh[3] for sh in shapes) - 0.5)
                ok = True
                if rt:
                    colour = formes[_id].get("couleur")
                    meshes.setdefault(f"relief~{colour}" if colour else "toiture", mesh3d.Mesh()).add(rv, rt)
                m["volumes_shaped"] = m.get("volumes_shaped", 0) + 1
            else:
                v, t, ok = mesh3d.extrude(outer, holes, z1, z0)
            m["polygons"] += 1
            m["triangulation_failures"] += int(not ok)
            dest.add(v, t)
            if roof_details and dest is mesh and not shaped:
                rv, rt = rooftops.details(outer, holes, z1)
                if rt:
                    meshes.setdefault("toiture", mesh3d.Mesh()).add(rv, rt)
                    m["roof_details"] += 1
            xs += [p[0] for p in outer]
            ys += [p[1] for p in outer]
    m["_tall"] = sorted(tall, key=lambda t: -t[0])[:20]
    m["_drawn"] = sorted(drawn)
    m["_extent"] = (min(xs), min(ys), max(xs), max(ys)) if xs else None
    m["triangles"] = sum(x.n_tris for x in meshes.values())
    m["height_sources"] = dict(src_count)
    m["extent_m"] = [round(max(xs) - min(xs)), round(max(ys) - min(ys))] if xs else [0, 0]
    return meshes, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--color-by", choices=["class", "source"])
    ap.add_argument("--default-height", type=float)
    ap.add_argument("--no-obj", action="store_true")
    ap.add_argument("--no-models", action="store_true", help="ne pas retirer les bâtiments remplacés par un modèle 3D (assets/models/models.json)")
    ap.add_argument("--no-parts", action="store_true", help="ignorer les parties de bâtiment (LoD1 pur)")
    ap.add_argument("--buildings-only", action="store_true", help="n'exporter que les bâtiments (sans sol, eau, routes, arbres)")
    args = ap.parse_args()
    cfg = load_config()
    ec = cfg.get("export", {})
    mode = args.color_by or ec.get("color_by", "class")
    with step("14_export_3d") as rec:
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        rows = export_rows(con)
        parts_by, podium = None, {}
        if ec.get("use_parts", True) and not args.no_parts and table_exists(con, "building_parts"):
            try:
                parts_by = logic.export_parts(con)
                rows, podium = parts.raise_towers(rows, parts_by)
            except Exception as e:                  # noqa: BLE001
                rec["warnings"].append(f"parties de bâtiment indisponibles : {type(e).__name__}: {str(e)[:120]}")
        low = ec.get("podium_height_m", 24.0)
        if low:
            try:                                    # avant les fiches : une hauteur vérifiée reste prioritaire
                wrong = set(logic.estimated_podiums(con)) | set(logic.complex_outlines(con))
                rows = [(r[0], r[1], float(low), "socle", *r[4:]) if r[0] in wrong else r for r in rows]
            except Exception as e:                  # noqa: BLE001
                rec["warnings"].append(f"socles non corrigés : {type(e).__name__}: {str(e)[:120]}")
        fiche_data = {}
        try:
            fiche_data, warns = fiches.parse(fiches.read_csv(path(ec.get("fiches", "labels/fiches_tours.csv"))),
                                             ec.get("min_height", 3.0), ec.get("max_height", 850.0))
            rec["warnings"].extend(f"fiches : {w}" for w in warns)
            unknown = set(fiche_data) - {r[0] for r in rows}
            if unknown:
                rec["warnings"].append(f"fiches : {len(unknown)} identifiant(s) absent(s) de cette zone")
            rows = fiches.apply_heights(rows, fiche_data)
        except Exception as e:                  # noqa: BLE001  (fichier mal formé : l'export continue sans fiches)
            rec["warnings"].append(f"fiches non appliquées : {type(e).__name__}: {str(e)[:160]}")
        photos = {}
        if table_exists(con, "photo_building") and table_exists(con, "photos"):
            try:                                # photo Mapillary la plus proche de chaque bâtiment, pour le lien de la fiche
                photos = dict(con.execute("""SELECT pb.building_id, arg_min(p.id, pb.dist_m) FROM photo_building pb JOIN photos p ON p.id = pb.photo_id
                                             WHERE NOT coalesce(p.is_pano, false) GROUP BY pb.building_id""").fetchall())
            except Exception as e:              # noqa: BLE001
                rec["warnings"].append(f"photos des fiches indisponibles : {type(e).__name__}: {str(e)[:120]}")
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
        b = bbox(cfg)
        lon0, lat0 = (b["west"] + b["east"]) / 2, (b["south"] + b["north"]) / 2
        layers = [] if args.buildings_only else ec.get("layers", ["ground", "land", "water", "roads", "trees"])
        scene = {}
        for name in layers:                     # chaque couche est isolée : l'absence d'une table (eau non téléchargée...) n'arrête pas l'export
            try:
                if name == "roads" and table_exists(con, "roads"):
                    scene["roads"] = scene_roads(con)
                elif name == "trees" and table_exists(con, "trees"):
                    scene["trees"] = scene_trees(con)
                elif name == "water" and table_exists(con, "water"):
                    scene["water"] = scene_water(con, b["west"], b["south"], b["east"], b["north"])
                    wm = ec.get("water_margin_m", 15000.0)                 # mer lointaine : l'eau Overture continue au-delà de la zone, plus grossièrement simplifiée
                    if wm and wm > 0:
                        dlat = wm / 111320.0
                        dlon = wm / (111320.0 * math.cos(math.radians((b["south"] + b["north"]) / 2)))
                        outer = (b["west"] - dlon, b["south"] - dlat, b["east"] + dlon, b["north"] + dlat)
                        scene["water"] = scene["water"] + scene_water_outer(con, (b["west"], b["south"], b["east"], b["north"]), outer)
                elif name == "land" and table_exists(con, "land_areas"):
                    scene["land"] = scene_land(con, b["west"], b["south"], b["east"], b["north"])
                elif name in ("roads", "trees", "water", "land"):
                    rec["warnings"].append(f"couche « {name} » absente de la base (table manquante) : ignorée")
            except Exception as e:              # noqa: BLE001
                rec["warnings"].append(f"couche « {name} » indisponible : {type(e).__name__}: {str(e)[:120]}")
        far = None                              # couronne lointaine (src/fetch_context.py) : à lire AVANT la fermeture de la base
        if float(ec.get("context_margin_m", 0.0)) > 0 and not args.buildings_only:
            files = context.files(path, cfg["area"])
            if all(os.path.exists(f) for f in files):
                try:
                    far = context.read(con, geom_from_parquet_expr, *files, b)
                except Exception as e:          # noqa: BLE001  (décor facultatif)
                    rec["warnings"].append(f"couronne de contexte indisponible : {type(e).__name__}: {str(e)[:160]}")
            else:
                rec["warnings"].append("couronne de contexte absente : lance src/fetch_context.py pour cette zone")
        dflt, mn, mx = ec.get("default_height", 6.0), ec.get("min_height", 3.0), ec.get("max_height", 600.0)
        if args.default_height is not None:
            dflt = args.default_height
        hidden = set()
        if pairs and ec.get("prune_hidden", True):
            hidden = mesh3d.hidden_inner(pairs, {r[0]: mesh3d.resolve_height(podium.get(r[0], r[2]), dflt, mn, mx)[0] for r in rows})
        skip_ids = set()
        man_path = path("assets", "models", "models.json")
        if ec.get("use_models", True) and not args.no_models and os.path.exists(man_path):
            with open(man_path, encoding="utf-8-sig") as f:
                manifest, man_errs = models.load_manifest(f.read())
            manifest, no_file = models.split_by_file(manifest, lambda rel: os.path.exists(path("assets", "models", rel)))
            rec["warnings"].extend(f"models.json : fichier introuvable pour « {e['building']} » ({e['file']}) : boîte conservée" for e in no_file)
            skip_ids = models.replaced_ids(rows, manifest)
            rec["warnings"].extend(f"models.json : {x}" for x in man_errs)
            rec["warnings"].extend(f"models.json : « {e['building']} » absent des bâtiments nommés, boîte conservée" for e in manifest
                                   if not any(len(r) > 5 and r[5] and r[0] in skip_ids and models.buildings_index.normalize(r[5]) == models.buildings_index.normalize(e["building"]) for r in rows))
        formes = {}
        if ec.get("shapes", True):
            for r in rows:                              # relief par défaut pour les tours, puis lignes de labels/formes.csv
                h = mesh3d.resolve_height(r[2], dflt, mn, mx)[0]
                if h >= ec.get("shapes_min_height", 60.0):
                    formes[r[0]] = forms.default(fiche_data.get(r[0], {}).get("style"), h)
            try:
                for row in fiches.read_csv(path("labels", "formes.csv")):
                    if row.get("id") in formes:
                        formes[row["id"]], warns = forms.parse_row(row, formes[row["id"]])
                        rec["warnings"].extend(f"formes : {w}" for w in warns)
            except Exception as e:              # noqa: BLE001
                rec["warnings"].append(f"formes.csv non appliqué : {type(e).__name__}: {str(e)[:160]}")
        if formes:
            names = {r[0]: (r[5] if len(r) > 5 else None, r[2]) for r in rows}
            with open(path("reports", "formules.md"), "w", encoding="utf-8") as f:      # la formule de chaque tour nommée
                f.write("".join(f"- **{n}** ({float(h):.0f} m) : {forms.formula(formes[i], float(h))}\n"
                                for i, (n, h) in sorted(names.items(), key=lambda kv: str(kv[1][0])) if i in formes and n and h))
        meshes, m = build_meshes(rows, lon0, lat0, dflt, mn, mx, mode, hidden, parts_by, skip_ids, ec.get("chantier_as_tower_m", 100.0),
                                 bool(ec.get("roof_details", False)) and not args.buildings_only,
                                 {**fiches.material_keys(fiche_data), **{i: photo_textures.material_key(i, v["width_m"], v["height_m"])
                                                                        for i, v in photo_textures.load_index(path()).items()}}, podium, bool(ec.get("style_blocks", True)), formes)
        with open(path("reports", "big_blocks.csv"), "w", encoding="utf-8") as f:       # grands blocs de 40 m et plus : hauteur à contrôler
            f.write("id,name,area_m2,height_m,height_source\n" + "".join(
                f'{i},"{(n or "").replace(chr(34), "")}",{a},{h},{s}\n' for i, n, a, h, s in sorted(m.pop("_big_blocks", []), key=lambda b: -b[2] * b[3])))
        parts_log = m.pop("_parts_log")
        m["parts_rejected"] = dict(m["parts_rejected"])
        if parts_log:
            with open(path("reports", "parts_used.csv"), "w", encoding="utf-8") as f:            # quels bâtiments ont des parties, et pourquoi acceptées ou non
                f.write("id,name,n_parts,coverage,decision,building_height_m,parts_top_m\n" + "".join(
                    f'{i},"{(n or "").replace(chr(34), "")}",{k},{c},{w},{hb},{pt}\n' for i, n, k, c, w, hb, pt in parts_log))
        if not m["buildings"]:
            con.close()
            rec["warnings"].append("Aucun bâtiment exporté")
            return
        con.close()
        extent = m.pop("_extent")
        drawn = m.pop("_drawn")
        m["tallest5"] = [[t[1], t[2], round(t[0], 1), t[4]] for t in m["_tall"][:5]]      # id, nom, hauteur, source : à comparer d'un run à l'autre (saut 445 <-> 516 m)
        m["export_digest"] = hashlib.md5(json.dumps(drawn).encode()).hexdigest()[:12]            # empreinte (id, hauteur) des bâtiments dessinés
        m["hidden_digest"] = hashlib.md5(",".join(sorted(hidden)).encode()).hexdigest()[:12]     # empreinte des emprises écartées
        layer_m = {}
        if "ground" in layers:
            layer_m.update(scene_layers.build_ground(meshes, extent, margin=float(ec.get("ground_margin_m", 1500.0))))
        if "land" in scene:
            layer_m.update(scene_layers.build_land(meshes, scene["land"], lon0, lat0))
        if "water" in scene:
            layer_m.update(scene_layers.build_water(meshes, scene["water"], lon0, lat0))
            try:                                                       # distance au rivage cuite en image : turquoise près de la côte, bleu profond au large (blender/surfaces.py)
                wpolys = [[outer] + list(holes) for _id, gj in scene["water"] for outer, holes in mesh3d.polygons_from_geojson(gj, lon0, lat0)]
                arr, wmeta = water_depth.shore_map(wpolys, half_m=float(ec.get("shore_half_m", 3000.0)), res_m=float(ec.get("shore_res_m", 4.0)),
                                                   dmax_m=float(ec.get("shore_dmax_m", 250.0)))
                water_depth.save(arr, wmeta, path("exports", f"{cfg['area']}_water_shore.png"), path("exports", f"{cfg['area']}_water_shore.json"))
                m["water_shore"] = {k: wmeta[k] for k in ("w", "h", "res_m", "dmax_m", "water_share")}
            except Exception as e:                                     # noqa: BLE001  (carte facultative : l'eau garde sa couleur unie)
                rec["warnings"].append(f"carte de rivage de l'eau non écrite : {type(e).__name__}: {str(e)[:120]}")
        if "roads" in scene:
            layer_m.update(scene_layers.build_roads(meshes, scene["roads"], lon0, lat0))
            try:                                                       # polylignes des routes pour les voitures animées (blender/traffic_scene.py)
                tcls = {"primary", "secondary", "tertiary", "residential", "unclassified"}
                tl = [[[round(x, 1), round(y, 1)] for x, y in line] for _i, c, gj in scene["roads"] if (c or "") in tcls for line in scene_layers.lines_from_geojson(gj, lon0, lat0)]
                with open(path("exports", f"{cfg['area']}_traffic.json"), "w", encoding="utf-8") as f:
                    json.dump({"center_lonlat": [lon0, lat0], "lines": tl}, f)
                layer_m["traffic_lines"] = len(tl)
            except Exception as e:                                     # noqa: BLE001
                rec["warnings"].append(f"routes de circulation non écrites : {type(e).__name__}: {str(e)[:120]}")
            if ec.get("road_details", True):                           # trottoirs et tirets axiaux plausibles (décor, pas des données) : voir scene_layers.build_road_details
                layer_m.update(scene_layers.build_road_details(meshes, scene["roads"], lon0, lat0, float(ec.get("sidewalk_m", scene_layers.SIDEWALK_WIDTH_M))))
        instanced = [] if ec.get("tree_instances", False) else None        # arbres posés par blender/vegetation.py
        if "trees" in scene:
            if instanced is None:
                layer_m.update(scene_layers.build_trees(meshes, scene["trees"], lon0, lat0))
            else:
                instanced += [[*(round(v, 2) for v in mesh3d.to_local(lon, lat, lon0, lat0)), "tree", 7.0] for lon, lat in scene["trees"]]
                layer_m["trees"] = len(scene["trees"])
        if far:
            layer_m.update(context.build(meshes, *far, lon0, lat0, mx))
        m["triangles"] = sum(x.n_tris for x in meshes.values())
        if scene.get("land"):                                          # quels sous-types / classes Overture sont retenus (les dessiner ou non dépend de scene_layers.land_kind)
            with open(path("reports", "land_used.csv"), "w", encoding="utf-8") as f:
                f.write("id,subtype,class,kind\n" + "".join(f"{i},{st or ''},{c or ''},{scene_layers.land_kind(st, c) or ''}\n" for i, st, c, _ in scene["land"]))
        if ec.get("scatter_trees", True) and "land" in scene:
            try:                                                       # arbres plausibles (inventés) dans les pelouses : voir src/scatter.py
                half, res = float(ec.get("shore_half_m", 3000.0)), 2.0
                grass = [[o] + list(h) for _i, st, c, gj in scene["land"] if scene_layers.land_kind(st, c) == "grass" for o, h in mesh3d.polygons_from_geojson(gj, lon0, lat0)]
                blocked = [[o] + list(h) for r in rows for o, h in mesh3d.polygons_from_geojson(r[4], lon0, lat0)]
                for _i, cls, gj in scene.get("roads", []):
                    for line in scene_layers.lines_from_geojson(gj, lon0, lat0):
                        blocked += scatter.road_quads(line, scene_layers.ROAD_WIDTH_M.get(cls or "unknown", 5.0) + 2.0)
                blocked += [[o] + list(h) for _i, gj in scene.get("water", []) for o, h in mesh3d.polygons_from_geojson(gj, lon0, lat0)]
                n = int(round(2 * half / res))
                free = scatter.free_mask(grass, blocked, -half, -half, res, n, n)
                pts = scatter.scatter_points(free, -half, -half, res, float(ec.get("scatter_min_dist_m", 9.0)), int(ec.get("scatter_seed", 42)), int(ec.get("scatter_max", 12000)))
                planned = scatter.plan_trees(pts, int(ec.get("scatter_seed", 42)))
                if instanced is None:
                    layer_m.update(scene_layers.build_scattered(meshes, planned))
                else:
                    instanced += [[round(float(t["x"]), 2), round(float(t["y"]), 2), t["kind"], t["height"]] for t in planned]
                    layer_m["scattered_palms"] = sum(t["kind"] == "palm" for t in planned)
                    layer_m["scattered_trees"] = len(planned) - layer_m["scattered_palms"]
                layer_m["scatter_free_m2"] = int(free.sum() * res * res)
            except Exception as e:                                     # noqa: BLE001  (facultatif : la scène reste valide sans ces arbres)
                rec["warnings"].append(f"arbres plausibles non ajoutés : {type(e).__name__}: {str(e)[:120]}")
        if layer_m.get("water_skipped"):
            rec["warnings"].append(f"{layer_m['water_skipped']} polygone(s) d'eau de plus de {scene_layers.MAX_POLY_VERTICES} sommets ignoré(s)")
        if instanced is not None and not args.buildings_only:
            with open(path("exports", f"{cfg['area']}_trees.json"), "w", encoding="utf-8") as f:
                json.dump({"center_lonlat": [lon0, lat0], "trees": instanced}, f)
            layer_m["tree_instances"] = len(instanced)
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
        by_id = {r[0]: r for r in rows}
        marks = scene_layers.landmarks([(i, n, c, h, src, by_id[i][4]) for h, i, n, c, src in tall if i in by_id], lon0, lat0, 20)
        named = [(r[0], r[5], r[1], mesh3d.resolve_height(r[2], dflt, mn, mx)[0], r[3], r[4]) for r in rows if len(r) > 5 and r[5]]
        index = scene_layers.landmarks(named, lon0, lat0, top=len(named))
        with open(path("exports", f"{cfg['area']}_buildings_index.json"), "w", encoding="utf-8") as f:   # tous les bâtiments nommés : find_building.py, drone_scene.py
            json.dump({"center_lonlat": [lon0, lat0], "buildings": index}, f, ensure_ascii=False)
        m["named_buildings_indexed"] = len(index)
        tall_rows = [(r[0], r[5] if len(r) > 5 else "", r[1], mesh3d.resolve_height(r[2], dflt, mn, mx)[0], r[3], r[4]) for r in rows
                     if r[0] not in hidden and mesh3d.resolve_height(r[2], dflt, mn, mx)[0] >= 40.0]
        towers = [{k: v for k, v in t.items() if k != "ring_m"} for t in scene_layers.landmarks(tall_rows, lon0, lat0, top=len(tall_rows))]
        for t in towers:                        # tous les bâtiments de 40 m et plus, nommés ou non : src/fiches.py
            t["photo_id"], t["modele_3d"] = photos.get(t["id"]), t["id"] in skip_ids
        with open(path("exports", f"{cfg['area']}_towers.json"), "w", encoding="utf-8") as f:
            json.dump({"center_lonlat": [lon0, lat0], "buildings": towers}, f, ensure_ascii=False)
        m["towers_listed"] = len(towers)
        with open(path("exports", f"{cfg['area']}_landmarks.json"), "w", encoding="utf-8") as f:     # repères pour blender/drone_scene.py
            json.dump({"center_lonlat": [lon0, lat0], "landmarks": marks}, f, ensure_ascii=False, indent=2)
        if hidden:
            with open(path("reports", "hidden_pruned.csv"), "w", encoding="utf-8") as f:                # qui a été écarté, par qui, de quelle hauteur
                names = {r[0]: r[5] if len(r) > 5 else "" for r in rows}
                hh = {r[0]: mesh3d.resolve_height(r[2], dflt, mn, mx)[0] for r in rows}
                f.write("inner_id,inner_name,inner_height_m,outer_id,outer_height_m,overlap,area_ratio\n" + "".join(
                    f'{a},"{(names.get(a) or "").replace(chr(34), "")}",{hh[a]:.1f},{b_},{hh.get(b_, 0):.1f},{r:.3f},{q or 0:.3f}\n'
                    for a, b_, r, q in pairs if a in hidden))
        rec["metrics"].update(m)
        rec["metrics"].update(layer_m)
        rec["metrics"].update(m_overlap)


if __name__ == "__main__":
    main()
