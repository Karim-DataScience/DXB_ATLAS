import common


def test_redact_masks_mapillary_token_and_url_param():
    txt = "GET https://graph.mapillary.com/images?access_token=MLY%7C123%7Cabcdef&bbox=1,2,3,4 token=MLY|123|abcdef"
    out = common.redact(txt)
    assert "abcdef" not in out
    assert "access_token=***" in out


def test_redact_masks_webhook():
    assert "<webhook>" in common.redact("POST https://discord.com/api/webhooks/1/xyz failed")


def test_config_zones_have_valid_bbox():
    cfg = common.load_config()
    for name, b in cfg["areas"].items():
        assert b["west"] < b["east"] and b["south"] < b["north"], name
    assert cfg["area"] in cfg["areas"]


def test_unknown_area_raises(monkeypatch):
    monkeypatch.setenv("ATLAS_AREA", "atlantide")
    try:
        common.load_config()
    except KeyError as e:
        assert "atlantide" in str(e)
    else:
        raise AssertionError("KeyError attendu")


def test_connect_uses_a_separate_database_for_areas_listed_in_area_db(tmp_path, monkeypatch):
    import duckdb
    import common
    seen = []

    class Con:
        def execute(self, *_a):
            return self

    monkeypatch.setattr(common, "path", lambda *p: str(tmp_path / p[-1]))
    monkeypatch.setattr(duckdb, "connect", lambda p: seen.append(p) or Con())
    base = {"db_path": "data/a.duckdb", "area": "pilot_marina", "areas": {"pilot_marina": {}, "downtown_bay": {}}, "area_db": {"downtown_bay": "data/b.duckdb"}}
    common.connect(base)
    common.connect({**base, "area": "downtown_bay"})
    common.connect({k: v for k, v in base.items() if k != "area_db"})
    assert [p.split("\\")[-1].split("/")[-1] for p in seen] == ["a.duckdb", "b.duckdb", "a.duckdb"]
