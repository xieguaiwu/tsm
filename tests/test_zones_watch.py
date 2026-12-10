# -*- coding: utf-8 -*-
"""Tests for tsm.zones register management and tsm.watch single cycle."""

import json
from pathlib import Path

from tsm import air, watch, wx, zones


def test_zones_add_list_rm_roundtrip(tmp_path):
    p = tmp_path / "zones.json"
    zones.add("平潭演练区", "2026-12-31", "东战公告", path=p)
    zones.add("东山火力", "2026-01-01", "旧", path=p)
    out = zones.render(path=p)
    assert "平潭演练区" in out and "ACTIVE" in out
    assert "东山火力" in out and "expired" in out
    assert zones.active_count(path=p) == 1
    zones.remove("平潭演练区", path=p)
    assert zones.active_count(path=p) == 0


def test_zones_add_same_name_replaces(tmp_path):
    p = tmp_path / "zones.json"
    zones.add("X", "2026-12-31", path=p)
    zones.add("X", "2027-01-01", path=p)
    data = json.loads(p.read_text())["zones"]
    assert len(data) == 1 and data[0]["end_date"] == "2027-01-01"


def test_zones_render_empty(tmp_path):
    assert "empty" in zones.render(path=tmp_path / "none.json")


def test_watch_one_cycle(monkeypatch):
    monkeypatch.setattr(air, "fetch_states", lambda proxy=None: {"states": []})
    monkeypatch.setattr(wx := __import__("tsm.wx", fromlist=["x"]), "fetch_marine",
                        lambda points, proxy=None: [{"daily": {"time": ["d1"], "wave_height_max": [1.0]}}])
    monkeypatch.setattr(air, "rolling_avg",
                        lambda window=7: {"days": 5, "military_plus_suspect": 2.0, "total": 30.0})
    line = watch.one_cycle(proxy=None)
    assert "[OK]" in line and "GZEI=" in line and "wave_max=1.0m" in line
