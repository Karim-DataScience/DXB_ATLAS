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


def base_name(name):
    """Nom d'objet ou de matériau Blender sans le suffixe de doublon (`mesh_17.003` -> `mesh_17`)."""
    head, _, tail = str(name).rpartition(".")
    return head if head and tail.isdigit() else str(name)


def parse_cli_pairs(items):
    """Options répétables `Bâtiment=mesh_1,mesh_2` -> {nom du bâtiment: [noms]}. Une option mal formée lève ValueError (pas de correction silencieuse)."""
    out = {}
    for it in items or []:
        building, sep, names = it.partition("=")
        if not sep or not building.strip() or not names.strip():
            raise ValueError(f"attendu « Bâtiment=mesh_1,mesh_2 », reçu : {it!r}")
        out.setdefault(building.strip(), []).extend(base_name(n.strip()) for n in names.split(",") if n.strip())
    return out


def parse_cli_map(items):
    """Options répétables `Bâtiment=cible:source,cible2:source2` -> {bâtiment: {cible: source}}. Mal formée : ValueError."""
    out = {}
    for it in items or []:
        building, sep, pairs = it.partition("=")
        if not sep or not building.strip() or not pairs.strip():
            raise ValueError(f"attendu « Bâtiment=mesh_2:mesh_3 », reçu : {it!r}")
        for pair in pairs.split(","):
            tgt, sep2, src = pair.partition(":")
            if not sep2 or not tgt.strip() or not src.strip():
                raise ValueError(f"attendu « cible:source », reçu : {pair!r}")
            out.setdefault(building.strip(), {})[base_name(tgt.strip())] = base_name(src.strip())
    return out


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
        px = e.get("proxy")
        if px is not None and not (isinstance(px, dict) and px.get("shape", "cylinder") in ("cylinder", "box")
                                   and 0.3 <= px.get("radius_scale", 0.88) <= 1.2 and 0.1 <= px.get("height_ratio", 0.86) <= 1.0):
            errs.append(f"modèle {i} ({e['building']}) : proxy invalide (shape cylinder|box, radius_scale 0.3-1.2, height_ratio 0.1-1)")
            continue
        lists, bad = {}, False
        for key in ("hide", "opaque", "flip"):
            v = e.get(key) or []
            if not (isinstance(v, list) and all(isinstance(x, str) and x for x in v)):
                errs.append(f"modèle {i} ({e['building']}) : `{key}` doit être une liste de noms (ex. [\"mesh_17\"])")
                bad = True
                break
            lists[key] = [base_name(x) for x in v]
        if bad:
            continue
        fit = e.get("fit")
        if fit not in (None, "auto"):
            errs.append(f"modèle {i} ({e['building']}) : `fit` doit être absent ou \"auto\"")
            continue
        mf = e.get("material_from") or {}
        if not (isinstance(mf, dict) and all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in mf.items())):
            errs.append(f"modèle {i} ({e['building']}) : `material_from` doit être {{\"mesh_2\": \"mesh_3\"}} (objet cible : objet source)")
            continue
        out.append({"building": e["building"], "file": e["file"], "rotation_deg": float(e.get("rotation_deg", 0.0)), "height_m": h,
                    "offset_m": [float(off[0]), float(off[1])], "materials": e.get("materials") or {}, "proxy": px,
                    "hide": lists["hide"], "opaque": lists["opaque"], "flip": lists["flip"],
                    "material_from": {base_name(k): base_name(v) for k, v in mf.items()}, "fit": fit})
    return out, errs


def resolve_building(index, name, exact_only=False):
    """Bâtiment de l'index : nom exact (insensible à la casse et aux accents) d'abord, sinon le plus haut qui contient les mots."""
    hits = buildings_index.search(index, name)
    exact = [b for b in hits if buildings_index.normalize(b.get("name")) == buildings_index.normalize(name)]
    return (exact or ([] if exact_only else hits) or [None])[0]      # modèles 3D : exact_only, sinon « 23 Marina » tombe sur « ... (2009-2023) »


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


def split_by_file(manifest, exists):
    """(entrées dont le fichier existe, entrées dont le fichier manque). `exists` : fonction chemin relatif -> bool. Un bâtiment n'est retiré de l'export QUE si son modèle est présent."""
    ok = [e for e in manifest if exists(e["file"])]
    return ok, [e for e in manifest if e not in ok]


def body_radius(points, center, percentile=0.95):
    """Rayon horizontal du corps du modèle (distance au centre, percentile 95 %) mesuré dans la bande médiane de hauteur : balcons compris."""
    zs = [p[2] for p in points]
    zmin, height = min(zs), max(zs) - min(zs)
    lo, hi = zmin + BODY_BAND[0] * height, zmin + BODY_BAND[1] * height
    band = [p for p in points if lo <= p[2] <= hi] or points
    d = sorted(math.hypot(p[0] - center[0], p[1] - center[1]) for p in band)
    return d[min(len(d) - 1, int(percentile * len(d)))]


def cylinder_mesh(center, z0, z1, radius, segments=72):
    """Cylindre fermé (sommets, faces) à normales sortantes : noyau vitré posé à l'intérieur d'un modèle creux (vitres absentes du fichier téléchargé)."""
    cx, cy = center
    ring = [(cx + radius * math.cos(2 * math.pi * i / segments), cy + radius * math.sin(2 * math.pi * i / segments)) for i in range(segments)]
    verts = [(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring]
    faces = [(i, (i + 1) % segments, segments + (i + 1) % segments, segments + i) for i in range(segments)]
    faces.append(tuple(range(segments, 2 * segments)))                                   # toit
    return verts, faces


def box_mesh(center, z0, z1, half_x, half_y):
    """Pavé fermé aligné sur les axes du modèle (sommets, faces) à normales sortantes."""
    cx, cy = center
    xs, ys = (cx - half_x, cx + half_x), (cy - half_y, cy + half_y)
    verts = [(xs[0], ys[0], z0), (xs[1], ys[0], z0), (xs[1], ys[1], z0), (xs[0], ys[1], z0),
             (xs[0], ys[0], z1), (xs[1], ys[0], z1), (xs[1], ys[1], z1), (xs[0], ys[1], z1)]
    return verts, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
