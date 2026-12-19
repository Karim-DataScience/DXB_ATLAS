"""Semis d'arbres dans les pelouses (pur : numpy ; testé hors base et hors Blender).

Les vidéos de référence montrent une végétation dense (palmiers, parcs) que les 518 arbres OSM ne rendent pas. On ajoute donc des arbres PLAUSIBLES dans les polygones d'herbe
d'Overture, hors bâtiments, routes et eau, avec une distance minimale entre arbres et un tirage déterministe (graine fixe : même résultat à chaque export).
Ce sont des arbres inventés, pas des données : ils ne doivent pas être lus comme la végétation réelle d'un bien précis (voir docs/SOURCES.md).
"""
import math

import numpy as np

import water_depth


def road_quads(lines, width):
    """Rectangles (un par segment) d'une polyligne de largeur `width` : liste de polygones [[(x, y) x 4]] pour masquer les routes."""
    quads = []
    for (x0, y0), (x1, y1) in zip(lines, lines[1:]):
        dx, dy = x1 - x0, y1 - y0
        n = math.hypot(dx, dy)
        if n < 1e-6:
            continue
        ox, oy = -dy / n * width / 2, dx / n * width / 2
        quads.append([[(x0 + ox, y0 + oy), (x1 + ox, y1 + oy), (x1 - ox, y1 - oy), (x0 - ox, y0 - oy)]])
    return quads


def free_mask(candidates, blocked, x0, y0, res, w, h):
    """Cellules candidates (herbe) et non bloquées (bâtiments, routes, eau)."""
    cand = water_depth.rasterize(candidates, x0, y0, res, w, h)
    if not cand.any():
        return cand
    return cand & ~water_depth.rasterize(blocked, x0, y0, res, w, h)


def scatter_points(free, x0, y0, res, min_dist, seed=42, max_points=12000, tries_per_point=8):
    """Points (x, y) dans les cellules libres, espacés d'au moins `min_dist` m : tirage aléatoire sans remise (graine fixe) avec grille d'accélération. Déterministe."""
    js, is_ = np.nonzero(free)
    if len(js) == 0:
        return []
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(js))[: max(1, max_points * tries_per_point)]
    jit = rng.random((len(order), 2)) - 0.5
    cell = min_dist
    grid, pts = {}, []
    for k, idx in enumerate(order):
        x = x0 + (is_[idx] + 0.5 + jit[k, 0]) * res
        y = y0 + (js[idx] + 0.5 + jit[k, 1]) * res
        gx, gy = int(x // cell), int(y // cell)
        ok = True
        for ax in (gx - 1, gx, gx + 1):
            for ay in (gy - 1, gy, gy + 1):
                for px, py in grid.get((ax, ay), ()):
                    if (px - x) ** 2 + (py - y) ** 2 < min_dist * min_dist:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            grid.setdefault((gx, gy), []).append((x, y))
            pts.append((float(x), float(y)))
            if len(pts) >= max_points:
                break
    return pts


def plan_trees(points, seed=42, palm_share=0.7):
    """Un type et une taille par point : [{x, y, kind ('palm' | 'tree'), height, radius, yaw}]. Palmiers 7-12 m, arbres 5-9 m ; déterministe."""
    rng = np.random.default_rng(seed + 1)
    out = []
    for x, y in points:
        palm = bool(rng.random() < palm_share)
        h = float(rng.uniform(7.0, 12.0) if palm else rng.uniform(5.0, 9.0))
        out.append({"x": x, "y": y, "kind": "palm" if palm else "tree", "height": round(h, 1), "radius": round(h * 0.3, 1), "yaw": float(rng.uniform(0, 2 * math.pi))})
    return out
