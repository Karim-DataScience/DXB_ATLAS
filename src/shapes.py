"""Formes paramétriques des tours : étage(z) = centre + échelle(z) x rotation(z) x (emprise - centre), plus relief et couronnement.

échelle(z) = [1 + (fuselage - 1) z/H] x retraits(z)      rotation(z) = torsion x z/H
Les paramètres par bâtiment sont dans labels/formes.csv ; sans ligne, un relief par défaut dépend du style de façade. Décor, pas un relevé.
"""
import math
import re

import mesh3d

COURONNES = ("plat", "edicule", "biseau", "pointe", "dome", "fleche", "anneau", "lancette")
MIN_HEIGHT = 30.0             # volumes plus bas : laissés en prisme (socles)
FLOOR_M = 3.5
SLAB_M = 0.3                  # épaisseur d'une dalle en saillie
FIN_EVERY = 6.0               # écartement des ailettes (m)
MAX_POINTS = 48
WAVE_POINTS = 96              # points du contour quand les balcons ondulent
COLUMNS = ["id", "nom", "fuselage", "torsion_deg", "retraits", "couronne", "dalle_m", "dalle_etages", "ailettes_m",
           "profil", "arrondi_m", "onde_m", "onde_n", "onde_decalage", "ailettes_pas", "fente_m", "fente_prof", "fente_azimut",
           "relief_couleur", "description", "note"]
# (saillie des dalles, une dalle tous les n étages, saillie des ailettes)
BY_STYLE = {"balcons": (0.9, 1, 0.0), "bandeaux": (0.5, 1, 0.0), "lames": (0.0, 1, 0.7), "grille": (0.3, 1, 0.3),
            "pierre": (0.35, 3, 0.4), "mur_rideau": (0.2, 4, 0.0), None: (0.3, 2, 0.0)}


def default(style, height):
    slab, every, fin = BY_STYLE.get(style, BY_STYLE[None])
    return {"fuselage": 1.0, "torsion": 0.0, "retraits": [], "couronne": "edicule" if height >= 100 else "plat",
            "dalle": slab, "etages": every, "ailette": fin,
            "profil": [], "arrondi": 0.0, "onde": 0.0, "onde_n": 3.0, "decalage": 0.0,
            "pas": FIN_EVERY, "fente": 0.0, "fente_prof": 2.5, "azimuts": [], "couleur": "", "propre": False}


def _number(text, lo, hi):
    try:
        v = float(str(text).strip().replace(",", "."))
    except ValueError:
        return None
    return v if lo <= v <= hi else None


def parse_row(row, base):
    """Ligne de formes.csv appliquée sur `base` -> (paramètres, avertissements). Champ vide = valeur par défaut."""
    p, warns = dict(base), []
    who = row.get("nom") or row.get("id")
    for col, key, lo, hi in (("fuselage", "fuselage", 0.3, 1.6), ("torsion_deg", "torsion", -360, 360),
                             ("dalle_m", "dalle", 0, 3), ("dalle_etages", "etages", 1, 20), ("ailettes_m", "ailette", 0, 3),
                             ("arrondi_m", "arrondi", 0, 30), ("onde_m", "onde", 0, 4), ("onde_n", "onde_n", 1, 24),
                             ("onde_decalage", "decalage", -0.5, 0.5),
                             ("ailettes_pas", "pas", 2, 20), ("fente_m", "fente", 0, 25), ("fente_prof", "fente_prof", -4, 8)):
        raw = (row.get(col) or "").strip()
        if raw:
            v = _number(raw, lo, hi)
            if v is None:
                warns.append(f"{who} : {col} « {raw} » ignoré (attendu {lo} à {hi})")
            else:
                p[key] = int(v) if key == "etages" else v
    crown = (row.get("couronne") or "").strip().lower()
    if crown in COURONNES:
        p["couronne"] = crown
    elif crown:
        warns.append(f"{who} : couronne « {crown} » inconnue (choix : {', '.join(COURONNES)})")
    raw = (row.get("fente_azimut") or "").strip()
    if raw:
        angles = [_number(a, -360, 360) for a in raw.split("/")]
        if None in angles:
            warns.append(f"{who} : fente_azimut « {raw} » ignoré (forme 90 ou 90/270)")
        else:
            p["azimuts"] = angles
    color = (row.get("relief_couleur") or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        p["couleur"] = color[1:].lower()
    elif color:
        warns.append(f"{who} : relief_couleur « {color} » ignorée (forme #RRGGBB)")
    p["propre"] = any((row.get(k) or "").strip() for k in ("dalle_m", "ailettes_m", "fente_m"))     # formes saisies : passerelles comprises
    raw = (row.get("retraits") or "").strip()
    if raw:
        steps = []
        for item in raw.split("/"):
            bits = item.split(":")
            f, s = (_number(bits[0], 0.05, 0.98), _number(bits[1], 0.2, 1.3)) if len(bits) == 2 else (None, None)
            if f is None or s is None:
                warns.append(f"{who} : retrait « {item} » ignoré (forme 0.7:0.85/0.9:0.6)")
            else:
                steps.append((f, s))
        p["retraits"] = sorted(steps)
    raw = (row.get("profil") or "").strip()
    if raw:
        points = []
        for item in raw.split("/"):
            bits = item.split(":")
            f, s = (_number(bits[0], 0, 1), _number(bits[1], 0.2, 1.6)) if len(bits) == 2 else (None, None)
            if f is None or s is None:
                warns.append(f"{who} : point de profil « {item} » ignoré (forme 0:1/0.5:1.05/1:0.8)")
            else:
                points.append((f, s))
        p["profil"] = sorted(points)
    return p, warns


def _ring(outer):
    pts = [tuple(q[:2]) for q in outer]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if mesh3d.signed_area(pts) < 0:
        pts.reverse()
    while len(pts) > MAX_POINTS:          # retire le sommet qui déforme le moins
        def cost(i):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
        pts.pop(min(range(len(pts)), key=cost))
    return pts


def profile(points, f):
    """Échelle à la hauteur relative f : points (hauteur, échelle) reliés en douceur (cosinus)."""
    if not points:
        return 1.0
    if f <= points[0][0]:
        return points[0][1]
    for (a, sa), (b, sb) in zip(points, points[1:]):
        if f <= b:
            t = (1 - math.cos(math.pi * (f - a) / ((b - a) or 1.0))) / 2
            return sa + (sb - sa) * t
    return points[-1][1]


def round_corners(pts, radius, steps=5):
    """Chaque angle devient un arc (Bézier quadratique) de rayon au plus `radius`, borné à la moitié du côté."""
    if radius <= 0:
        return pts
    out = []
    for i, b in enumerate(pts):
        a, c = pts[i - 1], pts[(i + 1) % len(pts)]
        u, v = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
        lu, lv = math.hypot(*u) or 1.0, math.hypot(*v) or 1.0
        if (u[0] * v[0] + u[1] * v[1]) / (lu * lv) < -0.94:          # presque aligné : pas un angle
            out.append(b)
            continue
        k, m = min(radius, lu * 0.49) / lu, min(radius, lv * 0.49) / lv
        p0, p2 = (b[0] + u[0] * k, b[1] + u[1] * k), (b[0] + v[0] * m, b[1] + v[1] * m)
        for j in range(steps):
            t = j / (steps - 1)
            out.append(tuple((1 - t) ** 2 * p0[n] + 2 * (1 - t) * t * b[n] + t ** 2 * p2[n] for n in (0, 1)))
    return out


def resample(pts, count):
    """`count` points à pas régulier le long du contour."""
    sides = [math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1])]
    step, out, i, done = sum(sides) / count, [], 0, 0.0
    for k in range(count):
        while done + sides[i] < k * step and i < len(sides) - 1:
            done += sides[i]
            i += 1
        t = (k * step - done) / (sides[i] or 1.0)
        a, b = pts[i], pts[(i + 1) % len(pts)]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def slot(pts, width, depth, azimuths):
    """Fente (profondeur positive) ou arête en saillie (négative) au milieu de la façade tournée vers chaque azimut
    (0 = est, 90 = nord). `pts` doit être à pas régulier. -> (contour, [indices de chaque fente])."""
    n = len(pts)
    cx, cy = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    step = sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1])) / n
    half = max(1, round(width / 2 / step))
    out, groups = list(pts), []
    for az in azimuths:
        ux, uy = math.cos(math.radians(az)), math.sin(math.radians(az))
        mid = max(range(n), key=lambda i: ((pts[i][0] - cx) * ux + (pts[i][1] - cy) * uy) / (math.hypot(pts[i][0] - cx, pts[i][1] - cy) or 1.0))
        idx = [(mid + k) % n for k in range(-half, half + 1)]
        for i in idx[1:-1]:
            x, y = pts[i]
            d = math.hypot(x - cx, y - cy) or 1.0
            out[i] = (x - (x - cx) / d * depth, y - (y - cy) / d * depth)
        groups.append(idx)
    return out, groups


def major_axis(pts):
    """Direction de la plus grande dimension du contour (axe principal des sommets)."""
    cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
    xx, yy = sum((x - cx) ** 2 for x, _ in pts), sum((y - cy) ** 2 for _, y in pts)
    a = 0.5 * math.atan2(2 * sum((x - cx) * (y - cy) for x, y in pts), xx - yy)
    return math.cos(a), math.sin(a)


class _Soup:
    def __init__(self):
        self.v, self.t = [], []

    def quad(self, a, b, c, d):
        n = len(self.v)
        self.v += [a, b, c, d]
        self.t += [(n, n + 1, n + 2), (n, n + 2, n + 3)]

    def loft(self, low, high):
        for i in range(len(low)):
            j = (i + 1) % len(low)
            self.quad(low[i], low[j], high[j], high[i])

    def cap(self, ring):
        """Toit sur un contour 3D (z pouvant varier)."""
        flat = [(x, y) for x, y, _ in ring]
        poly, tris, _ = mesh3d.triangulate(flat, [])
        z = {(round(x, 6), round(y, 6)): h for x, y, h in ring}
        n = len(self.v)
        self.v += [(x, y, z.get((round(x, 6), round(y, 6)), ring[0][2])) for x, y in poly]
        self.t += [(n + a, n + b, n + c) for a, b, c in tris]


def formula(p, height):
    """La formule d'une tour, avec ses nombres."""
    scale = f"(1 {p['fuselage'] - 1:+.2f}·z/{height:.0f})"
    if p["profil"]:
        scale += " · profil[" + " ".join(f"{a:g}:{b:g}" for a, b in p["profil"]) + "]"
    for level, k in p["retraits"]:
        scale += f" · ({k:g} si z > {level * height:.0f})"
    depth = f"{p['dalle']:g}"
    if p["onde"]:
        depth += f" + {p['onde']:g}·(1 + sin 2π({p['onde_n']:g}·s {p['decalage']:+g}·étage))/2"
    return (f"étage(s, z) = Rot({p['torsion']:g}°·z/{height:.0f}) [ {scale} · Arrondi_{p['arrondi']:g}m(emprise)(s) + d(s, z)·normale(s) ] ; "
            f"d(s, z) = {depth} m ; ailettes {p['ailette']:g} m ; couronne « {p['couronne']} »")


def build(outer, z0, z1, p, crown=True):
    """Volume façonné entre z0 et z1. Retourne ((sommets, triangles) des façades et toits, (sommets, triangles) du relief)."""
    base = round_corners(_ring(outer), p.get("arrondi", 0.0))
    slots = []
    if p.get("onde", 0) > 0 or (p.get("fente", 0) > 0 and p.get("azimuts")):
        base = resample(base, WAVE_POINTS)
        if p.get("fente", 0) > 0 and p.get("azimuts"):
            base, slots = slot(base, p["fente"], p["fente_prof"], p["azimuts"])
    cx, cy = sum(x for x, _ in base) / len(base), sum(y for _, y in base) / len(base)
    height = z1 - z0

    def at(z, extra=1.0, push=0.0, above=False):
        f = min(max((z - z0) / height, 0.0), 1.0)
        smooth = (1 + (p["fuselage"] - 1) * f) * profile(p.get("profil"), f) * extra
        s = smooth
        for level, scale in p["retraits"]:
            if f > level + 1e-9 or (above and abs(f - level) <= 1e-9):
                s = smooth * scale
        a = math.radians(p["torsion"] * f)
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for i, (x, y) in enumerate(base):
            dx, dy = (x - cx) * s, (y - cy) * s
            d = math.hypot(dx, dy) or 1.0
            out = push[i] if isinstance(push, list) else push
            dx, dy = dx * (1 + out / d), dy * (1 + out / d)
            ring.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca, z))
        return ring

    kind = p["couronne"] if crown else "plat"
    crown_h = {"edicule": min(8.0, 0.05 * height), "fleche": min(8.0, 0.05 * height), "biseau": 0.08 * height,
               "pointe": 0.14 * height, "dome": 0.10 * height, "lancette": 0.35 * height}.get(kind, 0.0)
    top = z1 - crown_h
    walls, relief = _Soup(), _Soup()
    cuts = sorted({z0, top} | {z0 + f * height for f, _ in p["retraits"] if z0 + f * height < top})
    curved = p["torsion"] != 0 or bool(p.get("profil"))
    for lo, hi in zip(cuts, cuts[1:]):
        n = max(1, math.ceil((hi - lo) / (7.0 if curved else 60.0)))
        levels = [lo + (hi - lo) * i / n for i in range(n + 1)]
        rings = [at(z, above=(z == lo)) for z in levels]
        for a, b in zip(rings, rings[1:]):
            walls.loft(a, b)
        walls.cap(rings[-1])
    if p["dalle"] > 0 or p.get("onde", 0) > 0:
        z, floor = z0 + FLOOR_M * p["etages"], 1
        sides = [math.dist(a, b) for a, b in zip(base, base[1:] + base[:1])]
        along = [sum(sides[:i]) / (sum(sides) or 1.0) for i in range(len(base))]        # abscisse s de 0 à 1
        while z < top - 1.0:
            wave = p.get("onde", 0.0)
            depth = [p["dalle"] + wave * (1 + math.sin(2 * math.pi * (p["onde_n"] * s + p["decalage"] * floor))) / 2 for s in along] if wave else p["dalle"]
            inner_lo, outer_lo = at(z), at(z, push=depth)
            inner_hi = [(x, y, z + SLAB_M) for x, y, _ in inner_lo]
            outer_hi = [(x, y, z + SLAB_M) for x, y, _ in outer_lo]
            relief.loft(outer_lo, outer_hi)
            relief.loft(inner_hi[::-1], outer_hi[::-1])          # dessus
            relief.loft(outer_lo[::-1], inner_lo[::-1])          # dessous
            z += FLOOR_M * p["etages"]
            floor += 1
    if p["ailette"] > 0:
        _fins(relief, at, cuts, p["ailette"], curved, p.get("pas", FIN_EVERY))
    if slots and p["fente_prof"] > 0:                          # balcons courbes au fond de chaque fente, un par étage
        z = z0 + FLOOR_M
        while z < top - 1.0:
            ring = at(z)
            for idx in slots:
                depth = [0.0] * len(base)
                for j, i in enumerate(idx):
                    depth[i] = 0.8 * p["fente_prof"] * math.sin(math.pi * j / (len(idx) - 1))
                out = at(z, push=depth)
                for i, j in zip(idx, idx[1:]):
                    a, b, c, d = ring[i], ring[j], out[j], out[i]
                    high = [(x, y, z + SLAB_M) for x, y, _ in (a, b, c, d)]
                    relief.quad(d, c, high[2], high[3])
                    relief.quad(high[0], high[1], high[2], high[3])
                    relief.quad(d, c, b, a)
            z += FLOOR_M
    last = at(top)
    if kind == "plat":
        relief.loft(last, [(x, y, top + 1.2) for x, y, _ in last])
    elif kind in ("edicule", "fleche"):
        relief.loft(last, [(x, y, top + 1.2) for x, y, _ in last])
        low = at(top, extra=0.72)
        high = [(x, y, z1) for x, y, _ in low]
        walls.loft(low, high)
        walls.cap(high)
        if kind == "fleche":
            _post(relief, cx, cy, z1, z1 + min(30.0, 0.09 * height), 0.7)
    elif kind == "biseau":
        xs = [x for x, _, _ in last]
        span = (max(xs) - min(xs)) or 1.0
        high = [(x, y, top + crown_h * (x - min(xs)) / span) for x, y, _ in last]
        walls.loft(last, high)
        walls.cap(high)
    elif kind in ("pointe", "dome"):
        previous = last
        for i in range(1, 7):
            t = i / 6
            scale = 1 - 0.88 * t if kind == "pointe" else math.sqrt(max(1 - 0.93 * t * t, 0.02))
            ring = [(x, y, top + crown_h * t) for x, y, _ in at(top, extra=scale)]
            walls.loft(previous, ring)
            previous = ring
        walls.cap(previous)
    elif kind == "lancette":                                   # arc brisé : largeur(t) = sqrt(4 - 3 t²) - 1 le long du grand axe
        ux, uy = major_axis(base)
        previous = last
        for i in range(1, 13):
            t = i / 12
            w = max(math.sqrt(4 - 3 * t * t) - 1, 0.03)
            ring = []
            for x, y, _ in last:
                a, b = (x - cx) * ux + (y - cy) * uy, -(x - cx) * uy + (y - cy) * ux
                a *= w
                ring.append((cx + a * ux - b * uy, cy + a * uy + b * ux, top + crown_h * t))
            walls.loft(previous, ring)
            previous = ring
        walls.cap(previous)
    elif kind == "anneau":
        for i in range(0, len(last), max(1, len(last) // 8)):
            _post(relief, last[i][0], last[i][1], top, top + 6.0, 0.6)
        out, inn = at(top, push=0.8), at(top, extra=0.9)
        a, b = [(x, y, top + 5.0) for x, y, _ in out], [(x, y, top + 6.5) for x, y, _ in out]
        c, d = [(x, y, top + 5.0) for x, y, _ in inn], [(x, y, top + 6.5) for x, y, _ in inn]
        relief.loft(a, b)
        relief.loft(d[::-1], b[::-1])
        relief.loft(a[::-1], c[::-1])
    return (walls.v, walls.t), (relief.v, relief.t)


def _post(soup, x, y, z0, z1, side):
    low = [(x - side / 2, y - side / 2, z0), (x + side / 2, y - side / 2, z0), (x + side / 2, y + side / 2, z0), (x - side / 2, y + side / 2, z0)]
    high = [(a, b, z1) for a, b, _ in low]
    soup.loft(low, high)
    soup.quad(*high)


def _fins(soup, at, cuts, depth, curved, every=FIN_EVERY):
    """Lames verticales tous les FIN_EVERY m le long de chaque côté ; elles suivent retraits, fuselage et torsion."""
    for lo, hi in zip(cuts, cuts[1:]):
        n = max(1, math.ceil((hi - lo) / (7.0 if curved else 60.0)))
        levels = [lo + (hi - lo) * i / n for i in range(n + 1)]
        rings = [at(z, above=(z == lo)) for z in levels]
        for i in range(len(rings[0])):
            j = (i + 1) % len(rings[0])
            ax, ay, _ = rings[0][i]
            bx, by, _ = rings[0][j]
            length = math.hypot(bx - ax, by - ay)
            if length < 1.0:
                continue
            count = max(1, int(length // every))
            for k in range(count):
                t = (k + 0.5) / count
                prev = None
                for ring, z in zip(rings, levels):
                    (px, py, _), (qx, qy, _) = ring[i], ring[j]
                    ux, uy = (qx - px), (qy - py)
                    d = math.hypot(ux, uy) or 1.0
                    ux, uy = ux / d, uy / d
                    mx, my = px + (qx - px) * t, py + (qy - py) * t
                    nx, ny = uy, -ux                      # normale extérieure d'un contour antihoraire
                    section = [(mx - ux * 0.15, my - uy * 0.15, z), (mx - ux * 0.15 + nx * depth, my - uy * 0.15 + ny * depth, z),
                               (mx + ux * 0.15 + nx * depth, my + uy * 0.15 + ny * depth, z), (mx + ux * 0.15, my + uy * 0.15, z)]
                    if prev:
                        for e in range(3):
                            soup.quad(prev[e], prev[e + 1], section[e + 1], section[e])
                    prev = section
