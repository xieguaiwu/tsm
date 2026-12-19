# -*- coding: utf-8 -*-
"""tsm paths — cross-platform data directory resolution (stdlib only).

Priority: ``TSM_DATA_DIR`` env var > platform default.

Platform defaults:
  Windows: %LOCALAPPDATA%\\tsm   (fallback ~/AppData/Local/tsm)
  macOS:   ~/Library/Application Support/tsm
  Linux:   $XDG_DATA_HOME/tsm or ~/.local/share/tsm (legacy layout, unchanged)

All helpers resolve at call time, so an env override applies without
re-importing. On Linux the resolved locations are byte-for-byte identical to
the pre-0.2.0 hardcoded paths — no data migration needed.
"""

import os
import sys
from pathlib import Path

ENV_OVERRIDE = "TSM_DATA_DIR"


def data_dir() -> Path:
    """Root directory for all tsm data files (resolved per call)."""
    override = os.environ.get(ENV_OVERRIDE)
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
        return root / "tsm"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "tsm"
    xdg = os.environ.get("XDG_DATA_HOME")
    root = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return root / "tsm"


def history_path() -> Path:
    """air.py — OpenSky daily counts register (history.json)."""
    return data_dir() / "history.json"


def zones_path() -> Path:
    """zones.py / index_.py — manual NOTAM/exercise register (zones.json)."""
    return data_dir() / "zones.json"


def mnd_csv() -> Path:
    """mnd.py — official MND daily counts register (mnd_daily.csv)."""
    return data_dir() / "mnd_daily.csv"


def markets_path() -> Path:
    """poly.py — prediction-market last-good snapshot (markets.json)."""
    return data_dir() / "markets.json"


def cable_status_path() -> Path:
    """cable.py — MODA cable-fault snapshot (cable_status.json)."""
    return data_dir() / "cable_status.json"


def sat_dir() -> Path:
    """sat.py — satellite image output directory."""
    return data_dir() / "sat"


def reports_dir() -> Path:
    """report.py — daily brief JSON snapshots."""
    return data_dir() / "reports"
