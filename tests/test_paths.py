# -*- coding: utf-8 -*-
"""Tests for tsm.paths — cross-platform data directory resolution."""

import sys
from pathlib import Path

import pytest

from tsm import paths


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Pin Path.home() so platform defaults are deterministic."""
    monkeypatch.setattr("pathlib.Path.home", classmethod(lambda cls: tmp_path))
    return tmp_path


def _clear_env(monkeypatch):
    monkeypatch.delenv("TSM_DATA_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)


def test_env_override_beats_everything(monkeypatch, tmp_path):
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path))
    assert paths.data_dir() == tmp_path
    assert paths.history_path() == tmp_path / "history.json"
    assert paths.zones_path() == tmp_path / "zones.json"
    assert paths.mnd_csv() == tmp_path / "mnd_daily.csv"
    assert paths.markets_path() == tmp_path / "markets.json"
    assert paths.cable_status_path() == tmp_path / "cable_status.json"
    assert paths.sat_dir() == tmp_path / "sat"
    assert paths.reports_dir() == tmp_path / "reports"


def test_linux_default_matches_legacy_layout(monkeypatch, home):
    _clear_env(monkeypatch)
    monkeypatch.setattr(sys, "platform", "linux")
    assert paths.data_dir() == home / ".local" / "share" / "tsm"


def test_linux_xdg_data_home(monkeypatch, home, tmp_path):
    _clear_env(monkeypatch)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert paths.data_dir() == tmp_path / "tsm"


def test_windows_localappdata(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.data_dir() == tmp_path / "tsm"


def test_windows_localappdata_fallback(monkeypatch, home):
    _clear_env(monkeypatch)
    monkeypatch.setattr(sys, "platform", "win32")
    assert paths.data_dir() == home / "AppData" / "Local" / "tsm"


def test_macos_application_support(monkeypatch, home):
    _clear_env(monkeypatch)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert paths.data_dir() == home / "Library" / "Application Support" / "tsm"


def test_helpers_resolve_dynamically(monkeypatch, tmp_path):
    """Env set after import must still be honored (call-time resolution)."""
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path))
    from tsm import cable, index_, mnd, poly

    assert cable.load_status(tmp_path / "missing.json") is None
    assert index_.load_zones() is None          # zones.json absent in override dir
    assert mnd.load_csv() == {}                 # no register in override dir
    assert poly.load_snapshot() is None
    assert poly.save_snapshot({"x": 1}) is None
    assert (tmp_path / "markets.json").exists()
