# -*- coding: utf-8 -*-
"""Tests for tsm.mnd — MND report parsing (fixtures ported from
madeye/taiwan-strait-monitor, MIT) + CSV upsert + rolling means."""

import json
from pathlib import Path

import pytest

from tsm import mnd


FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def detail_html():
    return FIX.joinpath("detail_page.html").read_text(encoding="utf-8", errors="replace")


@pytest.fixture
def list_html():
    return FIX.joinpath("list_page.html").read_text(encoding="utf-8", errors="replace")


def test_parse_roc_date_compact():
    assert mnd.parse_roc_date_compact("115.03.19") == "2026-03-19"
    assert mnd.parse_roc_date_compact("115.1.5") == "2026-01-05"


def test_parse_roc_date_prose():
    assert mnd.parse_roc_date_prose("中華民國115年3月18日") == "2026-03-18"
    assert mnd.parse_roc_date_prose("中華民國115年3月18日（星期三）") == "2026-03-18"


def test_parse_detail_page_real_fixture(detail_html):
    report = mnd.parse_detail_page(detail_html)
    assert report["date"]  # a date was found
    assert report["aircraft_total"] >= 0
    assert report["vessels_naval"] >= 0
    assert report["crossed_median"] >= 0
    # fields must all be present (shape contract for CSV upsert)
    for key in ("aircraft_total", "crossed_median", "entered_adiz",
                "vessels_naval", "vessels_official", "adiz_regions"):
        assert key in report


def test_parse_list_page_real_fixture(list_html):
    entries = mnd.parse_list_page(list_html)
    assert len(entries) > 0
    assert all(e["id"].isdigit() for e in entries)


def test_parse_detail_synthetic_counts():
    html = """<html><body>
    <p>中華民國115年12月9日0600時至115年12月10日0600時</p>
    <p>共機12架次，其中逾越海峽中線7架次，進入西南空域5架次。</p>
    <p>共艦9艘，公務船2艘。</p>
    </body></html>"""
    r = mnd.parse_detail_page(html)
    assert r["date"] == "2026-12-10"
    assert r["aircraft_total"] == 12
    assert r["crossed_median"] == 7
    assert r["entered_adiz"] == 5
    assert r["vessels_naval"] == 9
    assert r["vessels_official"] == 2
    assert "southwest" in r["adiz_regions"]


def test_csv_upsert_and_rolling(tmp_path):
    p = tmp_path / "mnd.csv"
    rows = [{"date": f"2026-12-{d:02d}", "aircraft_total": 10, "crossed_median": 5,
             "entered_adiz": 5, "vessels_naval": 6, "vessels_official": 1}
            for d in range(1, 11)]
    n = mnd.upsert_csv(rows, path=p)
    assert n == 10
    roll = mnd.rolling(path=p, window=7)
    assert roll["days"] == 7
    assert roll["aircraft"] == 10.0 and roll["crossed_median"] == 5.0
    # upsert same date replaces (no dup)
    rows2 = [dict(rows[0], aircraft_total=3)]
    mnd.upsert_csv(rows2, path=p)
    assert mnd.load_csv(p)[rows[0]["date"]]["aircraft_total"] == 3


def test_ensure_seeded_bootstraps_package_seed(tmp_path):
    """First-run bootstrap: packaged seed -> register, idempotent."""
    p = tmp_path / "mnd_daily.csv"
    if not mnd.ensure_seeded(p):
        pytest.skip("seed resource not packaged")
    assert p.exists()
    data = mnd.load_csv(p)
    assert len(data) >= 400  # 421 official days
    assert all(len(k) == 10 and k[4] == "-" for k in data)  # ISO dates
    assert mnd.ensure_seeded(p) is False  # never overwrites an existing register


def test_load_seed_csv_matches_shape(tmp_path):
    seed = Path(mnd.__file__).parent / "data" / "mnd_summary_seed.csv"
    if not seed.exists():
        pytest.skip("seed not present")
    data = mnd.load_csv(seed)
    assert len(data) >= 400
    first = data["2025-10-01"]
    assert first["aircraft_total"] == 12
    assert first["vessels_naval"] == 8
