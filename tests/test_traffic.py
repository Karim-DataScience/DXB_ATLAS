import math

import pytest

import traffic as tr


def test_lanes_make_one_lane_per_direction_and_drop_short_roads():
    lanes = tr.lanes_from_lines([[(0, 0), (100, 0)], [(0, 0), (10, 0)], [(5, 5)]])
    assert len(lanes) == 2 and lanes[0]["length"] == pytest.approx(100.0) and lanes[1]["pts"][0] == (100, 0)


def test_point_along_drives_on_the_right_with_the_right_heading_and_wraps():
    lane = tr.lanes_from_lines([[(0, 0), (100, 0)]])[0]
    x, y, h = tr.point_along(lane, 30.0)
    assert (x, y, h) == (pytest.approx(30.0), pytest.approx(-tr.LANE_OFFSET_M), pytest.approx(0.0))      # vers l'est, voie de droite = côté sud
    x2, y2, h2 = tr.point_along(tr.lanes_from_lines([[(0, 0), (100, 0)]])[1], 30.0)                      # sens retour : vers l'ouest, côté nord
    assert (x2, y2) == (pytest.approx(70.0), pytest.approx(tr.LANE_OFFSET_M)) and abs(abs(h2) - math.pi) < 1e-9
    assert tr.point_along(lane, 130.0)[0] == pytest.approx(30.0)                                           # boucle sur le tronçon


def test_point_along_follows_a_bend_and_changes_heading():
    lane = tr.lanes_from_lines([[(0, 0), (100, 0), (100, 100)]])[0]
    _, _, h_first = tr.point_along(lane, 50.0)
    x, y, h_second = tr.point_along(lane, 150.0)
    assert h_first == pytest.approx(0.0) and h_second == pytest.approx(math.pi / 2)
    assert x == pytest.approx(100.0 + tr.LANE_OFFSET_M) and y == pytest.approx(50.0)                        # vers le nord : la droite est l'est


def test_plan_cars_is_deterministic_dense_enough_and_capped():
    lanes = tr.lanes_from_lines([[(0, 0), (1000, 0)], [(0, 100), (1000, 100)]])
    a, b = tr.plan_cars(lanes, per_km=14.0, seed=5), tr.plan_cars(lanes, per_km=14.0, seed=5)
    assert a == b and a != tr.plan_cars(lanes, per_km=14.0, seed=6)
    assert 4 * 14 - 8 <= len(a) <= 4 * 14 + 8 or len(a) == 56                  # 4 voies de 1 km, ~14 voitures chacune
    assert len(tr.plan_cars(lanes, per_km=500.0, max_cars=40)) == 40
    assert all(0 <= c["s0"] <= 1000 and 7.0 <= c["speed"] <= 14.0 and 0 <= c["color"] < len(tr.CAR_COLORS) for c in a)


def test_car_state_moves_along_the_lane_at_its_speed():
    lanes = tr.lanes_from_lines([[(0, 0), (1000, 0)]])
    car = {"lane": 0, "s0": 100.0, "speed": 10.0, "color": 0}
    x0, _, _ = tr.car_state(car, lanes, 0.0)
    x5, _, _ = tr.car_state(car, lanes, 5.0)
    assert x0 == pytest.approx(100.0) and x5 == pytest.approx(150.0)
