r"""Calcule un trajet de vol bas SANS collision entre des points (A* sur une grille, bâtiments gonflés d'une marge), puis le simplifie en points de passage.

    python src\route_planner.py --route "Marina 101;Princess Tower" --alt 45
    python src\route_planner.py --route "250,-300;400,600" --alt 60 --margin 30

Seuls les bâtiments dont le toit dépasse l'altitude de vol (moins 8 m) bloquent : on survole les petits, on contourne les tours. Affiche la ligne `--waypoints` à coller dans
blender\drone_scene.py, et écrit exports\map.svg (vert = libre). Départ et arrivée tombant dans un bâtiment sont ramenés à la case libre la plus proche.
"""
import heapq
import math

VERTICAL_CLEARANCE = 8.0


def _inside(x, y, ring):
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


class Grid:
    def __init__(self, x0, y0, x1, y1, cell):
        self.x0, self.y0, self.cell = x0, y0, cell
        self.nx, self.ny = int((x1 - x0) / cell) + 1, int((y1 - y0) / cell) + 1
        self.blocked = bytearray(self.nx * self.ny)

    def to_cell(self, x, y):
        return int((x - self.x0) / self.cell), int((y - self.y0) / self.cell)

    def to_xy(self, i, j):
        return self.x0 + (i + 0.5) * self.cell, self.y0 + (j + 0.5) * self.cell

    def is_free(self, i, j):
        return 0 <= i < self.nx and 0 <= j < self.ny and not self.blocked[j * self.nx + i]


def rasterize(grid, rings_heights, alt, margin):
    """Marque comme bloquées les cases occupées (ou à moins de `margin` m) par un bâtiment dont le toit dépasse alt - VERTICAL_CLEARANCE."""
    solid = bytearray(grid.nx * grid.ny)
    for ring, h in rings_heights:
        if h + VERTICAL_CLEARANCE <= alt:
            continue
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        i0, j0 = grid.to_cell(min(xs), min(ys))
        i1, j1 = grid.to_cell(max(xs), max(ys))
        for j in range(max(0, j0), min(grid.ny - 1, j1) + 1):
            for i in range(max(0, i0), min(grid.nx - 1, i1) + 1):
                x, y = grid.to_xy(i, j)
                if _inside(x, y, ring):
                    solid[j * grid.nx + i] = 1
    r = int(math.ceil(margin / grid.cell))
    offsets = [(di, dj) for di in range(-r, r + 1) for dj in range(-r, r + 1) if math.hypot(di, dj) * grid.cell <= margin + grid.cell * 0.5]
    for j in range(grid.ny):
        row = j * grid.nx
        for i in range(grid.nx):
            if solid[row + i]:
                for di, dj in offsets:
                    a, b = i + di, j + dj
                    if 0 <= a < grid.nx and 0 <= b < grid.ny:
                        grid.blocked[b * grid.nx + a] = 1
    return sum(grid.blocked)


def nearest_free(grid, i, j, max_cells=60):
    """Case libre la plus proche (anneaux croissants) ; None si aucune à moins de max_cells."""
    i = min(max(i, 0), grid.nx - 1)
    j = min(max(j, 0), grid.ny - 1)
    if grid.is_free(i, j):
        return i, j
    for r in range(1, max_cells + 1):
        best = None
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                if max(abs(di), abs(dj)) != r or not grid.is_free(i + di, j + dj):
                    continue
                d = math.hypot(di, dj)
                if best is None or d < best[0]:
                    best = (d, i + di, j + dj)
        if best:
            return best[1], best[2]
    return None


def astar(grid, start, goal):
    """Chemin de cases (8 voisins) de start à goal, ou None."""
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]

    def h(c):
        dx, dy = abs(c[0] - goal[0]), abs(c[1] - goal[1])
        return (dx + dy) + (1.4142 - 2) * min(dx, dy)

    openq = [(h(start), 0.0, start)]
    came, g = {start: None}, {start: 0.0}
    while openq:
        _, gc, cur = heapq.heappop(openq)
        if cur == goal:
            path = []
            while cur is not None:
                path.append(cur)
                cur = came[cur]
            return path[::-1]
        if gc > g[cur]:
            continue
        for di, dj, cost in moves:
            n = (cur[0] + di, cur[1] + dj)
            if not grid.is_free(*n):
                continue
            if di and dj and not (grid.is_free(cur[0] + di, cur[1]) and grid.is_free(cur[0], cur[1] + dj)):      # pas de diagonale « à travers » un coin
                continue
            ng = gc + cost
            if ng < g.get(n, 1e18):
                g[n], came[n] = ng, cur
                heapq.heappush(openq, (ng + h(n), ng, n))
    return None


def segment_free(grid, a, b):
    n = max(1, int(math.dist(a, b) / (grid.cell * 0.5)))
    return all(grid.is_free(*grid.to_cell(a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n)) for t in range(n + 1))


def simplify(points, grid, tolerance):
    """Douglas-Peucker ; un point est conservé si le segment simplifié traverserait une case bloquée (le résultat reste libre)."""
    if len(points) < 3:
        return list(points)
    a, b = points[0], points[-1]
    dmax, k = 0.0, 0
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    L = math.hypot(bx - ax, by - ay) or 1e-9
    for i in range(1, len(points) - 1):
        d = abs((by - ay) * points[i][0] - (bx - ax) * points[i][1] + bx * ay - by * ax) / L
        if d > dmax:
            dmax, k = d, i
    if dmax > tolerance or not segment_free(grid, a, b):
        return simplify(points[:k + 1], grid, tolerance)[:-1] + simplify(points[k:], grid, tolerance)
    return [a, b]


def plan_route(rings_heights, waypoints_xy, alt, bounds, cell=8.0, margin=25.0, tolerance=14.0):
    """Trajet libre passant par les waypoints_xy [(x, y), ...] : retourne [(x, y)] simplifié. Lève ValueError si un tronçon est impossible."""
    g = Grid(bounds[0], bounds[1], bounds[2], bounds[3], cell)
    rasterize(g, rings_heights, alt, margin)
    cells = []
    for x, y in waypoints_xy:
        c = nearest_free(g, *g.to_cell(x, y))
        if c is None:
            raise ValueError(f"aucune case libre près de ({x:.0f}, {y:.0f}) à {alt:.0f} m : baisser la marge ou monter l'altitude")
        cells.append(c)
    out = []
    for a, b in zip(cells, cells[1:]):
        path = astar(g, a, b)
        if path is None:
            raise ValueError(f"aucun passage entre {g.to_xy(*a)} et {g.to_xy(*b)} à {alt:.0f} m : monter l'altitude ou réduire la marge")
        pts = simplify([g.to_xy(*c) for c in path], g, tolerance)
        out.extend(pts if not out else pts[1:])
    return out


def main():
    import argparse
    import json

    import dronepath
    import map_svg
    import mesh3d
    import models
    from common import bbox, connect, load_config, path
    from logic import export_rows, scene_water
    ap = argparse.ArgumentParser()
    ap.add_argument("--route", required=True, help="points séparés par ; : nom de bâtiment ou est,nord (mètres)")
    ap.add_argument("--alt", type=float, default=45.0)
    ap.add_argument("--margin", type=float, default=25.0, help="distance mini (m) aux tours")
    ap.add_argument("--cell", type=float, default=8.0)
    a = ap.parse_args()
    cfg = load_config()
    b = bbox(cfg)
    lon0, lat0 = (b["west"] + b["east"]) / 2, (b["south"] + b["north"]) / 2
    with open(path("exports", f"{cfg['area']}_buildings_index.json"), encoding="utf-8") as f:
        index = json.load(f)["buildings"]
    look = lambda nm: (lambda x: (x["east_m"], x["north_m"], x["height_m"]) if x else None)(models.resolve_building(index, nm))     # noqa: E731
    wps = dronepath.resolve_waypoints([(w, None) for w in _parse_points(a.route)], look, a.alt)
    con = connect(cfg)
    try:
        rows = export_rows(con)
        wat = scene_water(con, b["west"], b["south"], b["east"], b["north"])
    finally:
        con.close()
    rings, buildings = [], []
    for r in rows:
        rs = [o for o, _ in mesh3d.polygons_from_geojson(r[4], lon0, lat0)]
        for ring in rs:
            rings.append((ring, r[2] or 6.0))
        if rs:
            buildings.append({"name": r[5], "height": r[2] or 6.0, "rings": rs})
    water = [o for _, gj in wat for o, _ in mesh3d.polygons_from_geojson(gj, lon0, lat0)]
    xs = [p[0] for ring, _ in rings for p in ring]
    ys = [p[1] for ring, _ in rings for p in ring]
    bounds = (min(xs) - 200, min(ys) - 200, max(xs) + 200, max(ys) + 200)
    pts = plan_route(rings, [(w[0], w[1]) for w in wps], a.alt, bounds, a.cell, a.margin)
    line = ";".join(f"{x:.0f},{y:.0f}@{a.alt:.0f}" for x, y in pts)
    full = dronepath.travelling([(x, y, a.alt) for x, y in pts], 300)
    hits = dronepath.collisions(full, index)
    print(f"Trajet : {len(pts)} points, {sum(math.dist(p, q) for p, q in zip(pts, pts[1:])):.0f} m à {a.alt:.0f} m ; traverse : {', '.join(n for n, _ in hits) if hits else 'aucun bâtiment'}")
    print(f'\n--waypoints "{line}"')
    out = path("exports", "map.svg")
    with open(out, "w", encoding="utf-8") as f:
        f.write(map_svg.svg_map(buildings, water, full, [n for n, _ in hits], [(x, y, a.alt) for x, y in pts]))
    print(f"\nCarte : {out}")


def _parse_points(text):
    """« A;250,-300;B » -> ['A', (250.0, -300.0), 'B']."""
    import re
    out = []
    for tok in (t.strip() for t in text.split(";") if t.strip()):
        m = re.match(r"^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$", tok)
        out.append((float(m.group(1)), float(m.group(2))) if m else tok)
    return out


if __name__ == "__main__":
    main()
