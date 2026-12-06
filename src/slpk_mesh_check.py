"""Diagnostic de la SLPK DEWA : est-ce un VRAI modèle de bâtiments (murs compris) ou seulement des toits ? Quel millésime ?

    python src\\slpk_mesh_check.py [chemin\\vers\\Dubai_3D.slpk] [--nodes 40]
Échantillonne les nœuds les plus profonds de la zone et mesure la part d'aire de triangles horizontaux (toits), verticaux (murs) et inclinés,
l'étendue verticale des entités, les attributs de sommets (normales, couleurs, UV), les matériaux, et recopie les métadonnées de la couche
(nom, version, horodatage éventuel). Écrit reports/slpk_mesh_check.json : petit, à m'envoyer.
"""
import argparse
import json
import math
import zipfile

from common import bbox, get_logger, load_config, path, step
from gba import lonlat_to_merc
from i3s_geom import mesh_stats, node_overlaps, parse_geometry
from inspect_slpk import find_slpk
from slpk import node_ids, read_json, read_member

log = get_logger("slpk_mesh_check")
META_KEYS = ("name", "id", "version", "layerType", "serviceUpdateTimeStamp", "currentVersion", "capabilities", "copyrightText",
             "description", "fullExtent", "spatialReference", "heightModelInfo")


def sample_nodes(zf, b, n):
    ax0, ay0 = lonlat_to_merc(b["west"], b["south"])
    ax1, ay1 = lonlat_to_merc(b["east"], b["north"])
    center, radius = ((ax0 + ax1) / 2, (ay0 + ay1) / 2), math.hypot(ax1 - ax0, ay1 - ay0) / 2
    cand = []
    for nid in node_ids(zf):
        node = read_json(zf, f"nodes/{nid}/3dNodeIndexDocument.json") or {}
        mbs = node.get("mbs")
        if mbs and node_overlaps(mbs, center, radius) and read_member(zf, f"nodes/{nid}/geometries/0.bin") is not None:
            cand.append((-(0 if nid == "root" else nid.count("-")), nid))
    cand.sort()
    deepest = [nid for d, nid in cand if d == cand[0][0]] if cand else []
    step_ = max(1, len(deepest) // n)
    return deepest[::step_][:n], len(cand), (-cand[0][0] if cand else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slpk", nargs="?")
    ap.add_argument("--nodes", type=int, default=40)
    args = ap.parse_args()
    cfg = load_config()
    with step("slpk_mesh_check") as rec:
        p = find_slpk(cfg, args.slpk)
        with zipfile.ZipFile(p) as zf:
            layer = read_json(zf, "3dSceneLayer.json") or {}
            store = layer.get("store") or {}
            schema = store.get("defaultGeometrySchema") or {}
            nodes, n_cand, depth = sample_nodes(zf, bbox(cfg), args.nodes)
            tot = {"triangles": 0, "area_up": 0.0, "area_wall": 0.0, "area_slanted": 0.0, "entities": 0}
            ext = []
            for nid in nodes:
                st = mesh_stats(parse_geometry(read_member(zf, f"nodes/{nid}/geometries/0.bin"), schema))
                w = st["triangles"]
                tot["triangles"] += w
                tot["entities"] += st["entities"]
                for k in ("area_up", "area_wall", "area_slanted"):
                    tot[k] += st[k] * w                      # pondération par le nombre de triangles (approximation de l'aire)
                ext.append(st["entity_z_extent_median"])
            for k in ("area_up", "area_wall", "area_slanted"):
                tot[k] = round(tot[k] / max(tot["triangles"], 1), 3)
            ext.sort()
            rep = {"slpk": p, "layer_metadata": {k: layer.get(k) for k in META_KEYS if k in layer},
                   "store": {k: store.get(k) for k in ("lodType", "lodModel", "profile", "version", "normalReferenceFrame", "indexCRS", "vertexCRS") if k in store},
                   "vertex_attributes": sorted((schema.get("vertexAttributes") or {}).keys()),
                   "materials": json.loads(json.dumps(layer.get("materialDefinitions") or {}))[:1] if isinstance(layer.get("materialDefinitions"), list)
                   else layer.get("materialDefinitions"), "textures": bool(layer.get("textureSetDefinitions")),
                   "nodes_in_area": n_cand, "deepest_level": depth, "nodes_sampled": len(nodes), "mesh": tot,
                   "entity_z_extent_median_of_medians": round(ext[len(ext) // 2], 1) if ext else None}
        with open(path("reports", "slpk_mesh_check.json"), "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2, default=str)
        rec["metrics"].update({"layer_name": layer.get("name"), "nodes_sampled": len(nodes), **{f"mesh_{k}": v for k, v in tot.items()},
                               "walls_share": tot["area_wall"], "vertex_attributes": rep["vertex_attributes"]})
        log.info("walls_share=%s roofs_share=%s (si walls_share ~ 0 : toits seuls)", tot["area_wall"], tot["area_up"])


if __name__ == "__main__":
    main()
