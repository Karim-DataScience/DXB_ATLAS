"""Couches d'environnement de la scène 3D (sol, eau, routes, arbres) : fonctions pures, testées hors ligne.

Elles ajoutent des maillages (clé -> mesh3d.Mesh) à côté des bâtiments LoD1 ; mêmes mètres locaux, mêmes conventions que mesh3d.
Altitudes de pose volontairement espacées de quelques décimètres (sol -0,30 ; eau 0 ; sentiers 0,20 ; routes 0,35 à 0,55) : des couches
quasi coplanaires scintillent (z-fighting) vues de loin en drone. Pas de terrain (sol plat), pas de ponts ni d'échangeurs à étages (routes à plat).
"""
import json
import math

import mesh3d

ROAD_WIDTH_M = {"motorway": 14.0, "trunk": 12.0, "primary": 10.0, "secondary": 8.0, "tertiary": 7.0, "unclassified": 6.0, "residential": 6.0,
                "living_street": 5.0, "service": 4.0, "track": 3.0, "pedestrian": 4.0, "footway": 2.5, "steps": 2.0, "path": 2.5, "cycleway": 2.5,
                "bridleway": 2.5, "unknown": 5.0}
PATH_CLASSES = {"pedestrian", "footway", "steps", "path", "cycleway", "bridleway", "track"}
ROAD_RANK = {"motorway": 4, "trunk": 4, "primary": 3, "secondary": 2, "tertiary": 1}
Z_GROUND, Z_WATER, Z_PATH, Z_ROAD = -0.30, 0.0, 0.20, 0.35
Z_LAND = {"urban": -0.25, "beach": -0.20, "plaza": -0.15, "grass": -0.10}       # sous l'eau (0.0), au-dessus du sol ; l'herbe recouvre une plage ou une place qui la chevauche
WATER_LINE_WIDTH_M = 20.0
MAX_POLY_VERTICES = 4000


def lines_from_geojson(geom, lon0, lat0):
    """GeoJSON LineString / MultiLineString -> liste de polylignes [(x, y), ...] en mètres locaux (>= 2 points distincts)."""
    if isinstance(geom, str):
        geom = json.loads(geom)
    if not geom:
        return []
    if geom.get("type") == "GeometryCollection":
        return [ln for g in geom.get("geometries", []) for ln in lines_from_geojson(g, lon0, lat0)]
    kind, c = geom.get("type"), geom.get("coordinates")
    parts = [c] if kind == "LineString" else c if kind == "MultiLineString" else []
    out = []
    for part in parts:
        pts = mesh3d._clean([mesh3d.to_local(p[0], p[1], lon0, lat0) for p in part])
        if len(pts) >= 2:
            out.append(pts)
    return out


def ribbon(points, width, z, miter_limit=2.0):
    """Ruban de largeur `width` le long d'une polyligne. Retourne (sommets 3D, triangles) orientés vers le haut. Biseau limité aux angles vifs."""
    pts = mesh3d._clean(points)
    n = len(pts)
    if n < 2:
        return [], []
    segs = []
    for i in range(n - 1):
        dx, dy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        ln = math.hypot(dx, dy)
        segs.append((-dy / ln, dx / ln) if ln > 1e-9 else (0.0, 0.0))
    h = width / 2.0
    verts, norms = [], []
    for i in range(n):
        a = segs[max(i - 1, 0)]
        b = segs[min(i, n - 2)]
        nx, ny = a[0] + b[0], a[1] + b[1]
        ln = math.hypot(nx, ny)
        if ln < 1e-9:                                   # demi-tour : on garde la normale du segment sortant
            nx, ny = b
        else:
            nx, ny = nx / ln, ny / ln
            cos_half = max(nx * b[0] + ny * b[1], 1e-6)
            scale = min(1.0 / cos_half, miter_limit)
            nx, ny = nx * scale, ny * scale
        norms.append((nx, ny))
    for (x, y), (nx, ny) in zip(pts, norms):
        verts.append((x + nx * h, y + ny * h, z))       # gauche
        verts.append((x - nx * h, y - ny * h, z))       # droite
    tris = []
    for i in range(n - 1):
        l0, r0, l1, r1 = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        tris += [(l0, r0, r1), (l0, r1, l1)]
    return verts, tris


def flat_polygon(outer, holes, z):
    """Polygone plat à l'altitude z, vu d'en haut (eau, sol). Retourne (sommets 3D, triangles, ok)."""
    poly, tris, ok = mesh3d.triangulate(outer, holes)
    return [(x, y, z) for x, y in poly], tris, ok


def tree(x, y, height=7.0, crown_radius=2.2):
    """Arbre low-poly (tronc prismatique + couronne en bipyramide à 6 pans) : ~ 28 triangles. Retourne (sommets, triangles) du tronc, puis de la couronne."""
    r = 0.25
    trunk_v, trunk_t, _ = mesh3d.extrude([(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)], [], height * 0.45)
    zc, zb, zt = height * 0.62, height * 0.30, height
    ring = [(x + crown_radius * math.cos(2 * math.pi * i / 6), y + crown_radius * math.sin(2 * math.pi * i / 6), zc) for i in range(6)]
    cv = ring + [(x, y, zt), (x, y, zb)]
    ct = []
    for i in range(6):
        j = (i + 1) % 6
        ct.append((i, j, 6))                            # haut : normale vers l'extérieur
        ct.append((j, i, 7))                            # bas
    return (trunk_v, trunk_t), (cv, ct)


def palm(x, y, height=9.0, yaw=0.0, fronds=7):
    """Palmier low-poly : tronc effilé à 5 pans + `fronds` palmes retombantes (lames doubles faces), ~ 40 triangles. Retourne (sommets, triangles) du tronc, puis du feuillage."""
    n = 5
    r0, r1, top = 0.30, 0.16, height * 0.92
    tv = [(x + r0 * math.cos(2 * math.pi * i / n), y + r0 * math.sin(2 * math.pi * i / n), 0.0) for i in range(n)]
    tv += [(x + r1 * math.cos(2 * math.pi * i / n), y + r1 * math.sin(2 * math.pi * i / n), top) for i in range(n)]
    tt = []
    for i in range(n):
        j = (i + 1) % n
        tt += [(i, j, n + j), (i, n + j, n + i)]
    length, width = height * 0.42, height * 0.07
    cv, ct = [], []
    for k in range(fronds):
        a = yaw + 2 * math.pi * k / fronds
        dx, dy = math.cos(a), math.sin(a)
        sx, sy = -dy * width, dx * width
        b = len(cv)
        cv += [(x, y, top), (x + dx * length * 0.55 + sx, y + dy * length * 0.55 + sy, top + 0.35), (x + dx * length, y + dy * length, top - length * 0.35),
               (x + dx * length * 0.55 - sx, y + dy * length * 0.55 - sy, top + 0.35)]
        ct += [(b, b + 1, b + 2), (b, b + 2, b + 3), (b, b + 2, b + 1), (b, b + 3, b + 2)]       # dessus puis dessous : visible des deux côtés
    return (tv, tt), (cv, ct)


def build_scattered(meshes, items):
    """items : [{x, y, kind, height, radius, yaw}] en mètres locaux (voir scatter.plan_trees). Palmiers et arbres dans les maillages `trunk` et `tree`."""
    trunk, crown = _mesh(meshes, "trunk"), _mesh(meshes, "tree")
    counts = {"palm": 0, "tree": 0}
    for it in items:
        if it["kind"] == "palm":
            (tv, tt), (cv, ct) = palm(it["x"], it["y"], it["height"], it["yaw"])
        else:
            (tv, tt), (cv, ct) = tree(it["x"], it["y"], it["height"], it["radius"])
        trunk.add(tv, tt)
        crown.add(cv, ct)
        counts[it["kind"]] += 1
    return {"scattered_palms": counts["palm"], "scattered_trees": counts["tree"]}


def _mesh(meshes, key):
    return meshes.setdefault(key, mesh3d.Mesh())


def build_ground(meshes, extent, margin=300.0, z=Z_GROUND):
    """Grand quadrilatère de sol sous toute la scène. `extent` = (xmin, ymin, xmax, ymax) en mètres locaux."""
    x0, y0, x1, y1 = extent[0] - margin, extent[1] - margin, extent[2] + margin, extent[3] + margin
    _mesh(meshes, "ground").add([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2), (0, 2, 3)])
    return {"ground_extent_m": [round(x1 - x0), round(y1 - y0)]}


def build_water(meshes, features, lon0, lat0):
    """features : (id, GeoJSON). Polygones plats ; lignes (rivières, canaux) en rubans de 20 m. Retourne des métriques."""
    m = {"water_polygons": 0, "water_lines": 0, "water_skipped": 0, "water_triangulation_failures": 0}
    mesh = _mesh(meshes, "water")
    for _id, gj in features:
        for outer, holes in mesh3d.polygons_from_geojson(gj, lon0, lat0):
            if len(outer) + sum(len(h) for h in holes) > MAX_POLY_VERTICES:
                m["water_skipped"] += 1
                continue
            v, t, ok = flat_polygon(outer, holes, Z_WATER)
            mesh.add(v, t)
            m["water_polygons"] += 1
            m["water_triangulation_failures"] += int(not ok)
        for line in lines_from_geojson(gj, lon0, lat0):
            v, t = ribbon(line, WATER_LINE_WIDTH_M, Z_WATER)
            mesh.add(v, t)
            m["water_lines"] += 1
    return m


# Usage du sol Overture -> trois types dessinés (le reste du sol reste « ground »). Sous-types / classes d'après le schéma Overture (land_use, land) : À VÉRIFIER sur les
# données réelles (reports/land_used.csv liste ce qui est retenu).
LAND_GRASS_SUBTYPES = {"grass", "park", "golf", "forest"}
LAND_GRASS_CLASSES = {"grass", "park", "garden", "golf_course", "village_green", "meadow", "recreation_ground", "playground", "pitch", "wood", "forest"}
LAND_BEACH_SUBTYPES = {"sand", "desert"}
LAND_BEACH_CLASSES = {"beach", "sand", "dune", "desert", "beach_resort", "shingle"}
LAND_PLAZA_SUBTYPES = {"pedestrian"}
LAND_PLAZA_CLASSES = {"pedestrian", "plaza", "square"}
LAND_URBAN_SUBTYPES = {"residential", "developed", "education", "entertainment"}          # zones bâties : béton gris plutôt que sable (les chantiers, `construction`, restent du sol nu)


def land_kind(subtype, cls):
    """'grass' | 'beach' | 'plaza' | 'urban' | None selon le sous-type et la classe Overture (minuscules)."""
    st, c = (subtype or "").lower(), (cls or "").lower()
    if st in LAND_PLAZA_SUBTYPES or c in LAND_PLAZA_CLASSES:
        return "plaza"
    if st in LAND_BEACH_SUBTYPES or c in LAND_BEACH_CLASSES:
        return "beach"
    if st in LAND_GRASS_SUBTYPES or c in LAND_GRASS_CLASSES:
        return "grass"
    if st in LAND_URBAN_SUBTYPES:
        return "urban"
    return None


def build_land(meshes, features, lon0, lat0):
    """features : (id, sous-type, classe, GeoJSON). Polygones plats par type (beach, plaza, grass) ; types inconnus ignorés. Retourne des métriques."""
    m = {"land_polygons": {}, "land_ignored": 0, "land_skipped": 0, "land_triangulation_failures": 0}
    for _id, subtype, cls, gj in features:
        kind = land_kind(subtype, cls)
        if kind is None:
            m["land_ignored"] += 1
            continue
        mesh = _mesh(meshes, kind)
        for outer, holes in mesh3d.polygons_from_geojson(gj, lon0, lat0):
            if len(outer) + sum(len(h) for h in holes) > MAX_POLY_VERTICES:
                m["land_skipped"] += 1
                continue
            v, t, ok = flat_polygon(outer, holes, Z_LAND[kind])
            mesh.add(v, t)
            m["land_polygons"][kind] = m["land_polygons"].get(kind, 0) + 1
            m["land_triangulation_failures"] += int(not ok)
    return m


def build_roads(meshes, features, lon0, lat0):
    """features : (id, classe, GeoJSON). Rubans de largeur selon la classe ; sentiers et routes sur deux matériaux. Retourne des métriques."""
    m = {"road_segments": 0, "path_segments": 0, "road_by_class": {}}
    for _id, cls, gj in features:
        cls = cls or "unknown"
        is_path = cls in PATH_CLASSES
        z = Z_PATH if is_path else Z_ROAD + 0.05 * ROAD_RANK.get(cls, 0)
        mesh = _mesh(meshes, "path" if is_path else "road")
        for line in lines_from_geojson(gj, lon0, lat0):
            v, t = ribbon(line, ROAD_WIDTH_M.get(cls, ROAD_WIDTH_M["unknown"]), z)
            if t:
                mesh.add(v, t)
                m["path_segments" if is_path else "road_segments"] += 1
                m["road_by_class"][cls] = m["road_by_class"].get(cls, 0) + 1
    return m


SIDEWALK_CLASSES = {"primary", "secondary", "tertiary", "residential", "unclassified", "living_street"}
SIDEWALK_WIDTH_M = 2.5
Z_SIDEWALK = 0.15                     # sous les sentiers OSM (0.20) : un trottoir cartographié reste visible par-dessus, et sous toutes les routes (>= 0.35)
MARK_CLASSES = {"primary", "secondary", "tertiary"}
MARK_WIDTH_M, MARK_DASH_M, MARK_GAP_M, MARK_END_MARGIN_M, Z_MARK_OFFSET = 0.18, 3.0, 6.0, 8.0, 0.03


def dash_segments(line, dash=MARK_DASH_M, gap=MARK_GAP_M, end_margin=MARK_END_MARGIN_M):
    """Tirets le long d'une polyligne : liste de polylignes [(x, y), ...] de longueur `dash` espacées de `gap`, en laissant `end_margin` m libres à chaque extrémité (carrefours).
    Un tiret qui franchit un sommet suit la courbe. Polyligne trop courte : liste vide."""
    pts = mesh3d._clean(line)
    if len(pts) < 2:
        return []
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]

    def at(d):
        for i in range(len(pts) - 1):
            if cum[i + 1] >= d - 1e-9:
                t = 0.0 if cum[i + 1] == cum[i] else (d - cum[i]) / (cum[i + 1] - cum[i])
                return i, (pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), pts[i][1] + t * (pts[i + 1][1] - pts[i][1]))
        return len(pts) - 2, pts[-1]

    out, d = [], end_margin
    while d + dash <= total - end_margin + 1e-9:
        i0, p0 = at(d)
        i1, p1 = at(d + dash)
        poly = [p0] + [pts[k] for k in range(i0 + 1, i1 + 1)] + [p1]
        if len(poly) >= 2:
            out.append(poly)
        d += dash + gap
    return out


def build_road_details(meshes, features, lon0, lat0, sidewalk_m=SIDEWALK_WIDTH_M):
    """Détails plausibles des routes (aucune donnée source : à lire comme du décor) : trottoirs de `sidewalk_m` de chaque côté des routes urbaines (dans le maillage `path`, mêmes dalles que les sentiers,
    sous les routes et sous les sentiers cartographiés) et tirets blancs axiaux sur les routes primaires à tertiaires. features : (id, classe, GeoJSON)."""
    m = {"sidewalk_segments": 0, "marking_dashes": 0}
    for _id, cls, gj in features:
        cls = cls or "unknown"
        width = ROAD_WIDTH_M.get(cls, ROAD_WIDTH_M["unknown"])
        for line in lines_from_geojson(gj, lon0, lat0):
            if cls in SIDEWALK_CLASSES:
                v, t = ribbon(line, width + 2.0 * sidewalk_m, Z_SIDEWALK)
                if t:
                    _mesh(meshes, "path").add(v, t)
                    m["sidewalk_segments"] += 1
            if cls in MARK_CLASSES:
                z = Z_ROAD + 0.05 * ROAD_RANK.get(cls, 0) + Z_MARK_OFFSET
                for poly in dash_segments(line):
                    v, t = ribbon(poly, MARK_WIDTH_M, z)
                    if t:
                        _mesh(meshes, "marking").add(v, t)
                        m["marking_dashes"] += 1
    return m


def build_trees(meshes, points, lon0, lat0, height=7.0, crown_radius=2.2):
    """points : (lon, lat). Un arbre low-poly par point."""
    trunk, crown = _mesh(meshes, "trunk"), _mesh(meshes, "tree")
    n = 0
    for lon, lat in points:
        x, y = mesh3d.to_local(lon, lat, lon0, lat0)
        (tv, tt), (cv, ct) = tree(x, y, height, crown_radius)
        trunk.add(tv, tt)
        crown.add(cv, ct)
        n += 1
    return {"trees": n}


def thin_ring(outer, min_step=0.8, max_points=60):
    """Empreinte allégée pour l'index : sans point de fermeture dupliqué, sommets à moins de `min_step` m du précédent retirés, au plus `max_points` ; arrondie à 0,1 m."""
    pts = [tuple(p[:2]) for p in outer]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    kept = []
    for p in pts:
        if not kept or math.hypot(p[0] - kept[-1][0], p[1] - kept[-1][1]) >= min_step:
            kept.append(p)
    if len(kept) > max_points:
        k = math.ceil(len(kept) / max_points)
        kept = kept[::k]
    return [[round(x, 1), round(y, 1)] for x, y in kept]


def landmarks(rows, lon0, lat0, top=20):
    """Repères pour les plans de drone : les `top` bâtiments les plus hauts avec centre (est, nord) en mètres, hauteur utilisée, rayon d'emprise.
    rows : (id, nom, classe, hauteur utilisée, source, GeoJSON). Les coordonnées sont celles de Blender (est, nord, haut) après import glTF."""
    out = []
    for _id, name, cls, h, src, gj in sorted(rows, key=lambda r: -r[3])[:top]:                       # top = len(rows) pour tout garder
        polys = mesh3d.polygons_from_geojson(gj, lon0, lat0)
        if not polys:
            continue
        outer = polys[0][0]
        cx = sum(p[0] for p in outer) / len(outer)
        cy = sum(p[1] for p in outer) / len(outer)
        out.append({"id": _id, "name": name or "", "class": cls, "height_m": round(h, 1), "height_source": src,
                    "east_m": round(cx, 1), "north_m": round(cy, 1), "radius_m": round(max(math.hypot(p[0] - cx, p[1] - cy) for p in outer), 1),
                    "ring_m": thin_ring(outer)})
    return out
