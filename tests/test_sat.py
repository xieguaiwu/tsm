# -*- coding: utf-8 -*-
"""Tests for tsm.sat — tile geometry + fetch/save logic (no network)."""

from pathlib import Path

import pytest

from tsm import sat

pil_image = pytest.importorskip("PIL.Image", reason="Pillow optional (satellite stitching)")
Image = pil_image
from tsm.geo import STRAIT_BBOX


def test_tiles_for_bbox_zoom6():
    tiles = list(sat._tiles_for_bbox(STRAIT_BBOX, 6))
    # 4.5 deg tiles: cols 66-67 (117-124E), rows 14-15 (21-26.5N)
    assert tiles == [(14, 66), (14, 67), (15, 66), (15, 67)]


def test_tile_url_shape():
    url = sat.tile_url("2026-12-08", 6, 14, 66, layer="MODIS_Aqua_CorrectedReflectance_TrueColor")
    assert "MODIS_Aqua_CorrectedReflectance_TrueColor" in url
    assert "/250m/6/14/66.jpeg" in url
    assert "/default/2026-12-08/" in url


def _png_bytes(color):
    import io
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


def test_looks_like_data_rejects_black():
    black = [_png_bytes((0, 0, 0))] * 4
    assert sat._looks_like_data(black) is False


def test_looks_like_data_accepts_colorful():
    tiles = [_png_bytes((40 + i * 20, 60, 90)) for i in range(4)]
    assert sat._looks_like_data(tiles) is True


def test_save_image_walks_back(monkeypatch, tmp_path):
    calls = []

    def fake_fetch(bbox, ds, z=6, proxy=None):
        calls.append(ds)
        if len(calls) < 3:  # first two days: black no-data
            return [], False
        return [_png_bytes((50, 60, 70))] * 4, True

    monkeypatch.setattr(sat, "fetch_day", fake_fetch)
    dest, used = sat.save_image(STRAIT_BBOX, "2026-12-11", outdir=tmp_path)
    assert len(calls) == 3
    assert used == "2026-12-09"
    assert Path(dest).exists()
    im = Image.open(dest)
    assert im.size == (1024, 1024)


def test_save_image_gives_up_after_10(monkeypatch, tmp_path):
    monkeypatch.setattr(sat, "fetch_day", lambda *a, **k: ([], False))
    dest, used = sat.save_image(STRAIT_BBOX, "2026-12-11", outdir=tmp_path)
    assert dest is None and used == "2026-12-11"
