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
