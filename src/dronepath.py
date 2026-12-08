"""Trajectoires de drone (maths pures, sans Blender) : descente en spirale autour d'une tour, de la cime au sol.

Repère : mètres locaux est / nord / haut, centrés sur la zone (celui de Blender après import du GLB). Utilisé par blender/drone_scene.py,
testé hors Blender.
"""
import math


def spiral_descent(cx, cy, z_top, z_bottom, radius_top, radius_bottom=None, turns=1.5, n=120, start_deg=0.0, ease=True):
    """Points (x, y, z) d'une spirale qui descend de z_top à z_bottom en tournant de `turns` tours autour de (cx, cy).

    `ease` : départ et arrivée adoucis (progression en cosinus) ; rayon interpolé de radius_top à radius_bottom (par défaut identique)."""
    radius_bottom = radius_top if radius_bottom is None else radius_bottom
    pts = []
    for i in range(n):
        t = i / (n - 1) if n > 1 else 0.0
        u = (1 - math.cos(math.pi * t)) / 2 if ease else t
        ang = math.radians(start_deg) + 2 * math.pi * turns * u
        r = radius_top + (radius_bottom - radius_top) * u
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang), z_top + (z_bottom - z_top) * u))
    return pts


def look_target(cam, cx, cy, z_top, z_bottom, drop=12.0):
    """Point visé à chaque instant : sur l'axe de la tour, légèrement sous la caméra (regard un peu plongeant), jamais sous le sol."""
    return (cx, cy, max(min(cam[2] - drop, z_top), z_bottom))


def frames(duration_s, fps=30):
    return max(2, int(round(duration_s * fps)))


def path_length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
