# -*- coding: utf-8 -*-
"""Tests for tsm.air — OpenSky states parsing + military/civil classification."""

from tsm import air


# OpenSky /states/all response shape: [icao24, callsign, origin_country,
# time_position, last_contact, longitude, latitude, baro_altitude,
# on_ground, velocity, true_airspeed, vertical_rate, sensors, geo_altitude,
# squawk, spi, position_source]
def _state(callsign, lat=24.0, lon=119.5, vel=250.0):
    return {
        "icao24": "a1b2c3",
        "callsign": callsign,
        "lat": lat,
        "lon": lon,
        "velocity": vel,
    }


def test_classify_pla_typecode():
    cls, reason = air.classify(_state("CSH123"), typecode="Y9")
    assert cls == "military"
    assert "typecode" in reason


def test_classify_numeric_callsign_suspect():
    cls, reason = air.classify(_state("1234"))
    assert cls == "suspect"
    assert "callsign" in reason


def test_classify_civil():
    cls, _ = air.classify(_state("CES1234"), typecode="A320")
    assert cls == "civil"


def test_classify_empty_callsign_unknown():
    cls, _ = air.classify(_state(""))
    assert cls == "unknown"


def test_summarize_counts():
    states = [_state("1234"), _state("CES1234"), _state("RCH881")]
    summary = air.summarize(states)
    assert summary["total"] == 3
    assert summary["military"] == 1  # RCH hint
    assert summary["suspect"] == 1


def test_parse_opensky_response():
    raw = {"states": [["a1b2c3", "CSH123", "China", 0, 0, 119.5, 24.0, 8000.0, False, 250.0, None, None, None, None, None, False, 0]]}
    states = air.parse_states(raw)
    assert states[0]["callsign"] == "CSH123"
    assert states[0]["lon"] == 119.5
    assert states[0]["lat"] == 24.0


def test_render_mentions_total_and_military():
    states = [_state("1234"), _state("CES5678")]
    out = air.render(states)
    assert "total 2" in out
    assert "1234" in out
