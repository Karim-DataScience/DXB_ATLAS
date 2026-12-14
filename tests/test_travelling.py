import math

import dronepath as dp


def test_parse_waypoints_accepts_names_coordinates_and_altitudes():
    got = dp.parse_waypoints("Marina 101@120 ; 430.5, 684 @60 ; Princess Tower")
    assert got == [("Marina 101", 120.0), ((430.5, 684.0), 60.0), ("Princess Tower", None)]
    for bad in ("seul", "A@x;B", "A@1;B", "A@9999;B"):
        try:
            dp.parse_waypoints(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_resolve_waypoints_uses_default_altitude_and_refuses_unknown_names():
    look = {"A": (10.0, 20.0, 100.0)}.get
    pts = dp.resolve_waypoints(dp.parse_waypoints("A;50,60@30"), look, 90.0)
    assert pts == [(10.0, 20.0, 90.0), (50.0, 60.0, 30.0)]
    try:
        dp.resolve_waypoints(dp.parse_waypoints("A;Z"), look, 90.0)
    except ValueError as e:
        assert "Z" in str(e)
    else:
        raise AssertionError


def test_travelling_passes_through_waypoints_with_constant_speed_and_eased_ends():
    wp = [(0.0, 0.0, 50.0), (100.0, 0.0, 60.0), (200.0, 100.0, 80.0)]
    spline = dp.catmull_rom(wp)
    for w in wp:
        assert min(math.dist(w, q) for q in spline) < 1.0                       # la spline passe par les points
    pts = dp.travelling(wp, 101, ease=False)
    steps = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    assert len(pts) == 101 and max(steps) / min(steps) < 1.15                   # vitesse quasi constante
    eased = dp.travelling(wp, 101, ease=True)
    e = [math.dist(a, b) for a, b in zip(eased, eased[1:])]
    assert e[0] < 0.2 * max(e) and e[-1] < 0.2 * max(e) and eased[0] == wp[0] and math.dist(eased[-1], wp[-1]) < 1e-6


def test_look_ahead_points_forward_downward_and_extends_past_the_end():
    pts = [(float(x), 0.0, 100.0) for x in range(0, 1001, 10)]
    tx, ty, tz = dp.look_ahead(pts, 0, dist=200.0, pitch_deg=10.0)
    assert abs(tx - 200.0) < 1e-9 and ty == 0.0 and abs(tz - (100.0 - 200.0 * math.tan(math.radians(10.0)))) < 1e-9
    end = dp.look_ahead(pts, len(pts) - 1, dist=200.0, pitch_deg=0.0)
    assert abs(end[0] - 1200.0) < 1e-6 and dp.look_ahead(pts, 0, dist=5000.0, pitch_deg=60.0)[2] == 2.0     # jamais sous le sol


def test_collisions_lists_buildings_the_path_goes_through():
    index = [{"name": "Tour A", "east_m": 100.0, "north_m": 0.0, "radius_m": 20.0, "height_m": 200.0},
             {"name": "Tour B", "east_m": 100.0, "north_m": 500.0, "radius_m": 20.0, "height_m": 200.0},
             {"name": "Basse", "east_m": 300.0, "north_m": 0.0, "radius_m": 20.0, "height_m": 30.0}]
    pts = [(float(x), 0.0, 80.0) for x in range(0, 400, 5)]
    got = dp.collisions(pts, index)
    assert [n for n, _ in got] == ["Tour A"] and got[0][1] == 80.0 - 200.0         # Basse (30 m) est survolée, Tour B est loin


def test_waypoint_offsets_move_the_point_beside_the_building():
    got = dp.parse_waypoints("Marina 101[0,-120]@60 ; Princess Tower [ 15.5 , 30 ]")
    assert got == [(("Marina 101", 0.0, -120.0), 60.0), (("Princess Tower", 15.5, 30.0), None)]
    pts = dp.resolve_waypoints(got, {"Marina 101": (100.0, 200.0, 400.0), "Princess Tower": (0.0, 0.0, 414.0)}.get, 90.0)
    assert pts == [(100.0, 80.0, 60.0), (15.5, 30.0, 90.0)]
    try:
        dp.resolve_waypoints([(("Inconnu", 1.0, 1.0), None)], lambda n: None, 90.0)
    except ValueError as e:
        assert "Inconnu" in str(e)
    else:
        raise AssertionError
