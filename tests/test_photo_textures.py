import json
import types

import numpy as np
from PIL import Image

import photo_textures as pt


def test_key_round_trip():
    k = pt.material_key("289645fe-e8fe-4e06-bdab-b7c2e8ccb5f6", 22.5, 35)
    assert len(k) <= 60 and pt.parse_key(k + ".001") == ("289645fe-e8fe-4e06-bdab-b7c2e8ccb5f6", 22.5, 35.0) and pt.parse_key("tour") is None


def test_choose_keeps_views_facing_the_tower_from_distinct_sides():
    target = (55.27, 25.20)
    south, west = (55.27, 25.1986), (55.2685, 25.20)
    photos = [("mly/1", *south, 0.0, 1.6e12, False), ("mly/2", *south, 180.0, 1.6e12, False), ("mly/3", 55.27001, 25.1986, 0.0, 1.6e12, False),
              ("mly/4", *west, 270.0, 1.6e12, True), ("mly/5", 55.27, 25.19, 0.0, 1.6e12, False)]
    got = [v["photo_id"] for v in pt.choose(photos, target, 200)]
    assert got[0] == "mly/4" and len(got) == 2 and got[1] in ("mly/1", "mly/3")          # ni dos à la tour, ni trop loin, ni doublon


def test_pano_view_looks_in_the_requested_direction():
    a = np.zeros((180, 360, 3), np.uint8)
    a[:, 265:275] = (255, 0, 0)                   # colonne à +90° du centre
    a[:30, :] = (0, 0, 255)                       # ciel
    v = np.asarray(pt.pano_view(Image.fromarray(a), 90, 0, fov=60, size=101))
    assert tuple(v[50, 50]) == (255, 0, 0)
    assert tuple(np.asarray(pt.pano_view(Image.fromarray(a), 0, 75, fov=40, size=101))[50, 50]) == (0, 0, 255)


def test_build_rectifies_and_indexes(tmp_path):
    tool = tmp_path / "exports" / "photo_tool"
    tool.mkdir(parents=True)
    img = Image.new("RGB", (400, 400), "black")
    img.paste((0, 255, 0), (100, 100, 300, 300))
    img.save(tool / "a.jpg")
    clicks = tmp_path / "c.json"
    clicks.write_text(json.dumps({"b1": {"photo_id": "mly/9", "file": "a.jpg", "corners": [[105, 105], [295, 105], [295, 295], [105, 295]], "floors": 10, "width_m": 35}}))
    pt.build(types.SimpleNamespace(clicks=str(clicks)), root=str(tmp_path))
    out = Image.open(tmp_path / pt.FOLDER / "b1.jpg")
    assert out.size == (1024, 1024) and out.getpixel((10, 10))[1] > 240
    assert pt.load_index(str(tmp_path))["b1"] == {"width_m": 35.0, "height_m": 35.0, "photo_id": "mly/9"}


def test_fetch_end_to_end_with_fake_mapillary(tmp_path, monkeypatch):
    """Exécute la commande entière : base DuckDB, CSV, towers.json, téléchargements simulés, page."""
    import io

    import requests

    import common

    (tmp_path / "labels").mkdir()
    (tmp_path / "exports").mkdir()
    (tmp_path / "labels" / "fiches_tours.csv").write_text("id;nom;distance_m\nt1;Tour A;10\n", encoding="utf-8-sig")
    (tmp_path / "exports" / "z_towers.json").write_text(json.dumps({"buildings": [{"id": "t1", "height_m": 200}]}))
    monkeypatch.setattr(common, "ROOT", str(tmp_path))
    cfg = {"area": "z", "areas": {"z": {}}, "db_path": "data/z.duckdb"}
    monkeypatch.setattr(common, "load_config", lambda: dict(cfg))
    (tmp_path / "data").mkdir()
    con = common.connect(dict(cfg))
    con.execute("CREATE TABLE buildings(id VARCHAR, geom GEOMETRY)")
    con.execute("INSERT INTO buildings VALUES ('t1', ST_Point(55.27, 25.20))")
    con.execute("CREATE TABLE photos(id VARCHAR, source VARCHAR, lon DOUBLE, lat DOUBLE, compass_angle DOUBLE, captured_at VARCHAR, is_pano BOOLEAN)")
    con.execute("INSERT INTO photos VALUES ('mly/7', 'mapillary', 55.27, 25.1986, 0, '1600000000000', true)")
    con.close()
    buf = io.BytesIO()
    Image.new("RGB", (400, 200), "white").save(buf, "JPEG")

    def fake_get(url, **kw):
        if "graph.mapillary.com" in url:
            return types.SimpleNamespace(json=lambda: {"thumb_2048_url": "https://x/img.jpg", "creator": {"username": "bob"}})
        return types.SimpleNamespace(content=buf.getvalue())
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setenv("MAPILLARY_TOKEN", "x")
    pt.fetch(types.SimpleNamespace(area=None, name=None, max=3, views=6))
    tool = tmp_path / "exports" / "photo_tool"
    assert (tool / "7_t1.jpg").exists() and "Tour A" in (tool / "index.html").read_text(encoding="utf-8")
    assert json.loads((tool / "credits.json").read_text())[0][:2] == ["mly/7", "bob"]
