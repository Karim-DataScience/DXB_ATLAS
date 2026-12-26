"""Relief des toits : acrotère (muret de bord) et édicules techniques, pour que les toits ne soient plus des plaques lisses.

Décor inventé, pas relevé : aucune donnée ouverte ne décrit les toitures. Déterministe (la graine vient de l'emprise).
"""
import math
import random

import mesh3d

MIN_HEIGHT = 8.0          # m : en dessous, invisible depuis le drone
MIN_AREA = 120.0          # m²
PARAPET_H, PARAPET_W = 1.1, 0.35
MAX_RING = 80             # au-delà (courbes très détaillées), pas d'acrotère : trop de triangles
AREA_PER_UNIT, MAX_UNITS = 120.0, 8


def _inside(p, ring):
    x, y, hit = p[0], p[1], False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def _edge_distance(p, ring):
    best = math.inf
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2)) if length2 else 0.0
        best = min(best, math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy))
    return best


def _parapet(ring, z, verts, tris):
    """Muret le long d'un anneau dont l'intérieur du bâtiment est à gauche : face extérieure, dessus, face intérieure."""
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 0.3:
            continue
        nx, ny = -dy / length * PARAPET_W, dx / length * PARAPET_W
        top = z + PARAPET_H
        a, b = (ax, ay), (bx, by)
        c, d = (bx + nx, by + ny), (ax + nx, ay + ny)
        for quad in (((*a, z), (*b, z), (*b, top), (*a, top)),
                     ((*a, top), (*b, top), (*c, top), (*d, top)),
                     ((*c, z), (*d, z), (*d, top), (*c, top))):
            n = len(verts)
            verts.extend(quad)
            tris.extend([(n, n + 1, n + 2), (n, n + 2, n + 3)])


def details(outer, holes, z):
    """(sommets, triangles) du relief de ce toit, ou ([], []) s'il est trop bas ou trop petit."""
    outer = list(outer) if mesh3d.signed_area(outer) > 0 else list(reversed(outer))
    holes = [list(h) if mesh3d.signed_area(h) < 0 else list(reversed(h)) for h in holes]
    area = abs(mesh3d.signed_area(outer))
    verts, tris = [], []
    if z < MIN_HEIGHT or area < MIN_AREA:
        return verts, tris
    for ring in [outer, *holes]:
        if len(ring) <= MAX_RING:
            _parapet(ring, z, verts, tris)
    rng = random.Random(f"{outer[0][0]:.1f} {outer[0][1]:.1f} {z:.1f}")
    xs, ys = [p[0] for p in outer], [p[1] for p in outer]
    wanted, placed = min(int(area / AREA_PER_UNIT), MAX_UNITS), []
    for _ in range(wanted * 6):
        if len(placed) >= wanted:
            break
        w, d = rng.uniform(1.5, 4.0), rng.uniform(1.5, 3.0)
        p = (rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys)))
        room = math.hypot(w, d) / 2 + 0.8
        if not _inside(p, outer) or any(_inside(p, h) for h in holes) or any(_edge_distance(p, r) < room for r in [outer, *holes]):
            continue
        if any(math.dist(p, q) < room + 2.0 for q in placed):
            continue
        placed.append(p)
        box = [(p[0] - w / 2, p[1] - d / 2), (p[0] + w / 2, p[1] - d / 2), (p[0] + w / 2, p[1] + d / 2), (p[0] - w / 2, p[1] + d / 2)]
        v, t, _ok = mesh3d.extrude(box, [], z + rng.uniform(0.8, 2.2), z)
        tris.extend([(i + len(verts), j + len(verts), k + len(verts)) for i, j, k in t])
        verts.extend(v)
    return verts, tris
