# -*- coding: utf-8 -*-
"""Tests for tsm.report — daily brief assembly (all layers monkeypatched)."""

import json
from pathlib import Path

from tsm import report


def test_matsu_filter():
    faults = [
        {"name_zh": "臺馬二號海纜", "segment": "TDM2", "description_zh": "距馬祖東引約45.3公里處斷纜"},
        {"name_zh": "APG海纜", "segment": "APG", "description_zh": "距馬來西亞關丹約65公里處斷纜"},
        {"name_zh": "橫太平洋快速海纜", "segment": "TPE", "description_zh": "距淡水沙崙約1.6公里處斷纜"},
    ]
    hits = report._matsu_or_strait_cables(faults)
    assert len(hits) == 2  # TDM2 + TPE/Tamsui, not APG


def test_render_contains_all_layers():
    brief = {
        "generated_at": "2026-12-11T02:00:00",
        "mnd": {"aircraft": 6.6, "crossed_median": 3.7, "naval": 7.0, "days": 7},
        "air_live": {"total": 25, "military": 1, "suspect": 0, "civil": 24, "unknown": 0},
        "sea": {"wave_max_today": 2.1, "class": "prohibitive"},
        "cable": {"active_faults": 10, "strait_matsu": ["臺馬二號海纜(TDM2) 距馬祖東引約45.3公里處斷纜"]},
        "market": {"prob": 0.038, "source": "live"},
        "gzei": {"gzei": 15.3, "level": "低", "confidence": "medium"},
    }
    out = report.render(brief)
    for kw in ("MND官方", "空情", "海况", "海缆", "市场", "GZEI", "非情报产品"):
        assert kw in out, kw
    assert "3.8%" in out


def test_gather_degrades_all_sources(monkeypatch):
    from tsm.sources import SourceUnavailable
    monkeypatch.setattr(report.air, "fetch_states", lambda proxy=None: (_ for _ in ()).throw(SourceUnavailable("x")))
    monkeypatch.setattr(report.wx, "fetch_marine", lambda points, proxy=None: (_ for _ in ()).throw(SourceUnavailable("x")))
    monkeypatch.setattr(report.cable, "load_status", lambda: None)
    monkeypatch.setattr(report.poly, "gather", lambda proxy=None: {"prob": None, "source": "unavailable"})
    monkeypatch.setattr(report.idx, "gather", lambda proxy=None: (
        {"air_norm": 0, "crossed_norm": 0, "naval_notam_norm": None,
         "sea_state_invasion_favor": 0, "month_factor": 0.1, "zones_present": False}, []))
    monkeypatch.setattr(report.mnd, "rolling", lambda window=7: {"days": 0, "aircraft": 0.0, "crossed_median": 0.0, "naval": 0.0})
    brief = report.gather()
    assert brief["air_live"] is None and brief["sea"] is None
    assert brief["cable"]["active_faults"] == 0
    assert brief["gzei"]["level"] == "低"
