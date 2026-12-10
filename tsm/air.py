# -*- coding: utf-8 -*-
"""tsm air — current traffic over the Taiwan Strait via OpenSky Network.

Anonymous OpenSky access: rate-limited (HTTP 429) — degrade gracefully.

Classification is a heuristic call list, NOT ground truth. It flags
military-looking traffic for human review. Sources of the hint tables:
- callsign-only-digits: PLA routine callsign convention (public trackers)
- RCH: US Air Force Air Mobility Command prefix
- ICAO typecodes: common military transports/AEW/Patrol (public lists)
Registered in docs/formula.md. Confidence: low — verify by eye.
"""

import re

from tsm import geo
from tsm.sources import SourceUnavailable, http_get_json

OPENSKY_URL = (
    "https://opensky-network.org/api/states/all"
    "?lamin={south}&lomin={west}&lamax={north}&lomax={east}"
)

# ICAO aircraft type codes that are military in this theatre (public lists)
MIL_TYPECODES = {
    "Y8", "Y9", "Y20", "H6", "JH7", "KJ2000", "KJ500", "IL76", "IL78",
    "C17", "C130", "KC135", "KC135R", "KC46", "E3TF", "E3", "P8", "P3",
    "U2", "B52", "RC135", "G550CAEW", "A400M", "A330MRTT", "E2T",
}

# callsign prefixes routinely used by military operators (public trackers)
MIL_CALLSIGN_HINTS = ("RCH", "SENTRY", "DRAGON", "JANET", "BOLT", "MAGMA",
                      "RAMPAGE", "PLA", "CSH", "CAP", "AV", "FJ", "XJ", "AR", "BD", "BG")

NUMERIC_CALLSIGN = re.compile(r"^\d{3,4}$")


def parse_states(payload: dict) -> list[dict]:
    """Normalize OpenSky 'states' arrays into dicts."""
    out = []
    for row in payload.get("states") or []:
        if len(row) < 11:
            continue
        out.append({
            "icao24": row[0],
            "callsign": (row[1] or "").strip(),
            "origin_country": row[2],
            "lon": row[5],
            "lat": row[6],
            "baro_alt": row[7],
            "on_ground": row[8],
            "velocity": row[9],
        })
    return out


def classify(state: dict, typecode: str | None = None) -> tuple[str, str]:
    """Return (class, reason). class in {military, suspect, civil, unknown}."""
    callsign = (state.get("callsign") or "").upper()
    if typecode and typecode.upper() in MIL_TYPECODES:
        return "military", f"typecode {typecode} in military list"
    if any(callsign.startswith(h) for h in MIL_CALLSIGN_HINTS):
        return "military", f"callsign prefix hit ({callsign})"
    if NUMERIC_CALLSIGN.match(callsign):
        return "suspect", "numeric-only callsign (PLA convention)"
    if callsign:
        return "civil", "no military indicator"
    return "unknown", "empty callsign"


def summarize(states: list[dict]) -> dict:
    counts = {"military": 0, "suspect": 0, "civil": 0, "unknown": 0}
    for st in states:
        counts[air_class(st)] += 1
    return {"total": len(states), **counts}


def air_class(state: dict) -> str:
    return classify(state)[0]


def render(states: list[dict]) -> str:
    summary = summarize(states)
    lines = [
        f"total {summary['total']} aircraft | military {summary['military']} "
        f"| suspect {summary['suspect']} | civil {summary['civil']} | unknown {summary['unknown']}",
    ]
    rows = []
    for st in states:
        cls, reason = classify(st)
        if cls in ("military", "suspect"):
            rows.append((cls, st))
    if rows:
        lines.append("-- military/suspect detail (low confidence, verify by eye) --")
        lines.append("class     callsign  lat     lon     vel(kts)  reason")
        for cls, st in rows:
            lines.append(
                f"{cls:<8}  {st.get('callsign') or '-':<8}  "
                f"{st.get('lat') or 0:<6.2f}  {st.get('lon') or 0:<6.2f}  "
                f"{(st.get('velocity') or 0) * 1.94384:<7.0f}  {classify(st)[1]}"
            )
    return "\n".join(lines)


def fetch_states(proxy=None):
    west, south, east, north = geo.STRAIT_BBOX
    url = OPENSKY_URL.format(south=south, west=west, north=north, east=east)
    return http_get_json(url, proxy=proxy)


def run(args) -> int:
    print("[OK] OpenSky anonymous, bbox 117-124E 21-26.5N")
    try:
        payload = fetch_states(proxy=args.proxy)
    except SourceUnavailable as e:
        print(f"[WARN] OpenSky unavailable: {e}")
        return 0
    states = parse_states(payload)
    print(render(states))
    print("Classification is heuristic, low confidence — not an intelligence product.")
    return 0
