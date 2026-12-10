# -*- coding: utf-8 -*-
"""Tests for tsm.index_ — GZEI pure computation (pre-registered formula v0.1.0)."""

import pytest

from tsm import index_ as idx


def _comp(air=0.0, crossed=0.0, naval=0.0, sea=0.0, month=0.0, zones=True):
    return {
        "air_norm": air,
        "crossed_norm": crossed,
        "naval_notam_norm": naval,
        "sea_state_invasion_favor": sea,
        "month_factor": month,
        "zones_present": zones,
    }


def test_all_zero_gives_low_level_and_zero_index():
    out = idx.compute(_comp())
    assert out["gzei"] == 0.0
    assert out["level"] == "低"


def test_air_full_alone_gives_40():
    out = idx.compute(_comp(air=1.0))
    assert out["gzei"] == pytest.approx(40.0, abs=0.1)


def test_crossed_full_alone_gives_15():
    out = idx.compute(_comp(crossed=1.0))
    assert out["gzei"] == pytest.approx(15.0, abs=0.1)


def test_all_full_gives_100_extreme():
    out = idx.compute(_comp(air=1.0, crossed=1.0, naval=1.0, sea=1.0, month=1.0))
    assert out["gzei"] == pytest.approx(100.0, abs=0.1)
    assert out["level"] == "极高"


def test_missing_zones_drops_confidence():
    out = idx.compute(_comp(air=1.0, zones=False))
    assert out["confidence"] == "low"
    assert out["parts"]["naval_notam_norm"]["status"] == "UNAVAIL"


def test_clamping():
    # v0.3.0 weights: air .40, crossed .15, naval .20, sea .15, month .10
    out = idx.compute(_comp(air=2.0, naval=3.0, sea=0.5, month=0.5))
    assert out["gzei"] == pytest.approx(100 * (0.40 + 0.20 + 0.15 * 0.5 + 0.10 * 0.5), abs=0.1)


def test_level_thresholds():
    assert idx.compute(_comp(air=0.7, month=0.5, sea=0.5))["level"] == "中低"


def test_air_fallback_drops_confidence():
    from tsm import index_ as idx
    out = idx.compute({"air_norm": 0.5, "naval_notam_norm": 0.0,
                       "sea_state_invasion_favor": 0.5, "month_factor": 0.5,
                       "zones_present": True, "air_fallback": True})
    assert out["confidence"] == "low"


def test_medium_confidence_needs_zones_and_history():
    from tsm import index_ as idx
    out = idx.compute({"air_norm": 0.0, "naval_notam_norm": 0.0,
                       "sea_state_invasion_favor": 0.0, "month_factor": 0.0,
                       "zones_present": True, "air_fallback": False})
    assert out["confidence"] == "medium"
