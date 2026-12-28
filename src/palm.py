"""Palmier dattier procédural (tronc courbe à écailles, palmes à folioles). Construit une fois, puis instancié dans Blender.

Sommets en mètres, pied à l'origine, z vers le haut. Retourne (sommets, triangles) du tronc, puis du feuillage.
"""
import math
import random


def _trunk(height, lean, verts, tris, sides=9, rings=22):
    for i in range(rings + 1):
        k = i / rings
        r = 0.30 - 0.11 * k + (0.035 if i % 2 else 0.0)            # écailles : un anneau sur deux dépasse
        cx, z = lean * k * k, height * k
        verts.extend((cx + r * math.cos(2 * math.pi * j / sides), r * math.sin(2 * math.pi * j / sides), z) for j in range(sides))
    for i in range(rings):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            tris.extend([(a, b, b + sides), (a, b + sides, a + sides)])


def _frond(top, yaw, rise, length, verts, tris, segments=16):
    dx, dy = math.cos(yaw), math.sin(yaw)
    spine = []
    for i in range(segments + 1):
        k = i / segments
        out = length * (k * math.cos(rise * 0.5))
        z = top[2] + length * (math.sin(rise) * k - 0.75 * k * k)   # monte puis retombe
        spine.append((top[0] + dx * out, top[1] + dy * out, z))
    for i in range(1, segments):
        k = i / segments
        leaf = 0.95 * math.sin(math.pi * min(1.0, k * 0.85 + 0.1))
        p, q = spine[i], spine[i + 1]
        for side in (1.0, -1.0):
            tip = (p[0] - dy * side * leaf + dx * leaf * 0.55, p[1] + dx * side * leaf + dy * leaf * 0.55, p[2] - leaf * 0.35)
            n = len(verts)
            verts.extend([p, q, tip])
            tris.append((n, n + 1, n + 2) if side > 0 else (n + 1, n, n + 2))


def build(height=9.0, seed=0, fronds=22):
    rng = random.Random(seed)
    trunk_v, trunk_t, leaf_v, leaf_t = [], [], [], []
    lean = rng.uniform(-0.5, 0.5)
    _trunk(height, lean, trunk_v, trunk_t)
    top = (lean, 0.0, height)
    for i in range(fronds):
        yaw = i * 2.39996 + rng.uniform(-0.2, 0.2)                 # angle d'or : couronne régulière sans symétrie
        rise = math.radians(-10 + 80 * (i / fronds) + rng.uniform(-8, 8))
        _frond(top, yaw, rise, rng.uniform(3.2, 4.2), leaf_v, leaf_t)
    return (trunk_v, trunk_t), (leaf_v, leaf_t)
