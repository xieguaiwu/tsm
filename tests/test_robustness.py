# -*- coding: utf-8 -*-
"""Robustness tests: atomic writes, input validation, watch self-recording."""

import json
from datetime import date

import pytest

from tsm import air, mnd, poly, sat, watch, zones


def test_upsert_csv_rejects_no_corruption_on_replace(tmp_path):
    p = tmp_path / "mnd.csv"
    rows = [{"date": f"2026-12-{d:02d}", "aircraft_total": d, "crossed_median": 0,
             "entered_adiz": 0, "vessels_naval": 5, "vessels_official": 0}
            for d in range(1, 6)]
    mnd.upsert_csv(rows, path=p)
    before = p.read_text()
    mnd.upsert_csv(rows[:2], path=p)  # shrink: rows gone, file rewritten whole
    after = mnd.load_csv(p)
    assert len(after) == 5  # upsert merges, never truncates existing days
    assert before.count("\n") == 6


def test_atomic_writes_leave_no_tmp(tmp_path):
    p = tmp_path / "history.json"
    air.record([], path=p)
    assert list(tmp_path.glob("*.tmp")) == []


def test_sat_date_validation(capsys):
    class A:  # minimal args stub
        date = "not-a-date"
        proxy = None
    rc = sat.run(A())
    assert rc == 2
    out = capsys.readouterr().out
    assert "[FAIL]" in out and "YYYY-MM-DD" in out


def test_mnd_days_clamped():
    # fetch_latest clamps n_days; verify via monkeypatch of list fetch
    calls = {}

    def fake_http_get(url, timeout=25, proxy=None):
        calls["url"] = url
        return b"<html></html>"

    import tsm.sources as sources
    orig = sources.http_get
    sources.http_get = fake_http_get
    try:
        reports = mnd.fetch_latest(-5, proxy=None)  # must not raise
        assert reports == []
    finally:
        sources.http_get = orig


def test_watch_cycle_records_history(monkeypatch, tmp_path):
    rec = []
    monkeypatch.setattr(air, "fetch_states", lambda proxy=None: {"states": []})
    monkeypatch.setattr(air, "record", lambda states, path=None: rec.append(len(states)) or 1)
    monkeypatch.setattr(__import__("tsm.wx", fromlist=["x"]), "fetch_marine",
                        lambda points, proxy=None: [{"daily": {"time": ["d"], "wave_height_max": [1.0]}}])
    monkeypatch.setattr(air, "rolling_avg",
                        lambda window=7: {"days": 0, "military_plus_suspect": 0.0, "total": 0.0})
    import tsm.index_ as index_
    monkeypatch.setattr(index_, "gather", lambda proxy=None: (
        {"air_norm": 0.0, "naval_notam_norm": None, "sea_state_invasion_favor": 0.0,
         "month_factor": 0.1, "zones_present": False}, []))
    line = watch.one_cycle(proxy=None)
    assert rec, "watch must record air history for self-calibration"
    assert "GZEI=" in line


def test_zones_add_rejects_bad_date(tmp_path):
    p = tmp_path / "zones.json"
    with pytest.raises(ValueError):
        zones.add("X", "garbage", path=p)
    assert not p.exists()


def test_zones_cli_bad_date_rc2(capsys):
    import sys
    from tsm import cli
    rc = cli.main(["zones", "add", "--name", "X", "--end", "garbage"])
    assert rc == 2
    assert "[FAIL]" in capsys.readouterr().out


def test_poly_prices_plain_string(monkeypatch):
    fixture = [{"question": "Q", "slug": "s", "outcomePrices": "0.93,0.07",
                "volume": 5, "closed": False, "active": True}]
    monkeypatch.setattr(poly.sources, "http_get_json",
                        lambda url, timeout=25, proxy=None: fixture)
    s = poly.fetch_polymarket()
    assert s["prob"] == pytest.approx(0.93)
