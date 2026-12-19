# -*- coding: utf-8 -*-
"""tsm wx — 14-day sea-state forecast for the Taiwan Strait via Open-Meteo Marine.

Sea-state thresholds (literature-derived, see docs/formula.md):
  <1.25 m  calm      small-craft safe
  <1.9 m   rough     ferry-scale ships struggle
  >=1.9 m  prohibitive   matches NE monsoon 2-3 m "no-go" seas
"""

from datetime import datetime

from tsm import geo, sources
from tsm.i18n import tr

MARINE_URL = (
    "https://marine-api.open-meteo.com/v1/marine"
    "?latitude={lat}&longitude={lon}"
    "&daily=wave_height_max,wind_speed_10m_max"
    "&forecast_days=14&timezone=Asia%2FTaipei"
)


def sea_state_class(max_wave_m: float) -> str:
    if max_wave_m >= 2.0:
        return "prohibitive"
    if max_wave_m >= 1.25:
        return "rough"
    return "calm"


def fetch_marine(points, proxy=None):
    """Return one dict per point. Failed points carry {'unavail': True}."""
    results = []
    for lat, lon in points:
        url = MARINE_URL.format(lat=lat, lon=lon)
        try:
            results.append(sources.http_get_json(url, proxy=proxy))
        except Exception:
            results.append({"unavail": True})
    return results

def _fmt(w):
    return "  --" if w is None else f"{w:4.1f}"


def render_table(fetched):
    """Render the 14-day grid: rows = days, columns = points (max wave, m)."""
    ok = [d for d in fetched if not d.get("unavail")]
    if not ok:
        return tr("[FAIL] no marine data available (all points unavailable)")
    days = ok[0]["daily"]["time"]
    lines = []
    header_pts = " | ".join(f"P{i + 1}" for i in range(len(fetched)))
    lines.append(f"date       max  {header_pts}")
    for day_idx, day in enumerate(days):
        cells = []
        warn = False
        for point_data in fetched:
            if point_data.get("unavail"):
                cells.append("  --")
                continue
            wave = point_data["daily"]["wave_height_max"][day_idx]
            cells.append(_fmt(wave))
            if wave is not None and wave >= 2.0:
                warn = True
        prefix = "[WARN]" if warn else "      "
        lines.append(f"{day} {prefix} " + " | ".join(cells))
    return "\n".join(lines)


def render_month_table() -> str:
    """Literature-constant amphibious-window table, best months first."""
    scores = geo.MONTH_WINDOW_SCORES
    rows = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    lines = [tr("month window (literature constants; 10 = best):")]
    for month, score in rows:
        lines.append(f"  {month:2d}  {score:.1f}")
    now_month = datetime.now().month
    lines.append(tr(f"current month {now_month:2d}: score {scores[now_month]:.1f}/10"))
    return "\n".join(lines)


def run(args) -> int:
    fetched = fetch_marine(geo.GRID_POINTS, proxy=args.proxy)
    print(tr("[OK] Open-Meteo Marine, 5 strait points, 14-day daily max wave height"))
    print(render_table(fetched))
    print()
    print(render_month_table())
    print(tr("GZEI is a heuristic composite index, not an intelligence product."))
    return 0
