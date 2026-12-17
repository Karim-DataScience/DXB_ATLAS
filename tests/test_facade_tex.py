import math

import pytest

import facade_tex as ft

LON0, LAT0 = 55.14, 25.08
KX, KY = 111320.0 * math.cos(math.radians(LAT0)), 110574.0


def ll(x, y):
    return (LON0 + x / KX, LAT0 + y / KY)


def square(ccw=True):
    pts = [ll(0, 0), ll(20, 0), ll(20, 20), ll(0, 20)]
    return pts if ccw else pts[::-1]


def south_wall(ccw=True):
    ws = ft.walls(square(ccw))
    return min(ws, key=lambda w: w["normal"][1])         # normale la plus tournée vers le sud


@pytest.mark.parametrize("ccw", [True, False])
def test_walls_normals_point_outward_whatever_the_ring_orientation(ccw):
    ws = ft.walls(square(ccw))
    assert len(ws) == 4
    for w in ws:
        mid = [(a + b) / 2 for a, b in zip(w["p0"], w["p1"])]
        mx, my = ft.to_local(mid[0], mid[1], *ll(10, 10))
        assert mx * w["normal"][0] + my * w["normal"][1] > 0       # milieu du mur du côté de la normale, vu du centre


def test_short_walls_are_dropped():
    pts = [ll(0, 0), ll(20, 0), ll(20, 3), ll(0, 3)]
    assert len(ft.walls(pts, min_len=6)) == 2


@pytest.mark.parametrize("ccw", [True, False])
def test_p0_is_left_of_p1_seen_from_outside(ccw):
    w = south_wall(ccw)
    x0, _ = ft.to_local(*w["p0"], *ll(10, 0))
    x1, _ = ft.to_local(*w["p1"], *ll(10, 0))
    assert x0 < x1                                  # regardé du sud vers le nord : l'ouest est à gauche


def test_outer_ring_drops_closing_point_and_holes():
    ring = square() + [square()[0]] + [ll(5, 5), ll(6, 5), ll(6, 6), ll(5, 5)]
    assert ft.outer_ring(ring) == square()


def test_score_prefers_facing_close_and_rejects_back_side():
    w = south_wall()
    cam = ll(10, -30)                                           # au sud, regarde au nord
    face = ft.score_view(*cam, 0.0, w)
    assert face is not None and face > 0
    assert ft.score_view(*ll(10, 50), 180.0, w) is None        # derrière le bâtiment : côté intérieur
    assert ft.score_view(*ll(10, -15), 0.0, w) > face          # plus proche : meilleur
    assert ft.score_view(*ll(10, -30), 40.0, w) is None        # mur hors champ (cap de travers)
    assert ft.score_view(*ll(120, -10), 0.0, w) is None        # incidence trop rasante


def test_projection_centre_and_scale():
    f = ft.focal_px(1024, 75)
    u, v = ft.project(*ll(10, 0), 2.5, *ll(10, -30), 2.5, 0.0, f, 1024, 768)
    assert (u, v) == (pytest.approx(512, abs=0.5), pytest.approx(384, abs=0.5))
    u2, v2 = ft.project(*ll(10, 0), 12.5, *ll(10, -30), 2.5, 0.0, f, 1024, 768)
    assert v2 == pytest.approx(384 - f * 10 / 30, rel=1e-3)     # 10 m plus haut à 30 m
    assert ft.project(*ll(10, -40), 2.5, *ll(10, -30), 2.5, 0.0, f, 1024, 768) is None      # derrière


def test_quad_order_and_yaw_offset_moves_image_left_or_right():
    w = south_wall()
    f = ft.focal_px(1024, 75)
    q = ft.wall_quad(w, 0, 10, *ll(10, -30), 2.5, 0.0, f, 1024, 768)
    bl, br, tr, tl = q
    assert bl[0] < br[0] and bl[1] > tl[1]                     # gauche < droite ; le haut a un v plus petit
    q2 = ft.wall_quad(w, 0, 10, *ll(10, -30), 2.5, 0.0, f, 1024, 768, yaw_offset=5.0)
    assert q2[0][0] < bl[0]                                    # on tourne la caméra à droite : le mur glisse vers la gauche


def test_visible_z_range_bounded():
    f = ft.focal_px(1024, 75)
    lo, hi = ft.visible_z_range(30.0, f, 768, 2.5, 300.0)
    assert lo == 0.0 and 15 < hi < 25
    assert ft.visible_z_range(30.0, f, 768, 2.5, 8.0)[1] == 8.0


def test_quad_in_image():
    inside = [(100, 600), (900, 600), (900, 100), (100, 100)]
    assert ft.quad_in_image(inside, 1024, 768)
    cut = [(-600, 600), (900, 600), (900, 100), (-600, 100)]
    assert not ft.quad_in_image(cut, 1024, 768)


def test_rectify_recovers_a_known_pattern():
    pytest.importorskip("PIL")
    from PIL import Image, ImageDraw
    # photo synthétique : un rectangle rouge (le « mur ») vu en perspective sur fond gris, bandes blanches verticales régulières
    W, H = 800, 600
    src = Image.new("RGB", (W, H), (90, 90, 90))
    quad = [(150, 500), (650, 450), (650, 150), (150, 100)]      # bas-gauche, bas-droite, haut-droite, haut-gauche
    d = ImageDraw.Draw(src)
    d.polygon(quad, fill=(200, 30, 30))
    out_w, out_h = 400, 300
    rect = ft.rectify(src, quad, out_w, out_h)
    px = rect.load()
    assert all(px[x, y][0] > 150 and px[x, y][1] < 90 for x, y in [(20, 20), (380, 20), (20, 280), (380, 280), (200, 150)])   # rectangle entièrement rouge


def test_homography_maps_corners_exactly():
    quad = [(150, 500), (650, 450), (650, 150), (150, 100)]
    a, b, c, d, e, f_, g, h = ft.homography_coeffs(quad, 400, 300)
    for (x, y), (u, v) in zip([(0, 300), (400, 300), (400, 0), (0, 0)], quad):
        den = g * x + h * y + 1
        assert (a * x + b * y + c) / den == pytest.approx(u, abs=1e-6)
        assert (d * x + e * y + f_) / den == pytest.approx(v, abs=1e-6)


def test_output_size_caps_and_keeps_ratio():
    w, h = ft.output_size(100, 0, 200, px_per_m=40, max_side=2048)
    assert max(w, h) == 2048 and w / h == pytest.approx(0.5, rel=0.02)


def test_plan_picks_best_photos_per_wall_and_skips_unusable_ones():
    ring = square()
    photos = [{"id": "near", "lon": ll(10, -25)[0], "lat": ll(10, -25)[1], "heading": 0.0},
              {"id": "far", "lon": ll(10, -60)[0], "lat": ll(10, -60)[1], "heading": 0.0},
              {"id": "back", "lon": ll(10, 80)[0], "lat": ll(10, 80)[1], "heading": 0.0}]    # regarde au nord, bâtiment derrière lui
    res = ft.plan(ring, 100.0, photos, k=2)
    south = [r for r in res if r["photo"] in ("near", "far")]
    assert [r["photo"] for r in south[:2]] == ["near", "far"]                 # tri par score : le plus proche d'abord
    assert all(r["photo"] != "back" for r in res)
    r = south[0]
    assert 0.0 <= r["z0"] < r["z1"] <= 100.0 and len(r["quad"]) == 4
    assert ft.plan(ring, 100.0, [], k=2) == []


# ---------------------------------------------------------------- pose calculée (valeurs RÉELLES renvoyées par l'API Graph sur 4 photos de Marina 101)
REAL = [  # (computed_rotation, computed_compass_angle)
    ([1.1882889617644, 0.41956320119699, -0.6109212890744], 320.36926219712),      # fisheye
    ([0.49093985294172, -1.6494019921858, 2.207627967965], 151.05791627412),
    ([0.094707665333398, 2.5785479430822, -1.2425683931328], 199.95728861763),
    ([0.52831201311453, 1.7771460259876, -2.099452622326], 209.48080190844),
]


@pytest.mark.parametrize("rot,compass", REAL)
def test_rotation_convention_reproduces_the_api_compass_angle(rot, compass):
    heading, _pitch = ft.view_heading_pitch(ft.rotvec_to_matrix(rot))
    assert heading == pytest.approx(compass, abs=0.2)


def test_heading_pitch_roundtrip():
    R = ft.rotation_from_heading_pitch(123.0, 17.0)
    h, p = ft.view_heading_pitch(R)
    assert (h, p) == (pytest.approx(123.0), pytest.approx(17.0))
    assert np_allclose(R @ R.T, np_eye())


def np_eye():
    return ft.np.eye(3)


def np_allclose(a, b):
    return ft.np.allclose(a, b, atol=1e-9)


def cam(ctype="perspective", heading=0.0, pitch=0.0, f=0.5, k1=0.0, k2=0.0, w=1000, h=800, lonlat=None, height=2.5):
    lon, lat = lonlat or ll(0, 0)
    return {"id": "t", "type": ctype, "f": f, "k1": k1, "k2": k2, "w": w, "h": h, "R": ft.rotation_from_heading_pitch(heading, pitch),
            "lon": lon, "lat": lat, "height": height}


def test_make_camera_rejects_panoramas_and_missing_fields():
    info = {"id": 1, "camera_type": "perspective", "camera_parameters": [0.5, 0, 0], "computed_geometry": {"coordinates": [55.1, 25.1]},
            "computed_rotation": [0, 0, 0], "width": 1920, "height": 1080}
    assert ft.make_camera(info)["w"] == 1920
    assert ft.make_camera({**info, "camera_type": "spherical"}) is None
    assert ft.make_camera({k: v for k, v in info.items() if k != "computed_rotation"}) is None


def test_perspective_projection_centre_scale_and_pitch():
    c = cam()
    u, v, ok = ft.project_enu(c, 0.0, 30.0, 2.5)                 # droit devant, à hauteur d'objectif
    assert ok and (float(u), float(v)) == (pytest.approx(500, abs=0.01), pytest.approx(400, abs=0.01))
    u, v, ok = ft.project_enu(c, 6.0, 30.0, 2.5)                  # 6 m à droite à 30 m : f_px = 0.5 * 1000 = 500 -> +100 px
    assert float(u) == pytest.approx(600, abs=0.01)
    u2, v2, _ = ft.project_enu(cam(pitch=10.0), 0.0, 30.0, 2.5)   # caméra relevée de 10 degrés : le point droit devant descend dans l'image
    assert float(v2) > 400 + 50
    assert not ft.project_enu(c, 0.0, -30.0, 2.5)[2]              # derrière


def test_fisheye_projection_is_equidistant_without_distortion():
    c = cam("fisheye", f=0.4, w=1000, h=1000)
    u, v, ok = ft.project_enu(c, 30.0, 30.0, 2.5)                 # 45 degrés à droite de l'axe
    assert ok and float(u) == pytest.approx(500 + 400 * math.radians(45), rel=1e-6) and float(v) == pytest.approx(500, abs=1e-6)


def test_visible_z_span_and_plan_with_cameras():
    ring = square()
    w = south_wall()
    c = cam(heading=0.0, pitch=15.0, lonlat=ll(10, -40), f=0.5)
    span = ft.visible_z_span(c, w, 200.0)
    assert span is not None and span[0] >= 0 and 6 <= span[1] - span[0] <= 200
    plan = ft.plan_cameras(ring, 200.0, [c], k=2)
    assert [p["wall"] for p in plan] and all(p["photo"] == "t" for p in plan)
    south_idx = ft.walls(ring).index(w)
    assert any(p["wall"] == south_idx for p in plan)
    back = cam(heading=0.0, lonlat=ll(10, 60))                    # derrière le bâtiment, regarde vers le nord : ne voit pas le mur sud
    assert [p for p in ft.plan_cameras(ring, 200.0, [back], k=2) if p["wall"] == south_idx] == []


def test_render_wall_corners_get_the_colours_painted_at_their_projection():
    np = ft.np
    w = south_wall()
    c = cam(heading=0.0, pitch=10.0, lonlat=ll(10, -30), f=0.5, k1=-0.05, k2=0.01)
    z0, z1 = ft.visible_z_span(c, w, 60.0)
    (e0, n0), (e1, n1) = ft.wall_local(w, c)
    img = np.zeros((c["h"], c["w"], 3), np.uint8)
    img[:] = (60, 60, 60)
    colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    for (e, n, z), col in zip([(e0, n0, z1), (e1, n1, z1), (e1, n1, z0), (e0, n0, z0)], colours):    # haut-gauche, haut-droite, bas-droite, bas-gauche
        u, v, _ = ft.project_enu(c, e, n, z)
        img[max(int(v) - 12, 0):int(v) + 12, max(int(u) - 12, 0):int(u) + 12] = col
    out = ft.render_wall(img, c, w, z0, z1, 200, 120)
    for (x, y), col in zip([(2, 2), (197, 2), (197, 117), (2, 117)], colours):
        assert max(abs(int(a) - b) for a, b in zip(out[y, x], col)) <= 20      # interpolation bilinéaire en bord de pastille


def test_plan_cameras_reports_why_pairs_are_rejected():
    stats = {}
    back = cam(heading=0.0, lonlat=ll(10, 60))
    assert ft.plan_cameras(square(), 200.0, [back], k=2, stats=stats) == []
    assert stats["paires"] == 4 and sum(v for k, v in stats.items() if k != "paires") == 4
