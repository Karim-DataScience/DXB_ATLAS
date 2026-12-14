import math

import route_planner as rp


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_only_buildings_taller_than_the_flight_altitude_block():
    g = rp.Grid(0, 0, 200, 200, 10.0)
    n = rp.rasterize(g, [(box(80, 80, 120, 120), 100.0), (box(10, 10, 30, 30), 20.0)], alt=45.0, margin=0.0)
    assert not g.is_free(*g.to_cell(100, 100)) and g.is_free(*g.to_cell(20, 20)) and n > 0           # la tour bloque, le petit bâtiment est survolé
    g2 = rp.Grid(0, 0, 200, 200, 10.0)
    assert rp.rasterize(g2, [(box(80, 80, 120, 120), 50.0)], alt=45.0, margin=0.0) > 0                # 50 m + 8 > 45 : bloque
    g3 = rp.Grid(0, 0, 200, 200, 10.0)
    assert rp.rasterize(g3, [(box(80, 80, 120, 120), 30.0)], alt=45.0, margin=0.0) == 0             # 30 + 8 <= 45 : libre


def test_margin_inflates_obstacles():
    g = rp.Grid(0, 0, 400, 400, 10.0)
    rp.rasterize(g, [(box(180, 180, 220, 220), 300.0)], alt=45.0, margin=30.0)
    assert not g.is_free(*g.to_cell(165, 200)) and g.is_free(*g.to_cell(130, 200))                   # 15 m du mur : bloqué ; 70 m : libre


def test_route_goes_around_a_wall_and_stays_free():
    wall = (box(95, -150, 105, 150), 200.0)
    bounds = (-50, -250, 250, 250)
    pts = rp.plan_route([wall], [(0.0, 0.0), (200.0, 0.0)], alt=40.0, bounds=bounds, cell=5.0, margin=15.0)
    assert math.dist(pts[0], (0, 0)) < 8 and math.dist(pts[-1], (200, 0)) < 8
    assert max(abs(p[1]) for p in pts) >= 150                                                          # doit contourner le mur (|y| > 150)
    g = rp.Grid(*bounds, 5.0)
    rp.rasterize(g, [wall], 40.0, 15.0)
    assert all(rp.segment_free(g, a, b) for a, b in zip(pts, pts[1:])) and len(pts) < 12              # simplifié et libre


def test_start_inside_a_tower_is_snapped_and_impossible_routes_raise():
    tower = (box(0, 0, 100, 100), 300.0)
    pts = rp.plan_route([tower], [(50.0, 50.0), (300.0, 50.0)], alt=40.0, bounds=(-100, -100, 400, 200), cell=5.0, margin=10.0)
    g = rp.Grid(-100, -100, 400, 200, 5.0)
    rp.rasterize(g, [tower], 40.0, 10.0)
    assert g.is_free(*g.to_cell(*pts[0]))
    ring = [(box(-200, -200, 500, -150), 300.0), (box(-200, 150, 500, 200), 300.0), (box(-200, -200, -150, 200), 300.0), (box(100, -200, 500, 200), 300.0)]
    try:
        rp.plan_route(ring, [(0.0, 0.0), (300.0, 0.0)], alt=40.0, bounds=(-250, -250, 550, 250), cell=10.0, margin=10.0)
    except ValueError as e:
        assert "passage" in str(e) or "libre" in str(e)
    else:
        raise AssertionError


def test_parse_points_mixes_names_and_coordinates():
    assert rp._parse_points("Marina 101; 250,-300 ;Princess Tower") == ["Marina 101", (250.0, -300.0), "Princess Tower"]
