"""Textures de façade depuis les photos Mapillary (étape 2 de la roadmap) : fonctions PURES, testées hors Blender et hors base.

Chaîne : empreinte -> murs (arêtes) -> pour chaque mur, score de chaque photo -> projection du mur dans l'image (sténopé : position GPS,
cap, champ supposé) -> redressement en rectangle (homographie). Tout est en mètres locaux autour de la caméra (x = est, y = nord).

LIMITE ASSUMÉE : Mapillary ne fournit ici que position GPS (quelques mètres) et cap (souvent +-10 degrés), pas la pose précise ni la focale.
À 50 m, 10 degrés de cap = ~9 m de décalage latéral : le quadrilatère projeté est APPROXIMATIF. `yaw_offset` / `fov` servent à le caler,
et `overlay_quad` dessine le quadrilatère sur la photo pour contrôle visuel avant tout usage.
"""
import math

import numpy as np

KX_LAT = 110574.0


def _k(lat):
    return 111320.0 * math.cos(math.radians(lat)), KX_LAT


def to_local(lon, lat, lon0, lat0):
    kx, ky = _k(lat0)
    return (lon - lon0) * kx, (lat - lat0) * ky


def outer_ring(pts):
    """Anneau extérieur sans point de fermeture dupliqué (pts : [(lon, lat), ...] tel que polygon_points le renvoie)."""
    pts = list(pts)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    for i in range(1, len(pts)):                       # polygon_points concatène les trous : on s'arrête au retour au premier sommet
        if pts[i] == pts[0]:
            return pts[:i]
    return pts


def signed_area(xy):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(xy, xy[1:] + xy[:1]))


def walls(ring_lonlat, min_len=6.0):
    """Murs (arêtes) d'une empreinte : liste de dict {p0, p1 (lon, lat), length, normal (x, y) vers l'EXTÉRIEUR}. p0 -> p1 : gauche -> droite vu de dehors."""
    if len(ring_lonlat) < 3:
        return []
    lon0, lat0 = ring_lonlat[0]
    xy = [to_local(lo, la, lon0, lat0) for lo, la in ring_lonlat]
    ccw = signed_area(xy) > 0
    out = []
    n = len(xy)
    for i in range(n):
        a, b = xy[i], xy[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < min_len:
            continue
        # anneau antihoraire : l'extérieur est à droite du sens de parcours (dy, -dx) ; horaire : à gauche
        nx, ny = (dy / length, -dx / length) if ccw else (-dy / length, dx / length)
        p0, p1 = ring_lonlat[i], ring_lonlat[(i + 1) % n]
        # vu de dehors (on regarde dans la direction -normale), la gauche est le point d'où la droite = rotation +90 deg de la direction de visée
        # direction de visée v = -n ; « droite » de l'image r = (v_y, -v_x) = (-n_y, n_x) ; on ordonne p0 -> p1 le long de r
        if (dx * (-ny) + dy * nx) < 0:
            p0, p1 = p1, p0
        out.append({"p0": p0, "p1": p1, "length": length, "normal": (nx, ny)})
    return out


def score_view(cam_lon, cam_lat, heading, wall, fov=75.0, max_incidence_deg=60.0):
    """Score d'une photo pour un mur, ou None si inutilisable.

    Conditions : caméra du côté extérieur du mur, incidence <= max_incidence, les deux extrémités dans le champ horizontal.
    Score = cos(incidence) * part du mur visible / (1 + distance/40) : face au mur, entier dans l'image, et proche.
    """
    (lo0, la0), (lo1, la1) = wall["p0"], wall["p1"]
    ax, ay = to_local(lo0, la0, cam_lon, cam_lat)
    bx, by = to_local(lo1, la1, cam_lon, cam_lat)
    mx, my = (ax + bx) / 2, (ay + by) / 2
    d = math.hypot(mx, my)
    if d < 1.0:
        return None
    nx, ny = wall["normal"]
    cos_inc = (-mx * nx - my * ny) / d                 # caméra - milieu = -m ; côté extérieur si > 0
    if cos_inc < math.cos(math.radians(max_incidence_deg)):
        return None
    half = math.radians(fov / 2.0)
    inside = 0
    for px, py in ((ax, ay), (bx, by)):
        rel = (math.degrees(math.atan2(px, py)) - heading + 180.0) % 360.0 - 180.0
        if abs(rel) < math.degrees(half):
            inside += 1
    if inside < 2:
        return None
    return cos_inc / (1.0 + d / 40.0)


def focal_px(width, fov_deg):
    return (width / 2.0) / math.tan(math.radians(fov_deg / 2.0))


def project(lon, lat, z, cam_lon, cam_lat, cam_h, heading, f, width, height, yaw_offset=0.0):
    """Point (lon, lat, z) -> pixel (u, v) ; None s'il est derrière la caméra. Caméra horizontale (tangage 0), cap = heading + yaw_offset."""
    x, y = to_local(lon, lat, cam_lon, cam_lat)
    h = math.radians(heading + yaw_offset)
    depth = x * math.sin(h) + y * math.cos(h)
    if depth < 0.5:
        return None
    right = x * math.cos(h) - y * math.sin(h)
    return width / 2.0 + f * right / depth, height / 2.0 - f * (z - cam_h) / depth


def visible_z_range(depth, f, height, cam_h, z_top):
    """Altitudes (m) vues à `depth` mètres dans l'image (tangage 0) : [cam_h - h/2*d/f, cam_h + h/2*d/f], bornées par 0 et la hauteur du bâtiment."""
    half = (height / 2.0) * depth / f
    return max(0.0, cam_h - half), min(z_top, cam_h + half)


def wall_quad(wall, z0, z1, cam_lon, cam_lat, cam_h, heading, f, width, height, yaw_offset=0.0):
    """Quadrilatère image du mur entre z0 et z1 : [bas-gauche, bas-droite, haut-droite, haut-gauche], ou None."""
    quad = []
    for lon, lat, z in ((*wall["p0"], z0), (*wall["p1"], z0), (*wall["p1"], z1), (*wall["p0"], z1)):
        uv = project(lon, lat, z, cam_lon, cam_lat, cam_h, heading, f, width, height, yaw_offset)
        if uv is None:
            return None
        quad.append(uv)
    return quad


def quad_in_image(quad, width, height, min_fraction=0.9):
    """Part de l'aire du quadrilatère qui tombe dans l'image (échantillonnage bilinéaire 20x20) : refuse les murs coupés."""
    bl, br, tr, tl = quad
    n, ok = 20, 0
    for i in range(n):
        for j in range(n):
            s, t = (i + 0.5) / n, (j + 0.5) / n
            x = (1 - t) * ((1 - s) * bl[0] + s * br[0]) + t * ((1 - s) * tl[0] + s * tr[0])
            y = (1 - t) * ((1 - s) * bl[1] + s * br[1]) + t * ((1 - s) * tl[1] + s * tr[1])
            ok += 0 <= x < width and 0 <= y < height
    return ok / (n * n) >= min_fraction


def homography_coeffs(quad, out_w, out_h):
    """Coefficients (a..h) pour PIL `Image.transform(..., Image.PERSPECTIVE)` : pixel de SORTIE (x, y) -> pixel d'ENTRÉE.

    Sortie = rectangle [0, out_w] x [0, out_h] (haut = y 0) ; entrée = quad [bas-gauche, bas-droite, haut-droite, haut-gauche].
    """
    bl, br, tr, tl = quad
    src_out = [(0, out_h), (out_w, out_h), (out_w, 0), (0, 0)]
    dst_in = [bl, br, tr, tl]
    A, b = [], []
    for (x, y), (u, v) in zip(src_out, dst_in):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    return tuple(np.linalg.solve(np.array(A, float), np.array(b, float)))


def rectify(image, quad, out_w, out_h):
    """Image PIL -> mur redressé (PIL)."""
    from PIL import Image
    return image.transform((out_w, out_h), Image.PERSPECTIVE, homography_coeffs(quad, out_w, out_h), Image.BICUBIC)


def output_size(wall_len_m, z0, z1, px_per_m=40, max_side=2048):
    w, h = wall_len_m * px_per_m, max(z1 - z0, 1.0) * px_per_m
    s = min(1.0, max_side / max(w, h))
    return max(8, int(w * s)), max(8, int(h * s))


def overlay_quad(image, quad, color=(255, 0, 0)):
    """Copie de l'image avec le quadrilatère tracé (contrôle visuel du calage)."""
    from PIL import ImageDraw
    img = image.copy()
    ImageDraw.Draw(img).line(quad + [quad[0]], fill=color, width=4)
    return img


def plan(ring, height_m, photos, k=2, fov=75.0, cam_h=2.5, width=1024, height_px=768, yaw_offset=0.0, min_z_span=3.0):
    """Pour chaque mur, les `k` meilleures photos : liste de dict {wall, photo, score, dist_m, z0, z1, quad}.

    photos : [{id, lon, lat, heading}]. La taille d'image réelle est inconnue avant téléchargement : (width, height_px) est une hypothèse (Mapillary 1024 x ~768).
    Seules les photos où le mur entier tient dans l'image sur la plage d'altitudes vue (5 % de marge) sont retenues ; z0..z1 est cette plage.
    """
    f = focal_px(width, fov)
    chosen = []
    for i, w in enumerate(walls(ring)):
        cands = []
        for p in photos:
            heading = p["heading"] + yaw_offset
            s = score_view(p["lon"], p["lat"], heading, w, fov)
            if s is None:
                continue
            mx, my = to_local((w["p0"][0] + w["p1"][0]) / 2, (w["p0"][1] + w["p1"][1]) / 2, p["lon"], p["lat"])
            d = math.hypot(mx, my)
            lo, hi = visible_z_range(d, f, height_px * 0.95, cam_h, height_m)
            if hi - lo < min_z_span:
                continue
            q = wall_quad(w, lo, hi, p["lon"], p["lat"], cam_h, p["heading"], f, width, height_px, yaw_offset)
            if q is None or not quad_in_image(q, width, height_px):
                continue
            cands.append({"wall": i, "photo": p["id"], "score": s, "dist_m": d, "z0": lo, "z1": hi, "quad": q})
        cands.sort(key=lambda c: (-c["score"], c["photo"]))
        chosen.extend(cands[:k])
    return chosen
