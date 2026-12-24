import math

import numpy as np

import sunpos


def _sky(az, el, w=720, h=360):
    img = np.full((h, w, 3), 0.3, np.float32)
    col, row = int((0.5 - az / 360.0) * w) % w, int((0.5 + el / 180.0) * h)
    img[row - 1:row + 2, col - 1:col + 2] = 500.0
    return img


def test_finds_the_sun():
    for az, el in ((30.0, 48.0), (-120.0, 10.0), (100.0, 70.0)):
        got = sunpos.sun_direction(_sky(az, el))
        assert abs(got[0] - az) < 1.0 and abs(got[1] - el) < 1.0


def test_overcast_sky_has_no_sun():
    assert sunpos.sun_direction(np.full((36, 72, 3), 0.5, np.float32)) is None


def test_lamp_points_toward_the_sun_and_follows_sky_rotation():
    rx, _, rz = sunpos.lamp_rotation(30.0, 48.0, sky_rotation_deg=50.0)
    # axe +Z de la lampe après Rx puis Rz
    v = (math.sin(rx) * math.sin(rz), -math.sin(rx) * math.cos(rz), math.cos(rx))
    az, el = math.radians(30.0 - 50.0), math.radians(48.0)
    want = (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    assert max(abs(a - b) for a, b in zip(v, want)) < 1e-9
