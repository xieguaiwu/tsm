# -*- coding: utf-8 -*-
"""tsm serve — local web dashboard tests.

All tests are offline: the server runs on an ephemeral port in a thread
with a tmp TSM_DATA_DIR. Network-dependent layers (air/wx/cable/poly/
index/report/sat) are exercised through monkeypatching:
  - failure path: the fetch function raises SourceUnavailable -> the
    endpoint must return HTTP 200 with {"error": ...} (degrade, don't die)
  - success path: the fetch function returns canned data -> JSON shape
"""

import json
import threading
import urllib.request

import pytest

from tsm import mnd, paths, webui
from tsm.sources import SourceUnavailable


@pytest.fixture()
def server(monkeypatch, tmp_path):
    """Fresh data dir + ephemeral-port server; yields (base_url, data_dir)."""
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path / "tsmdata"))
    httpd = webui.ThreadingHTTPServer(("127.0.0.1", 0), webui.TsmHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base, tmp_path / "tsmdata"
    httpd.shutdown()
    httpd.server_close()


def get(base, path, want_status=None):
    with urllib.request.urlopen(base + path, timeout=10) as r:
        body = r.read()
        if want_status is not None:
            assert r.status == want_status
    return body


def get_json(base, path):
    return json.loads(get(base, path))


def post_json(base, path, obj):
    req = urllib.request.Request(
        base + path, data=json.dumps(obj).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


# ─────────────────────────── static page ───────────────────────────

def test_page_served(server):
    base, _ = server
    body = get(base, "/", want_status=200).decode("utf-8")
    assert "GZEI" in body
    assert "Taiwan Strait Monitor" in body
    assert webui.__version__ in body          # __VER__ placeholder resolved
    # no external assets: offline-capable single page
    assert "http://" not in body and "https://" not in body


def test_unknown_path_404(server):
    base, _ = server
    with pytest.raises(urllib.error.HTTPError) as ei:
        get(base, "/api/nope")
    assert ei.value.code == 404
    assert json.loads(ei.value.read()) == {"error": "not found"}


# ─────────────────────────── offline-safe layers ───────────────────────────

def test_mnd_endpoint_seeded(server):
    base, _ = server
    mnd.ensure_seeded()
    d = get_json(base, "/api/mnd")
    assert d["days_total"] >= 400             # 421-day seed
    assert set(d["rolling"]) >= {"aircraft", "crossed_median", "naval", "days"}
    assert len(d["recent"]) == 60
    row = d["recent"][-1]
    assert {"date", "aircraft_total", "crossed_median",
            "vessels_naval", "vessels_official"} <= set(row)


def test_mnd_endpoint_empty_register(server):
    base, _ = server
    d = get_json(base, "/api/mnd")            # no seed bootstrap here
    assert d["days_total"] == 0 and d["rolling"]["days"] == 0


def test_zones_roundtrip(server):
    base, _ = server
    d = get_json(base, "/api/zones")
    assert d == {"zones": [], "active": 0}
    d = post_json(base, "/api/zones",
                  {"action": "add", "name": "EX-A", "end_date": "2999-01-01",
                   "source": "test"})
    assert d["active"] == 1 and d["zones"][0]["name"] == "EX-A"
    d = post_json(base, "/api/zones", {"action": "remove", "name": "EX-A"})
    assert d["zones"] == []


def test_zones_bad_date_is_400(server):
    base, _ = server
    with pytest.raises(urllib.error.HTTPError) as ei:
        post_json(base, "/api/zones",
                  {"action": "add", "name": "BAD", "end_date": "garbage"})
    assert ei.value.code == 400


# ─────────────────────────── degrade-don't-die layers ───────────────────────────

@pytest.fixture()
def _offline(monkeypatch):
    """Every network fetcher raises SourceUnavailable."""
    from tsm import air, cable, index_, poly, sources, wx

    def boom(*a, **kw):
        raise SourceUnavailable("network cut")
    monkeypatch.setattr(sources, "http_get", boom)
    monkeypatch.setattr(air, "fetch_states", boom)
    monkeypatch.setattr(wx, "fetch_marine", boom)
    monkeypatch.setattr(poly, "fetch_polymarket", boom)
    monkeypatch.setattr(poly, "fetch_manifold", boom)
    # index_.gather uses air/wx fetches (already patched) + zones
    monkeypatch.setattr(index_, "load_zones", lambda proxy=None: 0)


def test_air_unreachable_is_json_error(server, _offline):
    base, _ = server
    d = get_json(base, "/api/air")            # HTTP 200, {"error": ...}
    assert "error" in d and "network cut" in d["error"]


def test_wx_unreachable_is_json_error(server, _offline):
    base, _ = server
    d = get_json(base, "/api/wx")
    assert "error" in d


def test_cable_falls_back_to_cache(server, _offline):
    base, ddir = server
    # seed the cache exactly like cable.run does
    from tsm import cable
    cable.save_status([{"name_zh": "臺馬1號", "segment": "淡新",
                        "status": "fault", "fault_date": "2026-01-02",
                        "est_repair": "", "description_zh": "測試"}])
    d = get_json(base, "/api/cable")
    assert d["cached"] is True and d["faults"][0]["name_zh"] == "臺馬1號"


def test_cable_no_cache_is_json_error(server, _offline):
    base, _ = server
    d = get_json(base, "/api/cable")
    assert "error" in d


def test_poly_unreachable_is_json_error(server, _offline):
    base, _ = server
    d = get_json(base, "/api/poly")
    assert "error" in d


def test_index_unreachable_still_computes(server, _offline):
    base, _ = server
    d = get_json(base, "/api/index")          # GZEI degrades, never dies
    assert "error" not in d
    out = d["result"]
    assert 0 <= out["gzei"] <= 100
    assert out["confidence"] == "low"         # zones empty + air fallback


# ─────────────────────────── success paths (canned) ───────────────────────────

def test_air_success_shape(server, monkeypatch):
    base, _ = server
    monkeypatch.setattr("tsm.air.fetch_states", lambda proxy=None: {"states": [
        ["abc123", "RCH001", "United States", True, 0, 119.8, 24.2, 8000,
         False, 400, 210, False, 0, None],
        ["def456", "CSN123", "China", False, 0, 120.1, 23.8, 9000,
         False, 450, 90, False, 0, None],
    ]})
    d = get_json(base, "/api/air")
    assert d["summary"]["total"] == 2 and d["summary"]["military"] == 1
    assert d["detail"][0]["class"] == "military"
    assert d["detail"][0]["lon"] == 119.8


def test_wx_success_shape(server, monkeypatch):
    base, _ = server
    waves = [1.0] * 14
    monkeypatch.setattr("tsm.wx.fetch_marine",
                        lambda points, proxy=None: [
                            {"unavail": False, "daily": {"wave_height_max": waves}}])
    d = get_json(base, "/api/wx")
    assert d["wave_14d"] == waves and d["points_ok"] == 1
    assert d["month_window"]["4"] == 9.0        # April optimum intact (JSON keys str)


def test_report_success_shape(server, monkeypatch):
    base, _ = server
    fake = {"generated_at": "2026-12-21T00:00:00", "gzei": {"gzei": 12.3,
            "level": "low", "confidence": "low"}}
    monkeypatch.setattr("tsm.report.gather", lambda proxy=None: fake)
    d = get_json(base, "/api/report")
    assert d["gzei"]["gzei"] == 12.3


def test_snapshot_endpoint(server):
    base, ddir = server
    assert get_json(base, "/api/snapshot") is None
    rdir = paths.reports_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "2026-12-20.json").write_text('{"gzei": {"gzei": 5.0}}',
                                          encoding="utf-8")
    (rdir / "2026-12-21.json").write_text('{"gzei": {"gzei": 6.0}}',
                                          encoding="utf-8")
    d = get_json(base, "/api/snapshot")       # newest wins
    assert d["gzei"]["gzei"] == 6.0


def test_sat_bad_date_is_json_error(server):
    base, _ = server
    d = get_json(base, "/api/sat?date=not-a-date")
    assert "error" in d and "bad date" in d["error"]
