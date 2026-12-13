"""Modèles 3D externes (GLB) qui remplacent la boîte LoD1 d'un bâtiment repère : manifeste, choix d'échelle, placement. Fonctions pures, testées hors ligne.

Manifeste `assets/models/models.json` :
  {"models": [{"building": "Princess Tower", "file": "princess_tower/model.glb", "rotation_deg": 0, "height_m": null, "offset_m": [0, 0],
               "materials": {"princess-cladding": {"color": [0.1, 0.16, 0.22], "metallic": 0.3, "roughness": 0.12}}}]}
`building` : nom dans l'index des bâtiments (exports/<zone>_buildings_index.json) ; `height_m` : hauteur voulue (null = celle de l'index) ; `"native"` garde la taille du modèle.
"""
import json
import math

import buildings_index

SCALE_TOLERANCE = 0.02          # sous 2 % d'écart entre la hauteur du modèle et la cible : pas de mise à l'échelle
BODY_BAND = (0.4, 0.6)          # le centre du corps du bâtiment se mesure entre 40 % et 60 % de sa hauteur (hors podium, palmiers, flèche)


def load_manifest(text):
    """Texte JSON -> (liste d'entrées valides, [erreurs]). Une entrée sans `building` ou `file` est refusée, jamais corrigée en silence."""
    try:
        data = json.loads(text)
    except ValueError as e:
        return [], [f"JSON illisible : {e}"]
    out, errs = [], []
    for i, e in enumerate(data.get("models", []) if isinstance(data, dict) else [], start=1):
        if not isinstance(e, dict) or not e.get("building") or not e.get("file"):
            errs.append(f"modèle {i} : `building` et `file` sont obligatoires")
            continue
        h = e.get("height_m")
        if h is not None and h != "native" and not (isinstance(h, (int, float)) and 1.0 <= h <= 1000.0):
            errs.append(f"modèle {i} ({e['building']}) : height_m doit être null, \"native\" ou 1-1000")
            continue
        off = e.get("offset_m") or [0.0, 0.0]
        if not (isinstance(off, list) and len(off) == 2 and all(isinstance(v, (int, float)) for v in off)):
            errs.append(f"modèle {i} ({e['building']}) : offset_m doit être [dx, dy]")
            continue
        out.append({"building": e["building"], "file": e["file"], "rotation_deg": float(e.get("rotation_deg", 0.0)), "height_m": h,
                    "offset_m": [float(off[0]), float(off[1])], "materials": e.get("materials") or {}})
    return out, errs


def resolve_building(index, name):
    """Bâtiment de l'index : nom exact (insensible à la casse et aux accents) d'abord, sinon le plus haut qui contient les mots."""
    hits = buildings_index.search(index, name)
    exact = [b for b in hits if buildings_index.normalize(b.get("name")) == buildings_index.normalize(name)]
    return (exact or hits or [None])[0]


def replaced_ids(rows, manifest):
    """Identifiants des bâtiments dont la boîte est remplacée par un modèle (nom exact). rows : (id, classe, hauteur, source, GeoJSON, nom)."""
    wanted = {buildings_index.normalize(e["building"]) for e in manifest}
    by_name = {}
    for r in rows:
        if len(r) > 5 and r[5] and buildings_index.normalize(r[5]) in wanted:
            by_name.setdefault(buildings_index.normalize(r[5]), []).append((r[2] or 0.0, r[0]))
    return {max(v)[1] for v in by_name.values()}                  # plusieurs bâtiments de même nom : le plus haut (celui que l'index retient)


def body_metrics(points):
    """points : [(x, y, z)] du modèle. Retourne (centre (cx, cy) du corps, z minimum, hauteur)."""
    zs = [p[2] for p in points]
    zmin, zmax = min(zs), max(zs)
    height = zmax - zmin
    lo, hi = zmin + BODY_BAND[0] * height, zmin + BODY_BAND[1] * height
    band = [p for p in points if lo <= p[2] <= hi] or points
    xs, ys = [p[0] for p in band], [p[1] for p in band]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), zmin, height


def choose_scale(native_h, target_h):
    """Échelle uniforme : 1 si la hauteur est déjà à moins de 2 % de la cible, sinon cible / native."""
    if not native_h or native_h <= 0 or not target_h or target_h <= 0:
        return 1.0
    return 1.0 if abs(native_h - target_h) / target_h <= SCALE_TOLERANCE else target_h / native_h


def placement(center_xy, zmin, target_xy, scale, rotation_deg, offset=(0.0, 0.0), ground_z=0.0):
    """Position/échelle/rotation de l'objet parent pour que le centre du corps tombe sur `target_xy` et le pied du modèle sur `ground_z`."""
    th = math.radians(rotation_deg)
    c, s = math.cos(th), math.sin(th)
    rx = scale * (c * center_xy[0] - s * center_xy[1])
    ry = scale * (s * center_xy[0] + c * center_xy[1])
    return {"location": (target_xy[0] + offset[0] - rx, target_xy[1] + offset[1] - ry, ground_z - scale * zmin), "scale": scale, "rotation_z": th}
