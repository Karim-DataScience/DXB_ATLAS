r"""Carte SVG de la zone en mètres locaux (est, nord) pour lire les coordonnées des points de passage, avec aperçu de la trajectoire.

    python src\map_svg.py                                         # exports\map.svg : bâtiments, eau, grille tous les 250 m
    python src\map_svg.py --waypoints "Marina 101[0,-120]@60;..." # + trajectoire (vert = libre, rouge = traverse un bâtiment) et points numérotés

Ouvrir le .svg dans un navigateur (zoom illimité). Mêmes coordonnées que `--waypoints "est,nord@alt"` de blender\drone_scene.py.
"""
import html
import math

LABEL_MIN_HEIGHT = 150.0


def _bounds(rings):
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return min(xs), min(ys), max(xs), max(ys)


def _grey(h, hmax):
    v = int(235 - 150 * min(1.0, (h or 0.0) / max(hmax, 1.0)))
    return f"#{v:02x}{v:02x}{min(255, v + 8):02x}"


def svg_map(buildings, water, path=None, hits=(), waypoints=(), size=1600, step=250.0):
    """buildings : [{name, height, rings: [[(x, y), ...]]}] ; water : [[(x, y), ...]] ; path : [(x, y, z)] ; hits : noms de bâtiments traversés ;
    waypoints : [(x, y, z)]. Retourne le texte SVG (y vers le haut = nord)."""
    allr = [r for b in buildings for r in b["rings"]] + list(water)
    if not allr:
        raise ValueError("rien à dessiner")
    x0, y0, x1, y1 = _bounds(allr)
    scale = size / max(x1 - x0, 1.0)
    w, h = size, int((y1 - y0) * scale) + 1

    def px(x, y):
        return f"{(x - x0) * scale:.1f},{(y1 - y) * scale:.1f}"

    def ring(r):
        return " ".join(px(x, y) for x, y in r)

    hmax = max((b["height"] or 0.0 for b in buildings), default=1.0)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="sans-serif">',
           f'<rect width="{w}" height="{h}" fill="#f4f1ea"/>']
    for r in water:
        out.append(f'<polygon points="{ring(r)}" fill="#a9d3e8" stroke="none"/>')
    gx = math.ceil(x0 / step) * step
    while gx <= x1:
        major = abs(gx % (2 * step)) < 1e-6
        out.append(f'<line x1="{(gx - x0) * scale:.1f}" y1="0" x2="{(gx - x0) * scale:.1f}" y2="{h}" stroke="#999" stroke-opacity="{0.5 if major else 0.2}"/>')
        if major:
            out.append(f'<text x="{(gx - x0) * scale + 3:.1f}" y="12" font-size="11" fill="#555">E {gx:.0f}</text>')
        gx += step
    gy = math.ceil(y0 / step) * step
    while gy <= y1:
        major = abs(gy % (2 * step)) < 1e-6
        out.append(f'<line x1="0" y1="{(y1 - gy) * scale:.1f}" x2="{w}" y2="{(y1 - gy) * scale:.1f}" stroke="#999" stroke-opacity="{0.5 if major else 0.2}"/>')
        if major:
            out.append(f'<text x="3" y="{(y1 - gy) * scale - 3:.1f}" font-size="11" fill="#555">N {gy:.0f}</text>')
        gy += step
    hit = set(hits)
    for b in buildings:
        bad = b.get("name") in hit
        for r in b["rings"]:
            out.append(f'<polygon points="{ring(r)}" fill="{"#e55" if bad else _grey(b["height"], hmax)}" stroke="#333" stroke-width="{1.5 if bad else 0.4}"/>')
        if b.get("name") and ((b["height"] or 0.0) >= LABEL_MIN_HEIGHT or bad):
            cx = sum(p[0] for p in b["rings"][0]) / len(b["rings"][0])
            cy = sum(p[1] for p in b["rings"][0]) / len(b["rings"][0])
            out.append(f'<text x="{(cx - x0) * scale + 4:.1f}" y="{(y1 - cy) * scale - 4:.1f}" font-size="10" fill="#222">{html.escape(b["name"])} {b["height"]:.0f} m</text>')
    if path:
        out.append(f'<polyline points="{" ".join(px(x, y) for x, y, _ in path)}" fill="none" stroke="{"#d22" if hit else "#1a8"}" stroke-width="3" stroke-opacity="0.85"/>')
    for i, (x, y, z) in enumerate(waypoints, start=1):
        out.append(f'<circle cx="{(x - x0) * scale:.1f}" cy="{(y1 - y) * scale:.1f}" r="6" fill="#06c"/>')
        out.append(f'<text x="{(x - x0) * scale + 9:.1f}" y="{(y1 - y) * scale + 4:.1f}" font-size="12" font-weight="bold" fill="#06c">{i} ({x:.0f}, {y:.0f}) @{z:.0f} m</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    import argparse
    import json
    import os

    import dronepath
    import mesh3d
    import models
    from common import bbox, connect, load_config, path
    from logic import export_rows, scene_water
    ap = argparse.ArgumentParser()
    ap.add_argument("--waypoints", default="")
    ap.add_argument("--alt", type=float, default=90.0)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    cfg = load_config()
    b = bbox(cfg)
    lon0, lat0 = (b["west"] + b["east"]) / 2, (b["south"] + b["north"]) / 2
    con = connect(cfg)
    try:
        rows = export_rows(con)
        wat = scene_water(con, b["west"], b["south"], b["east"], b["north"])
    finally:
        con.close()
    buildings = [{"name": r[5], "height": r[2] or 0.0, "rings": [o for o, _ in mesh3d.polygons_from_geojson(r[4], lon0, lat0)]} for r in rows]
    buildings = [x for x in buildings if x["rings"]]
    water = [o for _, gj in wat for o, _ in mesh3d.polygons_from_geojson(gj, lon0, lat0)]
    pts, hits, wps = None, (), ()
    if a.waypoints:
        with open(path("exports", f"{cfg['area']}_buildings_index.json"), encoding="utf-8") as f:
            index = json.load(f)["buildings"]
        wps = dronepath.resolve_waypoints(dronepath.parse_waypoints(a.waypoints),
                                          lambda nm: (lambda x: (x["east_m"], x["north_m"], x["height_m"]) if x else None)(models.resolve_building(index, nm)), a.alt)
        pts = dronepath.travelling(wps, 300)
        hits = [n for n, _ in dronepath.collisions(pts, index)]
        print("Traverse :", ", ".join(hits) if hits else "aucun bâtiment")
    out = a.out or path("exports", "map.svg")
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg_map(buildings, water, pts, hits, wps))
    print(f"Carte écrite : {out} ({len(buildings)} bâtiments, {len(water)} polygones d'eau) : l'ouvrir dans un navigateur")
    if os.name == "nt":
        print(f"  start {out}")


if __name__ == "__main__":
    main()
