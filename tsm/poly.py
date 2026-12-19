# -*- coding: utf-8 -*-
"""tsm poly — prediction-market odds for a China-Taiwan conflict.

Ported (Python stdlib rework) from hanschn/taiwan-strait-sentinel
lib/markets.ts (unlicensed upstream; ideas + verified slugs used, code
rewritten from scratch — no verbatim copy). Key upstream design rules kept:
  - multiple live sources, blended by weight (real money > play money)
  - per-source spread shown
  - last-good snapshot cached; NEVER invent a number when all sources fail
Curated slugs verified 2026-06 upstream; re-verify if all sources return null.
"""

import json
import time
from pathlib import Path

from tsm import paths, sources
from tsm.i18n import tr

POLY_SLUGS = [
    "china-x-taiwan-military-clash-before-2027",
    "will-china-invade-taiwan-before-2027",
    "will-china-invade-taiwan-by-june-30-2027",
]
MANIFOLD_SLUG = "will-china-attempt-to-invade-taiwan"
POLY_WEIGHT = 1.0   # real money
MANI_WEIGHT = 0.4   # play money


def fetch_polymarket(proxy=None) -> dict | None:
    """First active liquid market from candidate slugs."""
    for slug in POLY_SLUGS:
        url = f"https://gamma-api.polymarket.com/markets?slug={slug}"
        try:
            arr = sources.http_get_json(url, proxy=proxy)
        except Exception:
            continue
        if not isinstance(arr, list) or not arr:
            continue
        m = arr[0]
        if m.get("closed") or m.get("active") is False:
            continue
        try:
            prices = m.get("outcomePrices")
            if isinstance(prices, str):
                try:
                    prices = json.loads(prices)
                except json.JSONDecodeError:
                    # some Gamma responses give "0.93,0.07" plain
                    prices = prices.split(",")
            yes = float(prices[0])
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
            continue
        if not 0.0 <= yes <= 1.0:
            continue
        return {
            "name": "Polymarket", "kind": "real", "prob": yes,
            "volume": float(m.get("volume") or 0),
            "question": m.get("question") or slug,
            "url": f"https://polymarket.com/event/{m.get('slug') or slug}",
        }
    return None


def fetch_manifold(proxy=None) -> dict | None:
    url = f"https://api.manifold.markets/v0/slug/{MANIFOLD_SLUG}"
    try:
        m = sources.http_get_json(url, proxy=proxy)
    except Exception:
        return None
    if not isinstance(m, dict) or m.get("isResolved"):
        return None
    prob = m.get("probability")
    if not isinstance(prob, (int, float)) or not 0.0 <= prob <= 1.0:
        return None
    return {
        "name": "Manifold", "kind": "play", "prob": float(prob),
        "volume": float(m.get("volume") or 0),
        "question": m.get("question") or MANIFOLD_SLUG,
        "url": m.get("url") or f"https://manifold.markets/{MANIFOLD_SLUG}",
    }


def blend(sources_found: list[dict]) -> float | None:
    if not sources_found:
        return None
    wsum = sum(POLY_WEIGHT if s["kind"] == "real" else MANI_WEIGHT for s in sources_found)
    return sum(s["prob"] * (POLY_WEIGHT if s["kind"] == "real" else MANI_WEIGHT)
               for s in sources_found) / wsum


def load_snapshot(path: Path | None = None) -> dict | None:
    path = path or paths.markets_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_snapshot(snap: dict, path: Path | None = None) -> None:
    path = path or paths.markets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def gather(proxy=None) -> dict:
    found = [s for s in (fetch_polymarket(proxy), fetch_manifold(proxy)) if s]
    if found:
        snap = {"prob": blend(found), "sources": found,
                "updatedAt": time.time()}
        save_snapshot(snap)
        snap["source"] = "live"
        return snap
    cached = load_snapshot()
    if cached:
        cached["source"] = "cached"
        return cached
    return {"prob": None, "sources": [], "source": "unavailable"}


def _vol(v: float) -> str:
    if v >= 1e9:
        return f"${v / 1e9:.2f}B"
    if v >= 1e6:
        return f"${v / 1e6:.1f}M"
    if v >= 1e3:
        return f"${v / 1e3:.1f}K"
    return f"${v:.0f}"


def render(snap: dict) -> str:
    lines = []
    if snap["prob"] is None:
        lines.append(tr("[WARN] no prediction-market data (all sources unreachable, "
                        "no cached snapshot)"))
        return "\n".join(lines)
    origin = snap.get("source", "live")
    if origin == "cached":
        age_min = int((time.time() - snap.get("updatedAt", 0)) / 60)
        lines.append(tr(f"[WARN] live sources unreachable; showing cached snapshot "
                        f"(age {age_min} min)"))
    lines.append(tr(f"blended P(动武) = {snap['prob'] * 100:.1f}%  [{origin}]"))
    probs = [s["prob"] for s in snap["sources"]]
    if len(probs) >= 2:
        lines.append(tr(f"source spread: {min(probs) * 100:.1f}% – {max(probs) * 100:.1f}%"))
    for s in snap["sources"]:
        w = POLY_WEIGHT if s["kind"] == "real" else MANI_WEIGHT
        # per-source lines carry raw market data (question/URL) — not translated
        lines.append(f"  {s['name']:<10} {s['prob'] * 100:5.1f}%  w={w}  "
                     f"vol={_vol(s['volume'])}  {s['url']}")
    return "\n".join(lines)


def run(args) -> int:
    snap = gather(proxy=args.proxy)
    print(render(snap))
    print(tr("Market odds are crowd beliefs, not forecasts; play money is down-weighted."))
    return 0
