# -*- coding: utf-8 -*-
"""tsm sat — truecolor satellite image of the strait from NASA GIBS WMTS.

Free, no auth. Layer: MODIS_Terra_CorrectedReflectance_TrueColor (VIIRS_SNPP
truecolor stopped 2026-11-02 per GIBS capabilities; NOAA21 coverage gaps).
GIBS data lags 1-3 days, so walk back from the requested date until a
non-empty tile day is found (max 10 days).

Geometry (EPSG:4326 TileMatrixSet "250m", 512px tiles, TopLeftCorner -180 90):
  z=4: 20x10 tiles, 18 deg each; z=5: 40x20, 9 deg; z=6: 80x40, 4.5 deg.

Stitching requires Pillow (optional). Without it, tiles are saved raw and
paths printed. Heuristic no-data check without Pillow: every tile < 15 KB.
"""

from datetime import date, timedelta
from pathlib import Path

from tsm import sources

DEFAULT_OUTDIR = Path.home() / ".local/share/tsm/sat"
LAYER_CANDIDATES = [  # first hit wins; VIIRS_SNPP stopped 2026-11-02 per GIBS caps
    "MODIS_Aqua_CorrectedReflectance_TrueColor",
    "MODIS_Terra_CorrectedReflectance_TrueColor",
]
EXT = "jpeg"
URL_TMPL = (
    "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/"
    "{layer}/default/{date}/250m/{z}/{row}/{col}." + EXT
)
MIN_TILE_BYTES = 15000  # below this a truecolor jpeg tile is no-data/black


def _tiles_for_bbox(bbox, z: int = 6):
    """Yield (row, col) tiles of the 250m TMS covering bbox at zoom z."""
    minlon, minlat, maxlon, maxlat = bbox
    deg = 18.0 / 2 ** (z - 4)  # z=4 -> 18, z=5 -> 9, z=6 -> 4.5 (250m TMS)
    cols = range(int((minlon + 180) // deg), int((maxlon + 180) // deg) + 1)
    rows = range(int((90 - maxlat) // deg), int((90 - minlat) // deg) + 1)
    for r in rows:
        for c in cols:
            yield r, c


def tile_url(date_str: str, z: int, row: int, col: int, layer: str | None = None) -> str:
    return URL_TMPL.format(layer=layer or LAYER_CANDIDATES[0], date=date_str, z=z, row=row, col=col)


def _looks_like_data(tiles: list[bytes]) -> bool:
    try:
        from PIL import Image  # optional
        import io
        for raw in tiles:
            im = Image.open(io.BytesIO(raw)).convert("L")
            small = im.resize((32, 32))
            mean = sum(small.getdata()) / 1024
            if mean < 8.0:
                return False
        return True
    except ImportError:
        return all(len(raw) >= MIN_TILE_BYTES for raw in tiles)


def fetch_day(bbox, date_str: str, z: int = 6, proxy=None):
    """Fetch all tiles for one date across candidate layers.
    Returns (tiles, ok) — ok False on any HTTP failure or no-data tiles."""
    for layer in LAYER_CANDIDATES:
        tiles = []
        ok_all = True
        for r, c in _tiles_for_bbox(bbox, z):
            try:
                tiles.append(sources.http_get(tile_url(date_str, z, r, c, layer), proxy=proxy))
            except Exception:
                ok_all = False
                break
        if ok_all and _looks_like_data(tiles):
            return tiles, True
    return [], False


def save_image(bbox, date_str: str, outdir: Path | None = None, proxy=None, z: int = 6):
    """Walk back up to 10 days for usable data. Returns (path, used_date)."""
    outdir = Path(outdir or DEFAULT_OUTDIR)
    outdir.mkdir(parents=True, exist_ok=True)
    d0 = date.fromisoformat(date_str)
    for back in range(10):
        d = d0 - timedelta(days=back)
        ds = d.isoformat()
        tiles, ok = fetch_day(bbox, ds, z=z, proxy=proxy)
        if not ok:
            continue
        try:
            from PIL import Image
            import io
            n = len(tiles)
            side = int(n ** 0.5) or 1
            # tiles were collected row-major over rows x cols; reshape properly
            cols_n = len(set(c for _, c in _tiles_for_bbox(bbox, z)))
            rows_n = (n + cols_n - 1) // cols_n
            canvas = Image.new("RGB", (512 * cols_n, 512 * rows_n))
            for i, raw in enumerate(tiles):
                im = Image.open(io.BytesIO(raw)).convert("RGB")
                canvas.paste(im, (512 * (i % cols_n), 512 * (i // cols_n)))
            dest = outdir / f"{ds}.png"
            canvas.save(dest)
            return dest, ds
        except ImportError:
            for i, raw in enumerate(tiles):
                p = outdir / f"{ds}_{i}.{EXT}"
                p.write_bytes(raw)
            return outdir / f"{ds}_0.{EXT}", ds
    return None, date_str


def run(args) -> int:
    from tsm.geo import STRAIT_BBOX

    date_str = getattr(args, "date", None) or date.today().isoformat()
    try:
        date.fromisoformat(date_str)
    except ValueError:
        print(f"[FAIL] --date must be YYYY-MM-DD, got: {date_str}")
        return 2
    try:
        dest, used = save_image(STRAIT_BBOX, date_str, proxy=args.proxy)
    except Exception as e:
        print(f"[FAIL] GIBS download failed: {e}")
        return 1
    if dest is None:
        print(f"[FAIL] no GIBS data within 10 days back from {date_str}")
        return 1
    kb = dest.stat().st_size / 1024
    note = "" if used == date_str else f" (data lag: newest available {used})"
    print(f"[OK] saved {dest} ({kb:.0f} KB){note}")
    return 0
