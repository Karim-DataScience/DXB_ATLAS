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


# ======================================================================================================================
# Projection avec la POSE CALCULÉE (SfM) et la vraie caméra de Mapillary (remplace plan()/wall_quad(), qui supposaient cap brut, tangage 0 et 75 degrés).
# Conventions VÉRIFIÉES sur 4 photos réelles (tests/test_facade_tex.py) : R = Rodrigues(computed_rotation) est monde -> caméra ; repère monde = (est, nord, haut) ;
# repère caméra = (droite, bas, avant) ; l'axe de visée dans le monde est donc la 3e LIGNE de R ; son cap retrouve computed_compass_angle à 0,1 degré.
# Intrinsèques OpenSfM : camera_parameters = [focale, k1, k2], focale NORMALISÉE par max(largeur, hauteur) ; modèles `perspective` et `fisheye`.
# ======================================================================================================================
def rotvec_to_matrix(v):
    """Vecteur rotation (axe * angle, rad) -> matrice 3x3 (Rodrigues)."""
    v = np.asarray(v, float)
    a = float(np.linalg.norm(v))
    if a < 1e-12:
        return np.eye(3)
    k = v / a
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * (K @ K)


def rotation_from_heading_pitch(heading_deg, pitch_deg=0.0):
    """Matrice monde -> caméra d'une caméra de cap `heading_deg` (degrés depuis le nord, horaire), tangage `pitch_deg` (> 0 = vers le haut), roulis nul."""
    h, p = math.radians(heading_deg), math.radians(pitch_deg)
    fwd = np.array([math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p)])
    right = np.array([math.cos(h), -math.sin(h), 0.0])
    down = np.cross(fwd, right)
    return np.vstack([right, down, fwd])


def view_heading_pitch(R):
    """(cap, tangage) en degrés de l'axe de visée d'une matrice monde -> caméra."""
    f = np.asarray(R)[2, :]
    return math.degrees(math.atan2(f[0], f[1])) % 360.0, math.degrees(math.asin(max(-1.0, min(1.0, f[2]))))


def make_camera(info, cam_h=2.5):
    """Caméra utilisable depuis la réponse JSON de l'API Graph, ou None (panorama, champs calculés absents, modèle inconnu)."""
    try:
        ctype = info["camera_type"]
        f, k1, k2 = (float(x) for x in info["camera_parameters"][:3])
        lon, lat = info["computed_geometry"]["coordinates"][:2]
        rot = info["computed_rotation"]
        w, h = int(info["width"]), int(info["height"])
    except (KeyError, TypeError, ValueError):
        return None
    if ctype not in ("perspective", "fisheye") or w < 16 or h < 16 or f <= 0:
        return None
    return {"id": str(info.get("id", "")), "type": ctype, "f": f, "k1": k1, "k2": k2, "w": w, "h": h,
            "R": rotvec_to_matrix(rot), "lon": lon, "lat": lat, "height": cam_h}


def project_enu(cam, E, N, Z):
    """Points (E, N, Z) en mètres, repère local centré sur la caméra au SOL (Z au-dessus du sol) -> (u, v, ok) en pixels ; tableaux numpy."""
    E, N, Z = np.broadcast_arrays(np.asarray(E, float), np.asarray(N, float), np.asarray(Z, float))
    P = np.stack([E, N, Z - cam["height"]], axis=-1)
    Xc = P @ np.asarray(cam["R"]).T
    x, y, z = Xc[..., 0], Xc[..., 1], Xc[..., 2]
    s = max(cam["w"], cam["h"]) * cam["f"]
    k1, k2 = cam["k1"], cam["k2"]
    if cam["type"] == "perspective":
        ok = z > 0.3
        zz = np.where(ok, z, 1.0)
        xn, yn = x / zz, y / zz
        r2 = xn * xn + yn * yn
        d = 1.0 + k1 * r2 + k2 * r2 * r2
        xd, yd = xn * d, yn * d
    else:                                                       # fisheye OpenSfM : theta = angle à l'axe, r_d = theta (1 + k1 theta^2 + k2 theta^4)
        r = np.hypot(x, y)
        theta = np.arctan2(r, z)
        ok = theta < 1.9
        rd = theta * (1.0 + k1 * theta ** 2 + k2 * theta ** 4)
        scale = np.where(r > 1e-9, rd / np.where(r > 1e-9, r, 1.0), 1.0 / np.where(z > 0, z, 1.0))
        xd, yd = x * scale, y * scale
    return cam["w"] / 2.0 + s * xd, cam["h"] / 2.0 + s * yd, ok


def wall_local(wall, cam):
    """Extrémités du mur en mètres dans le repère local de la caméra : ((E0, N0), (E1, N1))."""
    return (to_local(*wall["p0"], cam["lon"], cam["lat"]), to_local(*wall["p1"], cam["lon"], cam["lat"]))


def visible_z_span(cam, wall, height_m, margin=0.03, min_span=6.0):
    """Plus longue plage d'altitudes (z0, z1) où le mur ENTIER (largeur) tombe dans l'image, ou None. Pas de 1 m (2 m si bâtiment > 150 m)."""
    (e0, n0), (e1, n1) = wall_local(wall, cam)
    step = 1.0 if height_m <= 150 else 2.0
    zs = np.arange(0.0, height_m + step, step)
    zs = np.minimum(zs, height_m)
    cols = [(e0 + (e1 - e0) * t, n0 + (n1 - n0) * t) for t in (0.0, 0.5, 1.0)]
    good = np.ones(len(zs), bool)
    for e, n in cols:
        u, v, ok = project_enu(cam, e, n, zs)
        good &= ok & (u > margin * cam["w"]) & (u < (1 - margin) * cam["w"]) & (v > margin * cam["h"]) & (v < (1 - margin) * cam["h"])
    best, run_start = None, None
    for i, g in enumerate(list(good) + [False]):
        if g and run_start is None:
            run_start = i
        if not g and run_start is not None:
            span = (zs[run_start], zs[i - 1])
            if span[1] - span[0] >= min_span and (best is None or span[1] - span[0] > best[1] - best[0]):
                best = span
            run_start = None
    return None if best is None else (float(best[0]), float(best[1]))


def quad_area_frac(cam, wall, z0, z1):
    """Part de l'image occupée par le mur entre z0 et z1 (formule du lacet sur les 4 coins) : plus c'est grand, plus la texture est fine."""
    (e0, n0), (e1, n1) = wall_local(wall, cam)
    u, v, ok = project_enu(cam, [e0, e1, e1, e0], [n0, n1, n1, n0], [z0, z0, z1, z1])
    if not ok.all():
        return 0.0
    area = 0.5 * abs(sum(u[i] * v[(i + 1) % 4] - u[(i + 1) % 4] * v[i] for i in range(4)))
    return float(area / (cam["w"] * cam["h"]))


def plan_cameras(ring, height_m, cams, k=2, max_incidence_deg=65.0, min_area=0.02, stats=None):
    """Pour chaque mur, les `k` meilleures caméras : [{wall, photo, score, dist_m, z0, z1, area, cos_inc}]. Score = part d'image occupée x cos(incidence)."""
    out = []
    st = stats if stats is not None else {}
    for i, w in enumerate(walls(ring)):
        cands = []
        for cam in cams:
            st["paires"] = st.get("paires", 0) + 1
            (e0, n0), (e1, n1) = wall_local(w, cam)
            mx, my = (e0 + e1) / 2, (n0 + n1) / 2
            d = math.hypot(mx, my)
            if d < 1.0:
                st["trop_pres"] = st.get("trop_pres", 0) + 1
                continue
            cos_inc = (-mx * w["normal"][0] - my * w["normal"][1]) / d
            if cos_inc < math.cos(math.radians(max_incidence_deg)):
                st["mauvais_cote_ou_rasant"] = st.get("mauvais_cote_ou_rasant", 0) + 1
                continue
            u, v, ok = project_enu(cam, mx, my, min(height_m, 10.0))
            if not (bool(ok) and 0 <= float(u) < cam["w"] and 0 <= float(v) < cam["h"]):
                st["milieu_du_mur_hors_image"] = st.get("milieu_du_mur_hors_image", 0) + 1
                continue
            span = visible_z_span(cam, w, height_m)
            if span is None:
                st["mur_entier_pas_dans_image"] = st.get("mur_entier_pas_dans_image", 0) + 1
                continue
            area = quad_area_frac(cam, w, *span)
            if area < min_area:
                st["trop_petit"] = st.get("trop_petit", 0) + 1
                continue
            st["retenues"] = st.get("retenues", 0) + 1
            cands.append({"wall": i, "photo": cam["id"], "score": area * cos_inc, "dist_m": d, "z0": span[0], "z1": span[1], "area": area, "cos_inc": cos_inc})
        cands.sort(key=lambda c: (-c["score"], c["photo"]))
        out.extend(cands[:k])
    return out


def sample_bilinear(img, u, v):
    """Échantillonne un tableau (H, W, 3) uint8 en (u, v) flottants ; noir hors image."""
    h, w = img.shape[:2]
    inside = (u >= 0) & (u <= w - 1) & (v >= 0) & (v <= h - 1)
    uc, vc = np.clip(u, 0, w - 1.001), np.clip(v, 0, h - 1.001)
    u0, v0 = np.floor(uc).astype(int), np.floor(vc).astype(int)
    fu, fv = (uc - u0)[..., None], (vc - v0)[..., None]
    a = img[v0, u0] * (1 - fu) + img[v0, u0 + 1] * fu
    b = img[v0 + 1, u0] * (1 - fu) + img[v0 + 1, u0 + 1] * fu
    res = a * (1 - fv) + b * fv
    res[~inside] = 0
    return np.clip(res + 0.5, 0, 255).astype(np.uint8)


def render_wall(img, cam, wall, z0, z1, out_w, out_h):
    """Mur redressé (H, W, 3) uint8 : pour chaque pixel de sortie, point 3D du mur -> projection avec le VRAI modèle de caméra (distorsion comprise) -> couleur.
    `img` : tableau de la photo. Si la photo a été réduite, on remet l'échelle des pixels (cam["w"], cam["h"] = taille d'origine)."""
    (e0, n0), (e1, n1) = wall_local(wall, cam)
    t = (np.arange(out_w) + 0.5) / out_w
    zz = z1 - (np.arange(out_h) + 0.5) / out_h * (z1 - z0)
    T, Z = np.meshgrid(t, zz)
    u, v, ok = project_enu(cam, e0 + (e1 - e0) * T, n0 + (n1 - n0) * T, Z)
    h, w = img.shape[:2]
    u, v = u * (w / cam["w"]), v * (h / cam["h"])
    res = sample_bilinear(img, u, v)
    res[~ok] = 0
    return res


def draw_wall_outline(pil_img, cam, wall, z0, z1, color=(255, 0, 0), n=24):
    """Contour du mur (courbe : la distorsion est respectée) sur une copie de la photo, pour contrôle visuel."""
    from PIL import ImageDraw
    img = pil_img.copy()
    sx, sy = img.size[0] / cam["w"], img.size[1] / cam["h"]
    (e0, n0), (e1, n1) = wall_local(wall, cam)
    ts = np.linspace(0, 1, n)
    pts = []
    for e, nn, z in ([(e0 + (e1 - e0) * t, n0 + (n1 - n0) * t, z0) for t in ts] + [(e1, n1, z0 + (z1 - z0) * t) for t in ts]
                     + [(e1 + (e0 - e1) * t, n1 + (n0 - n1) * t, z1) for t in ts] + [(e0, n0, z1 + (z0 - z1) * t) for t in ts]):
        u, v, ok = project_enu(cam, e, nn, z)
        if bool(ok):
            pts.append((float(u) * sx, float(v) * sy))
    if len(pts) > 1:
        ImageDraw.Draw(img).line(pts + [pts[0]], fill=color, width=max(3, img.size[0] // 400))
    return img
