"""Trajectoires de drone (maths pures, sans Blender) : descente en spirale autour d'une tour, de la cime au sol.

Repère : mètres locaux est / nord / haut, centrés sur la zone (celui de Blender après import du GLB). Utilisé par blender/drone_scene.py,
testé hors Blender.
"""
import math
import re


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


# ---------------------------------------------------------------- travelling : vol le long de points de passage (spline), regard vers l'avant

_COORD = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def parse_waypoints(text):
    """« Marina 101@120 ; 430,684@60 ; Princess Tower[0,-120]@40 » -> [(point, altitude ou None)]. `@alt` en mètres ; « est,nord » en mètres locaux ; `Nom[dx,dy]` = centre du bâtiment
    décalé de dx m vers l'est et dy m vers le nord (passer à côté d'une tour plutôt qu'au travers). point : nom, (est, nord) ou (nom, dx, dy)."""
    out = []
    for tok in (t.strip() for t in text.split(";")):
        if not tok:
            continue
        alt = None
        if "@" in tok:
            tok, a = tok.rsplit("@", 1)
            try:
                alt = float(a.replace(",", "."))
            except ValueError as e:
                raise ValueError(f"altitude illisible dans « {tok}@{a} »") from e
            if not 2.0 <= alt <= 1500.0:
                raise ValueError(f"altitude hors de 2-1500 m dans « {tok}@{a} »")
        m = _COORD.match(tok)
        off = re.match(r"^(.*?)\s*\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]\s*$", tok)
        if m:
            out.append(((float(m.group(1)), float(m.group(2))), alt))
        elif off:
            out.append(((off.group(1).strip(), float(off.group(2)), float(off.group(3))), alt))
        else:
            out.append((tok.strip(), alt))
    if len(out) < 2:
        raise ValueError("au moins deux points de passage sont nécessaires (séparés par ;)")
    return out


def resolve_waypoints(parsed, lookup, default_alt):
    """lookup(nom) -> (est, nord, hauteur) ou None. Retourne [(x, y, z)] ; un nom introuvable lève ValueError (jamais ignoré en silence)."""
    pts = []
    for where, alt in parsed:
        if isinstance(where, tuple) and len(where) == 3:
            hit = lookup(where[0])
            if hit is None:
                raise ValueError(f"« {where[0]} » introuvable dans l'index des bâtiments")
            x, y = hit[0] + where[1], hit[1] + where[2]
        elif isinstance(where, tuple):
            x, y = where
        else:
            hit = lookup(where)
            if hit is None:
                raise ValueError(f"« {where} » introuvable dans l'index des bâtiments")
            x, y = hit[0], hit[1]
        pts.append((x, y, default_alt if alt is None else alt))
    return pts


def _lerp(a, b, w):
    return tuple(a[i] * (1 - w) + b[i] * w for i in range(3))


def catmull_rom(points, per_segment=60, alpha=0.5):
    """Spline de Catmull-Rom centripète passant par tous les points (pas de boucle ni de dépassement aux virages serrés)."""
    if len(points) < 2:
        return list(points)
    p = [tuple(2 * points[0][i] - points[1][i] for i in range(3))] + [tuple(q) for q in points] + [tuple(2 * points[-1][i] - points[-2][i] for i in range(3))]
    out = []
    for k in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[k - 1], p[k], p[k + 1], p[k + 2]
        t = [0.0]
        for a, b in ((p0, p1), (p1, p2), (p2, p3)):
            t.append(t[-1] + max(math.dist(a, b), 1e-6) ** alpha)
        for j in range(per_segment):
            u = t[1] + (t[2] - t[1]) * j / per_segment
            a1 = _lerp(p0, p1, (u - t[0]) / (t[1] - t[0]))
            a2 = _lerp(p1, p2, (u - t[1]) / (t[2] - t[1]))
            a3 = _lerp(p2, p3, (u - t[2]) / (t[3] - t[2]))
            b1 = _lerp(a1, a2, (u - t[0]) / (t[2] - t[0]))
            b2 = _lerp(a2, a3, (u - t[1]) / (t[3] - t[1]))
            out.append(_lerp(b1, b2, (u - t[1]) / (t[2] - t[1])))
    out.append(tuple(points[-1]))
    return out


def resample(path, n, ease=True):
    """n points à abscisse curviligne régulière (vitesse constante) ; `ease` : départ et arrivée adoucis (cosinus), comme la descente en spirale."""
    cum = [0.0]
    for a, b in zip(path, path[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    total = cum[-1]
    out, j = [], 0
    for i in range(n):
        t = i / (n - 1) if n > 1 else 0.0
        u = (1 - math.cos(math.pi * t)) / 2 if ease else t
        d = u * total
        while j < len(cum) - 2 and cum[j + 1] < d:
            j += 1
        seg = cum[j + 1] - cum[j]
        out.append(_lerp(path[j], path[j + 1], 0.0 if seg <= 0 else min(1.0, (d - cum[j]) / seg)))
    return out


def travelling(waypoints, n, ease=True):
    """Trajectoire de n points passant par les points de passage (x, y, z)."""
    return resample(catmull_rom(waypoints), n, ease)


def look_ahead(pts, i, dist=220.0, pitch_deg=10.0, z_min=2.0):
    """Point visé à l'image i : sur la trajectoire, `dist` mètres plus loin, abaissé de dist x tan(pitch) (regard légèrement plongeant). Près de la fin, prolonge le dernier segment."""
    acc, j = 0.0, i
    while j < len(pts) - 1 and acc < dist:
        acc += math.dist(pts[j], pts[j + 1])
        j += 1
    ahead = pts[j]
    if acc < dist and len(pts) > 1:                                             # fin de trajectoire : on prolonge dans la direction du dernier segment
        d = [ahead[k] - pts[-2][k] for k in range(3)]
        norm = math.hypot(*d) or 1.0
        ahead = tuple(ahead[k] + d[k] / norm * (dist - acc) for k in range(3))
    return (ahead[0], ahead[1], max(z_min, ahead[2] - dist * math.tan(math.radians(pitch_deg))))


def collisions(pts, buildings, margin=8.0):
    """Bâtiments de l'index (clés name, east_m, north_m, radius_m, height_m) traversés par la trajectoire : [(nom, plus petit dégagement vertical en m)], le plus grave d'abord."""
    worst = {}
    for x, y, z in pts:
        for b in buildings:
            if math.hypot(x - b["east_m"], y - b["north_m"]) < b["radius_m"] + margin and z < b["height_m"] + margin:
                key = b.get("name") or f"{b['east_m']:.0f},{b['north_m']:.0f}"
                worst[key] = min(worst.get(key, 1e9), z - b["height_m"])
    return sorted(worst.items(), key=lambda kv: kv[1])
