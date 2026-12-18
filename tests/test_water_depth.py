import json
import math

import numpy as np
import pytest

import water_depth as wd


def circle(cx, cy, r, n=96):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def test_rasterize_area_matches_the_polygon_area_and_holes_are_subtracted():
    res, w = 1.0, 200
    disc = wd.rasterize([[circle(100, 100, 40)]], 0.0, 0.0, res, w, w)
    assert disc.sum() == pytest.approx(math.pi * 40 ** 2, rel=0.02)
    ring = wd.rasterize([[circle(100, 100, 40), circle(100, 100, 20)]], 0.0, 0.0, res, w, w)
    assert ring.sum() == pytest.approx(math.pi * (40 ** 2 - 20 ** 2), rel=0.03)
    assert not ring[100, 100] and ring[100, 130]


def test_rasterize_clips_to_the_grid_and_unions_polygons_and_skips_degenerate_ones():
    sq = [(-50, -50), (30, -50), (30, 30), (-50, 30)]                    # déborde de la grille
    m = wd.rasterize([[sq], [[(10, 10), (20, 10)]], [[(60, 60), (80, 60), (80, 80), (60, 80)]]], 0.0, 0.0, 1.0, 100, 100)
    assert m[0:30, 0:30].all() and not m[40, 40] and m[70, 70]
    assert m.sum() == 30 * 30 + 20 * 20
    assert wd.rasterize([[[(500, 500), (510, 500), (510, 510)]]], 0.0, 0.0, 1.0, 100, 100).sum() == 0     # hors grille


def test_distance_to_land_is_close_to_euclidean_in_a_square_lake():
    res = 2.0
    water = np.zeros((100, 100), bool)
    water[10:90, 10:90] = True                                          # lac carré de 160 m, rive à 10 pixels des bords de la grille
    d = wd.distance_to_land(water, res, dmax=500.0)
    assert d[50, 50] == pytest.approx(40 * res, rel=0.08)               # centre : 40 pixels de la rive la plus proche
    assert d[10, 50] == pytest.approx(res, rel=0.1) and d[5, 5] == 0.0   # bord du lac : 1 pixel ; terre : 0
    assert d[30, 50] == pytest.approx(20 * res, rel=0.08)


def test_distance_is_capped_at_dmax_and_grid_edges_are_not_land():
    water = np.ones((60, 60), bool)
    water[:, 0:3] = False                                               # une rive à gauche
    d = wd.distance_to_land(water, 1.0, dmax=20.0)
    assert d[30, 59] == 20.0 and d[30, 3] == pytest.approx(1.0, abs=0.01) and d.max() <= 20.0
    assert wd.distance_to_land(np.ones((20, 20), bool), 1.0, 10.0).min() == 10.0        # pas de rive : tout au large


def test_shore_map_encodes_distance_in_a_byte_with_land_zero_and_open_sea_255():
    sea = [[(-3000, -3000), (3000, -3000), (3000, 3000), (-3000, 3000)], [(-1000, -1000), (1000, -1000), (1000, 1000), (-1000, 1000)]]   # mer avec une île carrée
    arr, meta = wd.shore_map([sea], half_m=3000.0, res_m=10.0, dmax_m=250.0)
    assert arr.shape == (600, 600) and meta["w"] == 600 and meta["x0"] == -3000.0
    j, i = 300, 300                                                     # centre de l'île = terre
    assert arr[j, i] == 0
    j_beach = 300
    i_beach = int((1000 + 3000) / 10) + 3                               # 30 m au large de la rive est de l'île
    assert 20 < arr[j_beach, i_beach] < 50                              # ~ 30 / 250 * 255 = 31
    assert arr[300, 10] == 255                                          # loin de l'île : plafond
    assert meta["water_share"] == pytest.approx(8 / 9, abs=0.005)           # l île carrée occupe 1/9 de la grille


def test_save_and_load_roundtrip_flips_rows_so_north_is_the_top_row(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    arr = np.zeros((4, 4), np.uint8)
    arr[3, 1] = 200                                                     # ligne 3 = le plus au nord
    wd.save(arr, {"x0": 0.0, "y0": 0.0, "res_m": 1.0, "w": 4, "h": 4, "dmax_m": 250.0}, str(tmp_path / "s.png"), str(tmp_path / "s.json"))
    img = np.asarray(Image.open(tmp_path / "s.png"))
    assert img[0, 1] == 200 and img[3, 1] == 0
    meta = wd.load_meta(str(tmp_path / "s.json"))
    assert meta["png"] == "s.png" and meta["w"] == 4 and wd.load_meta(str(tmp_path / "absent.json")) is None
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert wd.load_meta(str(tmp_path / "bad.json")) is None
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["dmax_m"] == 250.0
