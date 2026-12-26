import rooftops

SQUARE = [(0.0, 0.0), (30.0, 0.0), (30.0, 30.0), (0.0, 30.0)]


def test_low_or_small_roofs_are_left_flat():
    assert rooftops.details(SQUARE, [], 5.0) == ([], [])
    assert rooftops.details([(0, 0), (8, 0), (8, 8), (0, 8)], [], 30.0) == ([], [])


def test_details_stay_inside_the_footprint_and_above_the_roof():
    verts, tris = rooftops.details(SQUARE, [], 30.0)
    assert tris and max(max(t) for t in tris) < len(verts)
    assert all(-1e-9 <= x <= 30 + 1e-9 and -1e-9 <= y <= 30 + 1e-9 for x, y, _ in verts)
    assert all(30.0 <= z <= 30.0 + 2.2 for _, _, z in verts)


def test_deterministic_and_independent_of_ring_direction():
    assert rooftops.details(SQUARE, [], 30.0) == rooftops.details(SQUARE, [], 30.0)
    assert len(rooftops.details(list(reversed(SQUARE)), [], 30.0)[1]) >= 24


def test_no_unit_in_a_courtyard():
    hole = [(8.0, 8.0), (8.0, 22.0), (22.0, 22.0), (22.0, 8.0)]
    verts, _ = rooftops.details(SQUARE, [hole], 30.0)
    assert not any(9 < x < 21 and 9 < y < 21 for x, y, _ in verts)
