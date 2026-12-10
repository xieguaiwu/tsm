# -*- coding: utf-8 -*-
"""Tests for tsm.poly — market aggregation (no network)."""

import pytest

from tsm import poly


def test_blend_weights_real_over_play():
    v = poly.blend([{"kind": "real", "prob": 0.10}, {"kind": "play", "prob": 0.50}])
    assert v == pytest.approx((0.10 * 1.0 + 0.50 * 0.4) / 1.4)


def test_blend_single_source():
    assert poly.blend([{"kind": "real", "prob": 0.2}]) == 0.2
    assert poly.blend([]) is None


def test_fetch_polymarket_parses(monkeypatch):
    fixture = [{"question": "Q", "slug": "s1", "outcomePrices": "[\"0.07\",\"0.93\"]",
                "volume": 2000000, "closed": False, "active": True}]
    monkeypatch.setattr(poly.sources, "http_get_json", lambda url, timeout=25, proxy=None: fixture)
    s = poly.fetch_polymarket()
    assert s["prob"] == pytest.approx(0.07)
    assert s["kind"] == "real"


def test_fetch_polymarket_skips_closed(monkeypatch):
    fixture = [{"question": "Q", "slug": "dead", "outcomePrices": "[\"0.5\"]",
                "volume": 1, "closed": True, "active": True}]
    monkeypatch.setattr(poly.sources, "http_get_json", lambda url, timeout=25, proxy=None: fixture)
    assert poly.fetch_polymarket() is None


def test_fetch_manifold_parses(monkeypatch):
    fixture = {"probability": 0.04, "volume": 9000, "question": "Q", "isResolved": False}
    monkeypatch.setattr(poly.sources, "http_get_json", lambda url, timeout=25, proxy=None: fixture)
    s = poly.fetch_manifold()
    assert s["prob"] == pytest.approx(0.04)
    assert s["kind"] == "play"


def test_gather_saves_and_recovers_snapshot(monkeypatch, tmp_path):
    monkeypatch.setattr(poly, "SNAPSHOT_PATH", tmp_path / "markets.json")
    monkeypatch.setattr(poly, "fetch_polymarket", lambda proxy=None: {"name": "Polymarket", "kind": "real", "prob": 0.07, "volume": 1, "question": "q", "url": "u"})
    monkeypatch.setattr(poly, "fetch_manifold", lambda proxy=None: None)
    snap = poly.gather()
    assert snap["source"] == "live" and snap["prob"] == pytest.approx(0.07)
    # all sources fail -> cached snapshot
    monkeypatch.setattr(poly, "fetch_polymarket", lambda proxy=None: None)
    snap2 = poly.gather()
    assert snap2["source"] == "cached" and snap2["prob"] == pytest.approx(0.07)


def test_gather_unavailable_never_fakes(monkeypatch, tmp_path):
    monkeypatch.setattr(poly, "SNAPSHOT_PATH", tmp_path / "none.json")
    monkeypatch.setattr(poly, "fetch_polymarket", lambda proxy=None: None)
    monkeypatch.setattr(poly, "fetch_manifold", lambda proxy=None: None)
    snap = poly.gather()
    assert snap["prob"] is None and snap["source"] == "unavailable"
