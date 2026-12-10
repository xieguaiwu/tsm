# -*- coding: utf-8 -*-
"""tsm report — one-shot daily brief aggregating every data layer.

Layers: MND official counts, air live, sea state, cable faults,
prediction markets, GZEI. Saves a JSON snapshot for history.
"""

import json
import time
from datetime import date, datetime
from pathlib import Path

from tsm import air, cable, geo, mnd, poly, wx, index_ as idx
from tsm.sources import SourceUnavailable

SNAPSHOT_DIR = Path.home() / ".local/share/tsm/reports"


def _matsu_or_strait_cables(faults: list[dict]) -> list[str]:
    """Faults whose landing zone is in the strait / Matsu area (gray-zone focus)."""
    keys = ("臺馬", "台馬", "TDM", "TM", "海峽", "TSE", "淡水", "八里")
    out = []
    for f in faults:
        blob = f"{f.get('name_zh', '')}{f.get('description_zh', '')}"
        if any(k in blob for k in keys):
            out.append(f"{f.get('name_zh', '?')}({f.get('segment', '?')}) {f.get('description_zh', '')[:30]}")
    return out


def gather(proxy=None) -> dict:
    brief: dict = {"generated_at": datetime.now().isoformat()}

    # mnd official
    mroll = mnd.rolling(window=7)
    brief["mnd"] = {k: round(v, 2) if isinstance(v, float) else v for k, v in mroll.items()}

    # air live
    try:
        summary = air.summarize(air.parse_states(air.fetch_states(proxy=proxy)))
        brief["air_live"] = summary
    except SourceUnavailable:
        brief["air_live"] = None

    # sea state today
    try:
        fetched = wx.fetch_marine(geo.GRID_POINTS, proxy=proxy)
        ok = [d for d in fetched if not d.get("unavail")]
        if ok:
            wave_today = ok[0]["daily"]["wave_height_max"][0]
            brief["sea"] = {"wave_max_today": wave_today,
                            "class": wx.sea_state_class(wave_today) if wave_today is not None else None}
        else:
            brief["sea"] = None
    except SourceUnavailable:
        brief["sea"] = None

    # cable faults
    cached = cable.load_status()
    faults = (cached or {}).get("faults") or []
    active = [f for f in faults if f.get("status") == "fault"]
    brief["cable"] = {"active_faults": len(active),
                      "strait_matsu": _matsu_or_strait_cables(active)[:5]}

    # markets
    try:
        snap = poly.gather(proxy=proxy)
        brief["market"] = {"prob": snap.get("prob"), "source": snap.get("source")}
    except Exception:
        brief["market"] = {"prob": None, "source": "unavailable"}

    # gzei
    components, notes = idx.gather(proxy=proxy)
    out = idx.compute(components)
    brief["gzei"] = {"gzei": out["gzei"], "level": out["level"],
                     "confidence": out["confidence"]}
    return brief


def render(b: dict) -> str:
    d = b["generated_at"][:10]
    lines = [f"━━━ 台海动况简报 {d} ━━━"]
    m = b.get("mnd", {})
    lines.append(f"[MND官方] 7d均值: 共機 {m.get('aircraft', 0):.1f} 架次 | "
                 f"逾越中線 {m.get('crossed_median', 0):.1f} | 共艦 {m.get('naval', 0):.1f} "
                 f"({m.get('days', 0)} csv days)")
    a = b.get("air_live")
    if a:
        lines.append(f"[空情] {a['total']} 架在空 (military {a['military']} / "
                     f"suspect {a['suspect']}，启发式低置信)")
    s = b.get("sea")
    if s and s.get("wave_max_today") is not None:
        lines.append(f"[海况] 今日最大浪 {s['wave_max_today']:.1f} m → {s['class']}")
    c = b.get("cable", {})
    lines.append(f"[海缆] 活动故障 {c.get('active_faults', 0)} 条；海峡/马祖方向 "
                 f"{len(c.get('strait_matsu', []))} 条")
    for line in c.get("strait_matsu", []):
        lines.append(f"    - {line}")
    mk = b.get("market", {})
    if mk.get("prob") is not None:
        lines.append(f"[市场] P(动武) = {mk['prob'] * 100:.1f}% [{mk.get('source')}]")
    g = b.get("gzei", {})
    lines.append(f"[GZEI] {g.get('gzei', '--')} {g.get('level', '')} "
                 f"(confidence {g.get('confidence', '--')})")
    lines.append("启发式合成指标，非情报产品。")
    return "\n".join(lines)


def run(args) -> int:
    brief = gather(proxy=args.proxy)
    print(render(brief))
    if not args.no_save:
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        dest = SNAPSHOT_DIR / f"{date.today().isoformat()}.json"
        brief["saved_at"] = time.time()
        tmp = dest.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(brief, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(dest)
        print(f"[OK] snapshot -> {dest}")
    return 0
