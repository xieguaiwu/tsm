# -*- coding: utf-8 -*-
"""tsm index — Gray-Zone Escalation Index (GZEI).

Formula is pre-registered in docs/formula.md (v0.1.1). Weights live there,
not here. This module: pure computation + assembly from live sources.

Level names use the fixed vocabulary: 低 / 中低 / 中 / 高 / 极高.
DISCLAIMER (always printed): GZEI 是启发式合成指标，非情报产品。
"""

import json
from datetime import datetime

from tsm import air, geo, mnd, paths, wx
from tsm.i18n import tr
from tsm.sources import SourceUnavailable

# weights — mirrored from docs/formula.md v0.3.0 (421-day MND calibration)
W = {"air": 0.40, "crossed": 0.15, "naval": 0.20, "sea": 0.15, "month": 0.10}
AIR_SATURATION = 25      # ≈ p90 of 421 official days (mean 8.8, p90 23, max 130)
CROSSED_SATURATION = 15  # median-line sorties; 205/421 days are 0, exercise days 17-90
NAVAL_SATURATION = 5     # active zones


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def level_of(gzei: float) -> str:
    if gzei >= 85:
        return "极高"
    if gzei >= 70:
        return "高"
    if gzei >= 50:
        return "中"
    if gzei >= 30:
        return "中低"
    return "低"


def load_zones(proxy=None) -> int | None:
    """Count active entries in the user-maintained zones.json.

    File format: {"zones": [{"name": str, "end_date": "YYYY-MM-DD", ...}, ...]}
    Returns None when the file is missing/unparsable (component UNAVAIL).
    """
    try:
        data = json.loads(paths.zones_path().read_text(encoding="utf-8"))
        zones = data.get("zones") or []
    except (OSError, json.JSONDecodeError):
        return None
    today = datetime.now().strftime("%Y-%m-%d")
    return sum(1 for z in zones if (z.get("end_date") or "0000") >= today)


def compute(components: dict) -> dict:
    """Pure function. components keys: air_norm, crossed_norm, naval_notam_norm,
    sea_state_invasion_favor, month_factor (0-1 floats) + zones_present,
    air_fallback bools."""
    zones_ok = bool(components.get("zones_present"))
    parts = {}
    for name, raw in (
        ("air_norm", components.get("air_norm")),
        ("crossed_norm", components.get("crossed_norm")),
        ("naval_notam_norm", components.get("naval_notam_norm")),
        ("sea_state_invasion_favor", components.get("sea_state_invasion_favor")),
        ("month_factor", components.get("month_factor")),
    ):
        if name == "naval_notam_norm" and not zones_ok:
            parts[name] = {"value": 0.0, "weight": W["naval"], "status": "UNAVAIL"}
            continue
        parts[name] = {"value": clamp01(raw or 0.0), "weight": W[_wkey(name)], "status": "OK"}
    total = sum(p["weight"] * p["value"] for p in parts.values())
    gzei = round(100.0 * total, 1)
    zones_ok = bool(components.get("zones_present"))
    air_fallback = bool(components.get("air_fallback"))
    confidence = "medium" if (zones_ok and not air_fallback) else "low"
    return {"gzei": gzei, "level": level_of(gzei), "parts": parts, "confidence": confidence}


def _wkey(part_name: str) -> str:
    return {"air_norm": "air", "crossed_norm": "crossed", "naval_notam_norm": "naval",
            "sea_state_invasion_favor": "sea", "month_factor": "month"}[part_name]


def gather(proxy=None) -> tuple[dict, list[str]]:
    """Collect components from live sources. Returns (components, notes)."""
    notes: list[str] = []
    # air: prefer official MND daily counts, then OpenSky history, then live snapshot
    mroll = mnd.rolling(window=7)
    air_fallback = True
    crossed_norm = 0.0
    if mroll["days"] >= 3:
        air_norm = mroll["aircraft"] / AIR_SATURATION
        crossed_norm = mroll["crossed_median"] / CROSSED_SATURATION
        air_fallback = False
        notes.append(tr(f"[OK] air: MND official 7d mean {mroll['aircraft']:.1f} sorties, "
                     f"crossed-median {mroll['crossed_median']:.1f} (over {mroll['days']} csv days)"))
    else:
        roll = air.rolling_avg(window=7)
        if roll["days"] >= 3:
            air_norm = roll["military_plus_suspect"] / AIR_SATURATION
            notes.append(tr(f"[OK] air: OpenSky 7d rolling mean {roll['military_plus_suspect']:.1f} "
                         f"over {roll['days']} recorded days (MND csv thin)"))
        else:
            air_norm = 0.0
            notes.append(tr("[WARN] no MND csv and air history thin ")
                         + f"({roll['days']}<3 days) — fallback to live snapshot")
            try:
                payload = air.fetch_states(proxy=proxy)
                states = air.parse_states(payload)
                summary = air.summarize(states)
                air.record(states)
                air_norm = (summary["military"] + summary["suspect"]) / AIR_SATURATION
                notes.append(tr(f"[OK] air live: {summary['military']} military / "
                             f"{summary['suspect']} suspect of {summary['total']}"))
            except SourceUnavailable as e:
                # raw exception text stays outside tr() (untrusted tail, W3)
                notes.append(tr("[WARN] air unavailable: ") + str(e))
    # sea state: calm-day ratio in next 14 days
    sea_favor = 0.0
    try:
        fetched = wx.fetch_marine(geo.GRID_POINTS, proxy=proxy)
        ok = [d for d in fetched if not d.get("unavail")]
        if ok:
            days = ok[0]["daily"]["time"]
            calm_days = 0
            total_days = 0
            for i in range(len(days)):
                waves = [d["daily"]["wave_height_max"][i] for d in ok]
                waves = [w for w in waves if w is not None]
                if not waves:
                    continue
                total_days += 1
                if max(waves) < 1.25:
                    calm_days += 1
            sea_favor = calm_days / total_days if total_days else 0.0
            notes.append(tr(f"[OK] wx: calm days {calm_days}/{total_days}"))
        else:
            notes.append(tr("[WARN] wx unavailable: all points failed"))
    except SourceUnavailable as e:
        notes.append(tr("[WARN] wx unavailable: ") + str(e))
    # zones
    n_zones = load_zones()
    if n_zones is None:
        notes.append(tr("[WARN] zones file missing: ") + str(paths.zones_path())
                     + " " + tr("(naval component UNAVAIL)"))
        naval_norm = None
        zones_ok = False
    else:
        naval_norm = n_zones / NAVAL_SATURATION
        zones_ok = True
        notes.append(tr(f"[OK] zones: {n_zones} active"))
    month = datetime.now().month
    components = {
        "air_norm": clamp01(air_norm) if air_norm is not None else 0.0,
        "crossed_norm": clamp01(crossed_norm),
        "naval_notam_norm": naval_norm,
        "sea_state_invasion_favor": sea_favor,
        "month_factor": geo.MONTH_WINDOW_SCORES[month] / 9.0,
        "zones_present": zones_ok,
        "air_fallback": air_fallback,
    }
    return components, notes


def render(out: dict, notes: list[str]) -> str:
    # notes are localized at construction; raw tails (exceptions, paths) must
    # NOT be re-run through tr() here (word map would hit untrusted text).
    lines = list(notes)
    lines.append(tr(f"GZEI = {out['gzei']:.1f}  level: {out['level']}  "
                    f"confidence: {out['confidence']}"))
    for name, p in out["parts"].items():
        mark = p["status"] if p["status"] != "OK" else f"{p['value']:.2f}"
        lines.append(f"  {name:<24} w={p['weight']:.2f}  {mark}")
    lines.append(tr("GZEI 是启发式合成指标，非情报产品。"))
    return "\n".join(lines)


def run(args) -> int:
    components, notes = gather(proxy=args.proxy)
    out = compute(components)
    print(render(out, notes))
    return 0
