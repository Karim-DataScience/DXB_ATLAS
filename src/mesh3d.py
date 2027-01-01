"""Maquettes 3D LoD1 (emprise extrudée jusqu'à la hauteur) : fonctions pures, testées hors ligne, numpy seul.

Chaîne : GeoJSON (lon/lat) -> mètres locaux (projection équirectangulaire autour d'un centre) -> triangulation du toit
(découpage en oreilles, trous reliés par un pont) -> murs -> maillages groupés par clé (classe ou source de hauteur) -> GLB / OBJ.

Convention des fichiers : Y vers le haut (x est, y haut, z = -nord), comme glTF ; Blender l'importe donc en Z vers le haut sans réglage.
Pas de plancher (invisible d'en haut) ; sans terrain : sol plat à z = 0.
"""
import json
import math
import struct

import numpy as np

import fiches

EARTH_R = 6378137.0

CLASS_COLORS = {
    "tour": (0.85, 0.25, 0.25), "immeuble_residentiel": (0.95, 0.60, 0.20), "immeuble_indetermine": (0.90, 0.75, 0.45),
    "residentiel_indetermine": (0.85, 0.70, 0.55), "villa_maison": (0.30, 0.65, 0.35), "commercial_public": (0.25, 0.45, 0.85),
    "industriel": (0.50, 0.50, 0.55), "religieux": (0.70, 0.40, 0.80), "chantier": (0.95, 0.85, 0.20),
    "annexe": (0.65, 0.65, 0.65), "autre": (0.75, 0.75, 0.75), "inconnu": (0.80, 0.80, 0.80),
}
SOURCE_COLORS = {"osm_overture": (0.25, 0.45, 0.85), "dewa": (0.30, 0.70, 0.35), "gba": (0.95, 0.60, 0.20), "wikidata": (0.65, 0.35, 0.80), "manual": (0.95, 0.85, 0.15), "fiche": (0.10, 0.80, 0.80), "parties": (0.55, 0.30, 0.80), "socle": (0.60, 0.45, 0.20), "defaut": (0.85, 0.25, 0.25)}


# ---------------------------------------------------------------- projection
def to_local(lon, lat, lon0, lat0):
    """(lon, lat) en degrés -> (x est, y nord) en mètres autour de (lon0, lat0) : exact à ~0,1 % sur quelques km."""
    x = math.radians(lon - lon0) * EARTH_R * math.cos(math.radians(lat0))
    y = math.radians(lat - lat0) * EARTH_R
    return x, y


def polygons_from_geojson(geom, lon0, lat0):
    """GeoJSON Polygon / MultiPolygon -> liste de (anneau extérieur, [trous]) en mètres locaux, anneaux ouverts (sans point répété)."""
    if isinstance(geom, str):
        geom = json.loads(geom)
    if not geom:
        return []
    if geom.get("type") == "GeometryCollection":                      # ST_Intersection peut renvoyer un polygone + des lignes de contact
        return [p for g in geom.get("geometries", []) for p in polygons_from_geojson(g, lon0, lat0)]
    kind, coords = geom.get("type"), geom.get("coordinates")
    polys = [coords] if kind == "Polygon" else coords if kind == "MultiPolygon" else []
    out = []
    for rings in polys:
        loc = [_clean([to_local(p[0], p[1], lon0, lat0) for p in r]) for r in rings]
        loc = [r for r in loc if len(r) >= 3 and abs(signed_area(r)) > 1e-6]
        if loc:
            out.append((loc[0], loc[1:]))
    return out


# ---------------------------------------------------------------- géométrie 2D
def _clean(ring):
    """Enlève le point de fermeture et les doublons consécutifs."""
    out = []
    for p in ring:
        if not out or abs(p[0] - out[-1][0]) > 1e-9 or abs(p[1] - out[-1][1]) > 1e-9:
            out.append((float(p[0]), float(p[1])))
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) <= 1e-9 and abs(out[0][1] - out[-1][1]) <= 1e-9:
        out.pop()
    return out


def signed_area(ring):
    """Aire signée (positive si l'anneau est dans le sens antihoraire)."""
    s = 0.0
    for i in range(len(ring)):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % len(ring)]
        s += x0 * y1 - x1 * y0
    return s / 2.0


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _in_triangle(p, a, b, c):
    d1, d2, d3 = _cross(a, b, p), _cross(b, c, p), _cross(c, a, p)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def _seg_cross(p1, p2, p3, p4):
    """Intersection PROPRE (à l'intérieur des deux segments) ; les extrémités communes ne comptent pas."""
    d1, d2 = _cross(p3, p4, p1), _cross(p3, p4, p2)
    d3, d4 = _cross(p1, p2, p3), _cross(p1, p2, p4)
    return ((d1 > 1e-12 and d2 < -1e-12) or (d1 < -1e-12 and d2 > 1e-12)) and ((d3 > 1e-12 and d4 < -1e-12) or (d3 < -1e-12 and d4 > 1e-12))


def _point_in_ring(p, ring):
    inside, n = False, len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            inside = not inside
    return inside


def _bridge(outer, hole, all_rings):
    """Indices (i dans outer, j dans hole) du plus court segment qui ne coupe aucun anneau et passe à l'intérieur de l'emprise."""
    cands = sorted(((math.hypot(outer[i][0] - hole[j][0], outer[i][1] - hole[j][1]), i, j)
                    for i in range(len(outer)) for j in range(len(hole))))
    for _, i, j in cands:
        a, b = outer[i], hole[j]
        if any(_seg_cross(a, b, r[k], r[(k + 1) % len(r)]) for r in all_rings for k in range(len(r))):
            continue
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if _point_in_ring(mid, outer) and not _point_in_ring(mid, hole):
            return i, j
    return None


def triangulate(outer, holes=()):
    """Triangulation d'un polygone avec trous. Retourne (sommets [(x, y)], triangles [(i, j, k)] antihoraires, ok).

    Les trous sont reliés à l'extérieur par un pont (sommets dupliqués), puis découpage en oreilles. Si un trou ne peut pas être relié ou
    qu'aucune oreille n'est trouvée (polygone dégénéré / auto-intersecté), ok = False et le résultat est partiel.
    """
    outer = list(outer) if signed_area(outer) > 0 else list(reversed(outer))
    hs = sorted(((list(h) if signed_area(h) < 0 else list(reversed(h))) for h in holes), key=lambda h: -max(p[0] for p in h))
    ok = True
    poly = outer
    rings = [outer] + hs
    for h in hs:
        br = _bridge(poly, h, rings)
        if br is None:
            ok = False
            continue
        i, j = br
        poly = poly[:i + 1] + h[j:] + h[:j + 1] + [poly[i]] + poly[i + 1:]
    idx = list(range(len(poly)))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10 * len(poly) + 10:
        guard += 1
        clipped = False
        n = len(idx)
        for k in range(n):
            ia, ib, ic = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = poly[ia], poly[ib], poly[ic]
            if _cross(a, b, c) <= 1e-12:
                continue
            if any(_in_triangle(poly[m], a, b, c) and poly[m] not in (a, b, c) for m in idx if m not in (ia, ib, ic)):
                continue
            tris.append((ia, ib, ic))
            del idx[k]
            clipped = True
            break
        if not clipped:
            # sommet colinéaire ou dupliqué : on le retire sans triangle ; sinon échec
            for k in range(len(idx)):
                ia, ib, ic = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
                if abs(_cross(poly[ia], poly[ib], poly[ic])) <= 1e-12:
                    del idx[k]
                    clipped = True
                    break
        if not clipped:
            ok = False
            break
    if len(idx) == 3 and _cross(poly[idx[0]], poly[idx[1]], poly[idx[2]]) > 1e-12:
        tris.append(tuple(idx))
    return poly, tris, ok


# ---------------------------------------------------------------- élagage des emprises cachées
def hidden_inner(pairs, heights, min_overlap=0.99, tol=0.5):
    """Identifiants à ne pas dessiner : emprise (quasi) entièrement contenue dans une plus grande, ET pas plus haute (à `tol` m près).

    Elle est alors entièrement à l'intérieur du volume de la grande : invisible, sauf toits et murs confondus qui scintillent (z-fighting).
    Une emprise contenue mais plus haute (tour sur un podium) est conservée. `pairs` : (petite, grande, recouvrement, rapport d'aires) ;
    `heights` : {id: hauteur utilisée}. Les données ne sont pas modifiées : élagage de rendu seulement.
    """
    hide = set()
    for inner, outer, ratio, _area_ratio in pairs:
        if ratio is not None and ratio >= min_overlap and inner in heights and outer in heights and heights[inner] <= heights[outer] + tol:
            hide.add(inner)
    return hide


# ---------------------------------------------------------------- extrusion
class Mesh:
    """Sommets partagés (liste plate x, y, z) et triangles (indices), avec z vers le haut ; la conversion Y-haut se fait à l'écriture."""

    def __init__(self):
        self.v, self.t = [], []

    def add(self, verts, tris):
        base = len(self.v) // 3
        for x, y, z in verts:
            self.v.extend((x, y, z))
        self.t.extend((base + a, base + b, base + c) for a, b, c in tris)

    @property
    def n_tris(self):
        return len(self.t)


def extrude(outer, holes, height, z0=0.0):
    """Prisme sans plancher : toit à z = height (triangulé) + murs verticaux de z = z0 à z = height. Retourne (sommets 3D, triangles, ok)."""
    poly, tris, ok = triangulate(outer, holes)
    verts = [(x, y, height) for x, y in poly]
    out = list(tris)
    o = list(outer) if signed_area(outer) > 0 else list(reversed(outer))
    rings = [o] + [list(h) if signed_area(h) < 0 else list(reversed(h)) for h in holes]
    for r in rings:                                   # extérieur antihoraire, trous horaires : normales des murs vers l'extérieur
        for k in range(len(r)):
            a, b = r[k], r[(k + 1) % len(r)]
            base = len(verts)
            verts.extend([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], height), (a[0], a[1], height)])
            out.extend([(base, base + 1, base + 2), (base, base + 2, base + 3)])
    return verts, out, ok


def resolve_height(h, default=6.0, min_h=3.0, max_h=600.0):
    """(hauteur utilisée, True si la valeur par défaut a servi). Une hauteur absente ou <= 0 prend `default`."""
    if h is None or not isinstance(h, (int, float)) or math.isnan(h) or h <= 0:
        return float(default), True
    return float(min(max(h, min_h), max_h)), False


def color_key(cls, source, default_used, mode):
    if mode == "source":
        return "defaut" if default_used else (source if source in SOURCE_COLORS else "defaut")
    return cls if cls in CLASS_COLORS else "inconnu"


LAYER_COLORS = {"ground": (0.80, 0.73, 0.58), "water": (0.10, 0.36, 0.56), "road": (0.17, 0.17, 0.18), "path": (0.58, 0.55, 0.50), "marking": (0.92, 0.92, 0.88),
                "tree": (0.20, 0.50, 0.22), "trunk": (0.33, 0.24, 0.16), "fleche": (0.62, 0.65, 0.68), "toiture": (0.50, 0.48, 0.44), "contexte": (0.78, 0.75, 0.70),
                "beach": (0.86, 0.78, 0.60), "plaza": (0.66, 0.64, 0.60), "grass": (0.30, 0.48, 0.22), "urban": (0.55, 0.54, 0.52)}


def key_color(key, mode):
    if key.startswith("relief~"):
        return tuple((int(key[i:i + 2], 16) / 255) ** 2.2 for i in (7, 9, 11))
    if key.startswith("photo~"):
        return (0.45, 0.45, 0.45)                    # la photo est appliquée par Blender
    if key.startswith(fiches.PREFIX):
        return fiches.style_of_key(key)["base"]
    if key in LAYER_COLORS:                              # sol, eau, routes, arbres : mêmes couleurs quel que soit le mode des bâtiments
        return LAYER_COLORS[key]
    return (SOURCE_COLORS if mode == "source" else CLASS_COLORS).get(key, (0.8, 0.8, 0.8))


# ---------------------------------------------------------------- écriture
def _yup(v):
    a = np.asarray(v, dtype=np.float64).reshape(-1, 3)
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], axis=1)


def write_glb(path, meshes, mode="class", generator="dxb-atlas"):
    """GLB (glTF binaire) : un maillage et un matériau par clé, normales à plat. `meshes` : {clé: Mesh}. Retourne les octets écrits."""
    keys = [k for k in sorted(meshes) if meshes[k].n_tris]
    bin_parts, views, accs, mats, nodes, gmeshes = [], [], [], [], [], []
    off = 0
    for mi, key in enumerate(keys):
        m = meshes[key]
        p = _yup(m.v)
        tri = np.asarray(m.t, dtype=np.int64)
        tp = p[tri.reshape(-1)].reshape(-1, 3, 3)                     # sommets non partagés -> normales à plat
        nrm = np.cross(tp[:, 1] - tp[:, 0], tp[:, 2] - tp[:, 0])
        ln = np.linalg.norm(nrm, axis=1, keepdims=True)
        nrm = np.divide(nrm, ln, out=np.zeros_like(nrm), where=ln > 1e-12)
        pos = tp.reshape(-1, 3).astype("<f4")
        nor = np.repeat(nrm, 3, axis=0).astype("<f4")
        idx = np.arange(len(pos), dtype="<u4")
        ids = []
        for arr, target in ((pos, 34962), (nor, 34962), (idx, 34963)):
            raw = arr.tobytes()
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": target})
            bin_parts.append(raw)
            off += len(raw)
            ids.append(len(views) - 1)
        base = len(accs)
        accs.append({"bufferView": ids[0], "componentType": 5126, "count": len(pos), "type": "VEC3",
                     "min": pos.min(axis=0).tolist(), "max": pos.max(axis=0).tolist()})
        accs.append({"bufferView": ids[1], "componentType": 5126, "count": len(nor), "type": "VEC3"})
        accs.append({"bufferView": ids[2], "componentType": 5125, "count": len(idx), "type": "SCALAR"})
        r, g, b = key_color(key, mode)
        mats.append({"name": key, "doubleSided": True,
                     "pbrMetallicRoughness": {"baseColorFactor": [r, g, b, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.9}})
        gmeshes.append({"name": key, "primitives": [{"attributes": {"POSITION": base, "NORMAL": base + 1}, "indices": base + 2,
                                                     "material": mi, "mode": 4}]})
        nodes.append({"name": key, "mesh": mi})
    doc = {"asset": {"version": "2.0", "generator": generator}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
           "nodes": nodes, "meshes": gmeshes, "materials": mats, "accessors": accs, "bufferViews": views,
           "buffers": [{"byteLength": off}]}
    js = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    blob = b"".join(bin_parts)
    blob += b"\0" * (-len(blob) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + blob)
    return total


def write_obj(path_obj, path_mtl, meshes, mode="class"):
    """OBJ + MTL (un groupe et un matériau par clé), même orientation que le GLB (Y vers le haut)."""
    keys = [k for k in sorted(meshes) if meshes[k].n_tris]
    mtl_name = path_mtl.replace("\\", "/").rsplit("/", 1)[-1]
    with open(path_mtl, "w", encoding="utf-8") as f:
        for k in keys:
            r, g, b = key_color(k, mode)
            f.write(f"newmtl {k}\nKd {r:.3f} {g:.3f} {b:.3f}\nKa 0 0 0\nKs 0 0 0\nd 1\n\n")
    base = 1
    with open(path_obj, "w", encoding="utf-8") as f:
        f.write(f"# dxb-atlas LoD1 ; Y vers le haut ; unités : mètres\nmtllib {mtl_name}\n")
        for k in keys:
            m = meshes[k]
            p = _yup(m.v)
            f.write(f"g {k}\nusemtl {k}\n")
            f.writelines(f"v {x:.3f} {y:.3f} {z:.3f}\n" for x, y, z in p)
            f.writelines(f"f {a + base} {b + base} {c + base}\n" for a, b, c in m.t)
            base += len(p)


def read_glb_header(path):
    """Relecture minimale pour contrôle : (json, longueur du bloc binaire). Lève ValueError si le fichier est incohérent."""
    with open(path, "rb") as f:
        raw = f.read()
    magic, ver, total = struct.unpack("<III", raw[:12])
    if magic != 0x46546C67 or ver != 2 or total != len(raw):
        raise ValueError("en-tête GLB invalide")
    jl, jt = struct.unpack("<II", raw[12:20])
    doc = json.loads(raw[20:20 + jl].decode("utf-8"))
    bl, bt = struct.unpack("<II", raw[20 + jl:28 + jl])
    if jt != 0x4E4F534A or bt != 0x004E4942 or 28 + jl + bl != len(raw) or doc["buffers"][0]["byteLength"] > bl:
        raise ValueError("blocs GLB invalides")
    return doc, bl
