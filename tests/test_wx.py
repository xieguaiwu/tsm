# -*- coding: utf-8 -*-
"""Tests for tsm.wx — sea-state fetch + classification + rendering (no network)."""

import pytest

from tsm import wx


FIXTURE = {
    "daily": {
        "time": ["2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14"],
        "wave_height_max": [1.2, 1.9, 2.4, 0.8],
    }
}


def test_sea_state_class_thresholds():
    assert wx.sea_state_class(0.0) == "calm"
    assert wx.sea_state_class(1.2) == "calm"
    assert wx.sea_state_class(1.9) == "rough"
    assert wx.sea_state_class(2.4) == "prohibitive"


def test_fetch_marine_uses_fixture(monkeypatch):
    monkeypatch.setattr(wx.sources, "http_get_json", lambda url, timeout=25, proxy=None: FIXTURE)
    result = wx.fetch_marine([(23.5, 119.0), (24.5, 120.0)], proxy=None)
    assert len(result) == 2
    assert result[0]["daily"]["time"] == FIXTURE["daily"]["time"]


def test_fetch_marine_degrades_on_failure(monkeypatch):
    def boom(url, timeout=25, proxy=None):
        raise wx.sources.SourceUnavailable("no net")

    monkeypatch.setattr(wx.sources, "http_get_json", boom)
    result = wx.fetch_marine([(23.5, 119.0)], proxy=None)
    assert result[0].get("unavail") is True


def test_render_table_contains_dates_and_warn():
    out = wx.render_table([FIXTURE] * 2)
    assert "2026-12-11" in out
    assert "1.2" in out and "2.4" in out
    assert "[WARN]" in out  # 2.4 m day must be flagged


def test_month_window_table_lists_april_first():
    out = wx.render_month_table()
    lines = out.strip().splitlines()
    # header + 12 rows; first data row (after header) should be April 9.0
    assert "4" in lines[1] and "9.0" in lines[1]
