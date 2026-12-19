"""Circulation animée : plan des voitures le long des routes et position à l'instant t (pur : testé hors Blender).

Les routes d'Overture/OSM ne donnent ni trafic réel ni sens de circulation détaillé : on fait rouler des voitures PLAUSIBLES (décor), dans les deux sens, à droite (circulation à droite aux Émirats),
à vitesse constante, en boucle sur chaque tronçon. Tirage déterministe (graine fixe). Ne représente pas le trafic réel d'un lieu ni d'une heure.
"""
import math

import numpy as np

LANE_OFFSET_M = 1.9                      # écart de l'axe de la route au centre de la voie de droite
CAR_COLORS = ((0.92, 0.92, 0.92), (0.75, 0.76, 0.78), (0.05, 0.05, 0.06), (0.55, 0.06, 0.06), (0.08, 0.15, 0.45), (0.70, 0.60, 0.40))   # blanc, argent, noir, rouge, bleu, beige


def _cum(pts):
    c = [0.0]
    for a, b in zip(pts, pts[1:]):
        c.append(c[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return c


def lanes_from_lines(lines, min_len=60.0):
    """Une voie par sens : [{pts, cum, length}] ; le sens retour est la polyligne inversée (la voie de droite y est donc de l'autre côté)."""
    out = []
    for line in lines:
        pts = [tuple(p) for p in line]
        if len(pts) < 2:
            continue
        cum = _cum(pts)
        if cum[-1] < min_len:
            continue
        out.append({"pts": pts, "cum": cum, "length": cum[-1]})
        rp = pts[::-1]
        out.append({"pts": rp, "cum": _cum(rp), "length": cum[-1]})
    return out


def point_along(lane, s, offset=LANE_OFFSET_M):
    """(x, y, cap en radians depuis l'est, antihoraire) à l'abscisse curviligne s (bouclée) de la voie, décalé de `offset` m à DROITE du sens de marche."""
    L = lane["length"]
    s = s % L
    cum, pts = lane["cum"], lane["pts"]
    lo, hi = 0, len(cum) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cum[mid] <= s:
            lo = mid
        else:
            hi = mid
    (x0, y0), (x1, y1) = pts[lo], pts[lo + 1]
    seg = cum[lo + 1] - cum[lo]
    t = 0.0 if seg < 1e-9 else (s - cum[lo]) / seg
    dx, dy = (x1 - x0), (y1 - y0)
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    return x0 + t * dx + uy * offset, y0 + t * dy - ux * offset, math.atan2(uy, ux)


def plan_cars(lanes, per_km=14.0, speed_range=(7.0, 14.0), max_cars=600, seed=42):
    """Voitures : [{lane, s0, speed, color}] ; ~ `per_km` voitures par km et par sens, plafonnées à `max_cars` (sous-échantillon déterministe)."""
    rng = np.random.default_rng(seed)
    cars = []
    for i, lane in enumerate(lanes):
        n = int(round(per_km * lane["length"] / 1000.0))
        if n == 0 and rng.random() < per_km * lane["length"] / 1000.0:
            n = 1
        for _ in range(n):
            cars.append({"lane": i, "s0": float(rng.uniform(0, lane["length"])), "speed": float(rng.uniform(*speed_range)), "color": int(rng.integers(0, len(CAR_COLORS)))})
    if len(cars) > max_cars:
        keep = np.sort(rng.choice(len(cars), size=max_cars, replace=False))
        cars = [cars[i] for i in keep]
    return cars


def car_state(car, lanes, t):
    """(x, y, cap) de la voiture à l'instant t (secondes)."""
    return point_along(lanes[car["lane"]], car["s0"] + car["speed"] * t)
