"""Carte de distance au rivage de l'eau (pure : numpy ; Pillow seulement pour l'écriture du PNG).

Sert à colorier l'eau comme sur les vidéos de référence : turquoise clair près de la côte, bleu profond au large. Le GLB ne contient que des polygones plats d'eau ;
on cuit donc une petite image (octet = distance au rivage / dmax) que le matériau Blender lit en coordonnées monde (mètres locaux de l'export).

Chaîne : polygones d'eau (anneau extérieur + trous, mètres locaux) -> masque raster (balayage pair-impair) -> distance au « non-eau » par propagation chamfer (8 voisins,
erreur < 8 %) plafonnée à dmax -> image 8 bits. L'orientation écrite est celle de Blender : ligne 0 de l'image = nord.
"""
import json
import math

import numpy as np

SQRT2 = math.sqrt(2.0)


def _raster_polygon(rings, x0, y0, res, w, h):
    """Masque pair-impair d'un polygone (anneaux = extérieur + trous) restreint à sa boîte englobante : (masque, ligne0, colonne0) ou None si hors grille."""
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    c0 = max(int(math.floor((min(xs) - x0) / res)), 0)
    c1 = min(int(math.ceil((max(xs) - x0) / res)) + 1, w)
    r0 = max(int(math.floor((min(ys) - y0) / res)), 0)
    r1 = min(int(math.ceil((max(ys) - y0) / res)) + 1, h)
    if c1 <= c0 or r1 <= r0:
        return None
    hh, ww = r1 - r0, c1 - c0
    flags = np.zeros((hh, ww + 1), np.int32)
    for ring in rings:
        n = len(ring)
        for i in range(n):
            xa, ya = ring[i][0], ring[i][1]
            xb, yb = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
            if ya == yb:
                continue
            lo, hi = (ya, yb) if ya < yb else (yb, ya)
            j0 = max(int(math.ceil((lo - y0) / res - 0.5)), r0)
            j1 = min(int(math.ceil((hi - y0) / res - 0.5)), r1)
            if j1 <= j0:
                continue
            js = np.arange(j0, j1)
            yj = y0 + (js + 0.5) * res
            xi = xa + (yj - ya) * (xb - xa) / (yb - ya)
            cols = np.clip(np.ceil((xi - x0) / res - 0.5).astype(int) - c0, 0, ww)
            np.add.at(flags, (js - r0, cols), 1)
    inside = (np.cumsum(flags[:, :ww], axis=1) % 2).astype(bool)
    return inside, r0, c0


def rasterize(polygons, x0, y0, res, w, h):
    """Union des polygones sur une grille (h, w) dont le pixel (j, i) a son centre en (x0 + (i + 0.5) res, y0 + (j + 0.5) res). polygons : [[anneau_ext, trou, ...], ...]."""
    mask = np.zeros((h, w), bool)
    for rings in polygons:
        rings = [r for r in rings if len(r) >= 3]
        if not rings:
            continue
        out = _raster_polygon(rings, x0, y0, res, w, h)
        if out is None:
            continue
        inside, r0, c0 = out
        mask[r0:r0 + inside.shape[0], c0:c0 + inside.shape[1]] |= inside
    return mask


def distance_to_land(water, res, dmax):
    """Distance (m) de chaque pixel d'eau au pixel non-eau le plus proche, plafonnée à `dmax` ; 0 sur la terre. Les bords de la grille ne comptent pas comme de la terre."""
    cap = dmax / res
    far = np.float32(cap + 2.0)
    d = np.where(water, far, np.float32(0.0)).astype(np.float32)
    steps = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, SQRT2), (1, -1, SQRT2), (-1, 1, SQRT2), (-1, -1, SQRT2))
    for _ in range(int(math.ceil(cap)) + 2):
        p = np.pad(d, 1, mode="constant", constant_values=far)
        h, w = d.shape
        best = d
        for dy, dx, c in steps:
            best = np.minimum(best, p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] + np.float32(c))
        if np.array_equal(best, d):
            break
        d = best
    return np.minimum(d, np.float32(cap)) * np.float32(res)


def shore_map(water_polygons, half_m=3000.0, res_m=4.0, dmax_m=250.0, center=(0.0, 0.0)):
    """(tableau uint8 (h, w) ligne 0 = sud, métadonnées). Valeur = distance au rivage / dmax * 255 (0 sur la terre, 255 au large)."""
    w = h = int(round(2 * half_m / res_m))
    x0, y0 = center[0] - half_m, center[1] - half_m
    water = rasterize(water_polygons, x0, y0, res_m, w, h)
    d = distance_to_land(water, res_m, dmax_m)
    arr = np.where(water, np.clip(d / dmax_m, 0.0, 1.0) * 255.0 + 0.5, 0.0).astype(np.uint8)
    return arr, {"x0": x0, "y0": y0, "res_m": res_m, "w": w, "h": h, "dmax_m": dmax_m, "water_share": round(float(water.mean()), 4)}


def save(arr, meta, png_path, json_path):
    """PNG (ligne 0 = nord, comme l'attend la texture Blender : v = (y - y0) / (h res)) + JSON de métadonnées."""
    from PIL import Image
    Image.fromarray(np.flipud(arr), mode="L").save(png_path)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({**meta, "png": png_path.replace("\\", "/").split("/")[-1]}, f)


def load_meta(json_path):
    try:
        with open(json_path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
