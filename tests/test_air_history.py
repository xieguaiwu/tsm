# -*- coding: utf-8 -*-
"""Tests for tsm.air history recording + 7-day rolling average."""

import json
from pathlib import Path

import pytest

from tsm import air


def _state(callsign, **kw):
    return {"icao24": "x", "callsign": callsign, "lat": 24.0, "lon": 119.5,
            "velocity": 250.0, **kw}


def test_record_dedupes_and_keeps_90(tmp_path):
    p = tmp_path / "history.json"
    n1 = air.record([_state("1234")], path=p)
    n2 = air.record([_state("1234"), _state("CES1")], path=p)
    assert n1 == 1 and n2 == 1  # same date deduped
    days = json.loads(p.read_text())["days"]
    assert len(days) == 1
    assert days[0]["suspect"] == 1


def test_record_keeps_last_90(tmp_path):
    p = tmp_path / "history.json"
    days = [{"date": f"2026-{m:02d}-{d:02d}", "military": 0, "suspect": 0, "total": 0}
            for m in range(1, 12) for d in (1, 10, 20)]  # 33 past entries
    p.write_text(json.dumps({"days": days}))
    air.record([_state("1234")], path=p)
    kept = json.loads(p.read_text())["days"]
    assert len(kept) == 34  # 33 past + today deduped-appended
    assert kept[-1]["date"] == __import__("datetime").date.today().isoformat()


def test_rolling_avg_window(tmp_path):
    p = tmp_path / "history.json"
    days = [{"date": f"2026-12-{d:02d}", "military": 2, "suspect": 3, "total": 100}
            for d in range(1, 11)]
    p.write_text(json.dumps({"days": days}))
    roll = air.rolling_avg(path=p, window=7)
    assert roll["days"] == 7
    assert roll["military_plus_suspect"] == 5.0
    assert roll["total"] == 100.0


def test_rolling_avg_empty_history(tmp_path):
    roll = air.rolling_avg(path=tmp_path / "missing.json", window=7)
    assert roll["days"] == 0 and roll["military_plus_suspect"] == 0.0


def test_rolling_avg_corrupt_history(tmp_path):
    p = tmp_path / "history.json"
    p.write_text("not json{{{")
    roll = air.rolling_avg(path=p, window=7)
    assert roll["days"] == 0
