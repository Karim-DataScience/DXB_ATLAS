import importlib
from datetime import timedelta

import pytest

mod = importlib.import_module("04_harvest_media")
M = {"mapillary_limit": 3, "mapillary_max_split_depth": 2, "mapillary_slow_s": 8}


class Resp:
    def __init__(self, status, payload=None, text="", elapsed=0.2):
        self.status_code, self._p, self.text = status, payload or {}, text
        self.elapsed = timedelta(seconds=elapsed)

    def json(self):
        return self._p


class Sess:
    def __init__(self, resp):
        self.resp = resp

    def get(self, *a, **k):
        return self.resp


def feat(i):
    return {"id": str(i), "geometry": {"coordinates": [55.1, 25.1]}, "compass_angle": 90.0,
            "captured_at": 1, "thumb_1024_url": "u", "is_pano": False}


def run(monkeypatch, resp, depth=0):
    monkeypatch.setattr(mod, "session", lambda: Sess(resp))
    return mod.fetch_tile((55.0, 25.0, 55.01, 25.01), depth, "tok", M)


def test_rows(monkeypatch):
    kind, rows, el = run(monkeypatch, Resp(200, {"data": [feat(1), feat(2)]}))
    assert kind == "rows" and len(rows) == 2 and rows[0][0] == "mly/1" and el == pytest.approx(0.2)


def test_saturated_tile_is_split(monkeypatch):
    kind, kids, _ = run(monkeypatch, Resp(200, {"data": [feat(1), feat(2), feat(3)]}))
    assert kind == "split" and len(kids) == 4 and all(d == 1 for _, d in kids)


def test_slow_response_is_split_because_it_is_probably_partial(monkeypatch):
    kind, kids, _ = run(monkeypatch, Resp(200, {"data": [feat(1)]}, elapsed=20))
    assert kind == "split" and len(kids) == 4


def test_slow_response_at_max_depth_is_kept_and_flagged(monkeypatch):
    kind, rows, _ = run(monkeypatch, Resp(200, {"data": [feat(1)]}, elapsed=20), depth=2)
    assert kind == "rows_slow" and len(rows) == 1


def test_server_error_splits_then_fails_at_max_depth(monkeypatch):
    assert run(monkeypatch, Resp(500, text="boom"))[0] == "split"
    kind, msg, _ = run(monkeypatch, Resp(500, text="boom"), depth=2)
    assert kind == "fail" and "500" in msg


def test_saturated_at_max_depth_keeps_rows(monkeypatch):
    kind, rows, _ = run(monkeypatch, Resp(200, {"data": [feat(1), feat(2), feat(3)]}), depth=2)
    assert kind == "rows_saturated" and len(rows) == 3


def test_auth_error_raises(monkeypatch):
    with pytest.raises(RuntimeError, match="Token"):
        run(monkeypatch, Resp(401))


def test_children_partition_the_tile():
    t = (0.0, 0.0, 2.0, 2.0)
    kids = mod.children(t)
    assert len(kids) == 4 and sum((e - w) * (n - s) for w, s, e, n in kids) == pytest.approx(4.0)
    assert len({mod.key(k) for k in kids}) == 4
