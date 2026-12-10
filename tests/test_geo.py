# -*- coding: utf-8 -*-
"""Tests for tsm.geo constants."""

from tsm import geo


def test_bbox_order_and_range():
    west, south, east, north = geo.STRAIT_BBOX
    assert west < east and south < north
    assert 115 <= west <= 125 and 18 <= south <= 28


def test_grid_points_inside_bbox():
    west, south, east, north = geo.STRAIT_BBOX
    assert len(geo.GRID_POINTS) == 5
    for lat, lon in geo.GRID_POINTS:
        assert south <= lat <= north and west <= lon <= east


def test_month_scores_shape():
    assert set(geo.MONTH_WINDOW_SCORES) == set(range(1, 13))
    for month, score in geo.MONTH_WINDOW_SCORES.items():
        assert 0 <= score <= 10


def test_month_scores_top2_are_april_october():
    top2 = sorted(geo.MONTH_WINDOW_SCORES, key=geo.MONTH_WINDOW_SCORES.get, reverse=True)[:2]
    assert top2 == [4, 10]
