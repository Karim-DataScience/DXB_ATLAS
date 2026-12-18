"""Ajustement de la rotation et du décalage d'un modèle 3D sur l'empreinte du bâtiment (pur : numpy, testé hors Blender).

Pourquoi : `models.json` pose chaque modèle au centre de son bâtiment avec rotation_deg = 0 par défaut. Or la plupart des tours de la Marina sont tournées par rapport
au nord ; un modèle posé sans rotation déborde de son empreinte et paraît « mal placé ». On mesure donc le recouvrement (IoU) entre la silhouette du corps du modèle
(enveloppe convexe de ses sommets entre 40 et 60 % de sa hauteur) et l'empreinte OSM/Overture, pour une rotation donnée, puis on cherche la meilleure rotation et le meilleur décalage.

Convention identique à `models.placement` : rotation_deg > 0 = sens antihoraire vu du dessus, appliquée autour du centre du corps, après la mise à l'échelle.
Limite assumée : une silhouette rectangulaire est identique à 180 degrés (et à 90 pour un carré) : `ties` liste ces rotations équivalentes ; le bon sens (podium, couronne) se choisit à l'œil.
"""
import math

import numpy as np


def band_xy(points, band=(0.4, 0.6)):
    """Sommets (x, y) d'un modèle dont l'altitude est dans la bande de hauteur `band` (comme le centre du corps de `models.body_metrics`) ; bande élargie si trop peu de sommets."""
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in points]
    if not pts:
        return []
    zmin, zmax = min(p[2] for p in pts), max(p[2] for p in pts)
    for lo, hi in (band, (0.2, 0.8), (0.0, 1.0)):
        sel = [(x, y) for x, y, z in pts if zmin + lo * (zmax - zmin) <= z <= zmin + hi * (zmax - zmin)]
        if len(sel) >= 8:
            return sel
    return [(x, y) for x, y, _ in pts]


def polygon_area(poly):
    """Aire (formule du lacet) d'un polygone simple."""
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))) / 2.0


def convex_hull(points):
    """Enveloppe convexe (chaîne monotone d'Andrew), sens antihoraire, sans point répété."""
    pts = sorted(set((round(float(x), 6), round(float(y), 6)) for x, y in points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def polygon_mask(poly, xs, ys):
    """Masque booléen (len(ys), len(xs)) des points de la grille à l'intérieur du polygone (règle pair-impair ; polygone quelconque)."""
    X, Y = np.meshgrid(xs, ys)
    inside = np.zeros(X.shape, bool)
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if y0 == y1:
            continue
        crosses = (y0 > Y) != (y1 > Y)
        xi = x0 + (Y - y0) * (x1 - x0) / (y1 - y0)
        inside ^= crosses & (X < xi)
    return inside


def hull_mask(hull_ccw, xs, ys):
    """Masque d'un polygone CONVEXE antihoraire (plus rapide que polygon_mask : un test de demi-plan par arête)."""
    X, Y = np.meshgrid(xs, ys)
    inside = np.ones(X.shape, bool)
    n = len(hull_ccw)
    for i in range(n):
        x0, y0 = hull_ccw[i]
        x1, y1 = hull_ccw[(i + 1) % n]
        inside &= (x1 - x0) * (Y - y0) - (y1 - y0) * (X - x0) >= -1e-9
    return inside


def iou_polygons(a, b, cell=0.5):
    """Intersection sur union de deux polygones (grille de `cell` mètres)."""
    allp = list(a) + list(b)
    x0, x1 = min(p[0] for p in allp) - cell, max(p[0] for p in allp) + cell
    y0, y1 = min(p[1] for p in allp) - cell, max(p[1] for p in allp) + cell
    xs, ys = np.arange(x0, x1, cell) + cell / 2, np.arange(y0, y1, cell) + cell / 2
    ma, mb = polygon_mask(a, xs, ys), polygon_mask(b, xs, ys)
    union = np.logical_or(ma, mb).sum()
    return float(np.logical_and(ma, mb).sum() / union) if union else 0.0


def _transform(hull, center, scale, rot_deg, target):
    th = math.radians(rot_deg)
    c, s = math.cos(th), math.sin(th)
    return [(target[0] + scale * (c * (x - center[0]) - s * (y - center[1])), target[1] + scale * (s * (x - center[0]) + c * (y - center[1]))) for x, y in hull]


def _angle_gap(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def fit(model_xy, model_center, ring, scale=1.0, target=None, current_rot=0.0, current_offset=(0.0, 0.0), coarse_deg=3.0, cell=1.0, search_m=6.0, tie_tol=0.01):
    """Meilleure rotation et meilleur décalage d'un modèle sur une empreinte.

    model_xy : sommets (x, y) du corps du modèle (repère du modèle) ; model_center : centre du corps (celui que `placement` pose sur `target`) ;
    ring : empreinte [(x, y)] en mètres ; target : point visé (défaut : moyenne des sommets de l'empreinte, comme l'index des bâtiments).
    Retourne {current_iou, best_rot, best_offset, best_iou, ties}. best_offset est le décalage TOTAL (il remplace `offset_m` du manifeste).
    """
    ring = [tuple(p) for p in ring]
    hull = convex_hull(model_xy)
    if len(hull) < 3 or len(ring) < 3:
        return None
    if target is None:
        target = (sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring))
    reach = scale * max(math.hypot(x - model_center[0], y - model_center[1]) for x, y in hull) + search_m + 2 * cell
    xs = np.arange(target[0] - reach, target[0] + reach, cell) + cell / 2
    ys = np.arange(target[1] - reach, target[1] + reach, cell) + cell / 2
    fmask = polygon_mask(ring, xs, ys)
    farea = fmask.sum()
    if farea == 0:
        return None

    def iou(rot, dx=0.0, dy=0.0):
        m = hull_mask(_transform(hull, model_center, scale, rot, (target[0] + dx, target[1] + dy)), xs, ys)
        union = np.logical_or(fmask, m).sum()
        return float(np.logical_and(fmask, m).sum() / union) if union else 0.0

    cur = iou(current_rot, *current_offset)
    coarse = {r: iou(r) for r in np.arange(0.0, 360.0, coarse_deg)}
    top = max(coarse.values())
    groups = []                                         # pics grossiers (à 0,1 d'IoU du meilleur), un représentant par groupe de 10 degrés
    for r, v in sorted(coarse.items(), key=lambda kv: -kv[1]):
        if v >= top - 0.1 and all(_angle_gap(r, g) > 10.0 for g in groups):
            groups.append(r)
    refined = []                                        # (iou, angle) après affinage à 0,5 degré autour de chaque pic
    for g in groups:
        fine = {r: iou(r) for r in np.arange(g - coarse_deg, g + coarse_deg + 0.01, 0.5)}
        r = max(fine, key=fine.get)
        refined.append((fine[r], r % 360.0))
    best = max(v for v, _ in refined)
    ties = sorted(r for v, r in refined if v >= best - tie_tol)          # rotations équivalentes (symétries de la silhouette)
    best_rot = min(ties, key=lambda t: _angle_gap(t, current_rot))      # la plus proche de la rotation actuelle : on change le moins possible
    best = next(v for v, r in refined if r == best_rot)
    best_rot %= 360.0
    best_off = (0.0, 0.0)
    step = max(cell, 1.0)
    for _ in range(2):                                  # recherche de décalage en deux passes (grossière puis fine)
        grid = np.arange(-search_m, search_m + 1e-9, step)
        cands = [(iou(best_rot, best_off[0] + dx, best_off[1] + dy), (best_off[0] + dx, best_off[1] + dy)) for dx in grid for dy in grid]
        v, off = max(cands)
        if v > best:
            best, best_off = v, off
        search_m, step = step, step / 2.0
    area_ratio = scale * scale * polygon_area(hull) / polygon_area(ring) if polygon_area(ring) > 0 else None
    return {"area_ratio": None if area_ratio is None else round(area_ratio, 2), "current_iou": cur, "best_rot": float(best_rot), "best_offset": (round(best_off[0], 2), round(best_off[1], 2)), "best_iou": float(best), "ties": [float(t) for t in ties]}
