# -*- coding: utf-8 -*-
"""tsm cable — submarine cable fault status around Taiwan.

Ported from s0914712/taiwan-grayzone-monitor src/fetch_cable_status.py (MIT),
reworked to stdlib-only (custom HTMLParser table walker replaces
requests+bs4). Alias table (cable name -> slug) and status logic are
verbatim ports; see NOTICE.md. Source: MODA 海纜障礙狀況 table.
"""

import json
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin  # noqa: F401 (kept for parity with upstream)

from tsm import paths, sources
from tsm.i18n import tr
from tsm.sources import SourceUnavailable

MODA_URL = "https://moda.gov.tw/major-policies/subseacable/fault/1749"

# ── Cable Name → Slug Mapping (verbatim port from upstream, MIT) ──
CABLE_NAME_TO_SLUG = {
    "EAC1": "eac-c2c", "EAC2": "eac-c2c", "C2C": "eac-c2c",
    "東亞交匯一號": "eac-c2c", "東亞交匯二號": "eac-c2c", "市通市": "eac-c2c",
    "APCN2": "apcn-2", "亞太網路二號": "apcn-2",
    "APG": "asia-pacific-gateway-apg", "亞太閘道": "asia-pacific-gateway-apg",
    "亞太直達海纜": "asia-pacific-gateway-apg",
    "SJC2": "southeast-asia-japan-cable-2-sjc2", "東南亞日本二號": "southeast-asia-japan-cable-2-sjc2",
    "SJC": "southeast-asia-japan-cable-sjc",
    "PLCN": "pacific-light-cable-network-plcn", "太平洋光纜": "pacific-light-cable-network-plcn",
    "TPE": "trans-pacific-express-tpe-cable-system", "跨太平洋快線": "trans-pacific-express-tpe-cable-system",
    "FNAL": "flag-north-asia-loopreach-north-asia-loop",
    "RNAL": "flag-north-asia-loopreach-north-asia-loop",
    "北亞光纜": "flag-north-asia-loopreach-north-asia-loop", "北亞海纜": "flag-north-asia-loopreach-north-asia-loop",
    "FEA": "flag-europe-asia-fea",
    "TSE-1": "taiwan-strait-express-1-tse-1", "TSE1": "taiwan-strait-express-1-tse-1",
    "海峽光纜一號": "taiwan-strait-express-1-tse-1", "海峽光纜": "taiwan-strait-express-1-tse-1",
    "NCP": "new-cross-pacific-ncp-cable-system",
    "FASTER": "faster", "ADC": "asia-direct-cable-adc",
    "SMW3": "seamewe-3", "SEAMEWE3": "seamewe-3", "SEA-ME-WE 3": "seamewe-3",
    "H2": "h2-cable", "HKA": "hong-kong-americas-hka",
    "TGN-IA": "tata-tgn-intra-asia-tgn-ia",
    "海峽": "cross-straits-cable-network", "CAP-1": "cap-1", "CAP1": "cap-1",
    "Apricot": "new-cross-pacific-ncp-cable-system", "杏子海纜": "new-cross-pacific-ncp-cable-system",
    "杏子": "new-cross-pacific-ncp-cable-system",
    "TDM2": "cross-straits-cable-network", "TDM3": "cross-straits-cable-network",
    "TM3": "cross-straits-cable-network", "臺馬二號": "cross-straits-cable-network",
    "臺馬三號": "cross-straits-cable-network", "台馬二號": "cross-straits-cable-network",
    "台馬三號": "cross-straits-cable-network",
}


class _TableParser(HTMLParser):
    """Collect table rows as lists of cell texts (stdlib bs4 replacement)."""

    def __init__(self):
        super().__init__()
        self.rows: list[list[str]] = []
        self._in_table = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._in_table += 1
        elif self._in_table and tag == "tr" and self._row is None:
            self._row = []
        elif self._row is not None and tag in ("td", "th") and self._cell is None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag == "table" and self._in_table:
            self._in_table -= 1
        elif tag in ("td", "th") and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def extract_tables(html: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    cur: list[list[str]] | None = None
    p = _TableParser()
    p.feed(html)
    return p.rows


def parse_table_rows(html: str) -> list[list[str]]:
    """All tr cell-lists from the largest table on the page."""
    tables = re.findall(r"<table.*?</table>", html, re.S | re.I)
    if not tables:
        return []
    best = max(tables, key=len)
    p = _TableParser()
    p.feed(best)
    return [r for r in p.rows if any(c for c in r)]


def _roc_to_iso(date_str: str) -> str:
    """'114/10/7' -> '2025-10-07'; '' on failure."""
    try:
        parts = date_str.strip().split("/")
        if len(parts) == 3:
            return f"{int(parts[0]) + 1911:04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
    except (ValueError, IndexError):
        pass
    return ""


def _determine_status(fault_desc: str, repair_date_str: str) -> str:
    if "已修復" in fault_desc or "修復完成" in fault_desc:
        return "repaired"
    if repair_date_str:
        try:
            if datetime.strptime(repair_date_str, "%Y-%m-%d").date() < datetime.now().date():
                return "repaired"
        except ValueError:
            pass
    return "fault"


def _resolve_slug(name_zh: str, segment: str) -> str:
    for key, slug in CABLE_NAME_TO_SLUG.items():
        if key in segment:
            return slug
    for key, slug in CABLE_NAME_TO_SLUG.items():
        if key in name_zh:
            return slug
    return ""


def _extract_segment(name_zh: str) -> str:
    m = re.search(r"[（(]\s*([A-Za-z0-9\-/ ]+?)\s*[）)]", name_zh)
    if m:
        return m.group(1).strip()
    m = re.search(r"([A-Z][A-Z0-9\-]+)", name_zh)
    if m:
        return m.group(1)
    return name_zh.strip()


def parse_faults(html: str) -> list[dict]:
    rows = parse_table_rows(html)
    faults = []
    current = None
    for cells in rows:
        if len(cells) < 2 or not cells[0]:
            continue
        if len(cells) >= 5 and re.match(r"^\d+$", cells[0]):
            cable_name = cells[1]
            segment = _extract_segment(cable_name)
            name_zh = re.sub(r"[（(][A-Za-z0-9\-/ ]+[）)]", "", cable_name).strip()
            name_zh = re.sub(r"海纜系統$", "海纜", name_zh)
            fault_date = _roc_to_iso(cells[2])
            est_repair = _roc_to_iso(cells[5]) if len(cells) > 5 else ""
            status = _determine_status(cells[3], est_repair)
            entry = {
                "segment": segment,
                "name_zh": name_zh,
                "slug": _resolve_slug(name_zh, segment),
                "status": status,
                "fault_date": fault_date,
                "description_zh": cells[3],
                "alt_route": cells[4] if len(cells) > 4 else "",
                "estimated_repair": est_repair if status == "fault" else None,
                "repair_date": est_repair if status == "repaired" else None,
            }
            faults.append(entry)
            current = entry
        elif len(cells) >= 3 and current:
            fault_date = _roc_to_iso(cells[0])
            est_repair = _roc_to_iso(cells[3]) if len(cells) > 3 else ""
            status = _determine_status(cells[1], est_repair)
            faults.append({
                "segment": current["segment"], "name_zh": current["name_zh"],
                "slug": current["slug"], "status": status,
                "fault_date": fault_date, "description_zh": cells[1],
                "alt_route": cells[2] if len(cells) > 2 else "",
                "estimated_repair": est_repair if status == "fault" else None,
                "repair_date": est_repair if status == "repaired" else None,
            })
    return faults


def load_status(path: Path | None = None) -> dict | None:
    path = path or paths.cable_status_path()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_status(faults: list[dict], path: Path | None = None) -> Path:
    """Persist a faults snapshot (atomic write). Shared by cli run() and GUI."""
    path = path or paths.cable_status_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    snap = {"updated_at": datetime.now().isoformat(),
            "source": "數位發展部 海纜障礙狀況", "faults": faults}
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def run(args) -> int:
    from tsm.sources import http_get

    print(tr("[OK] MODA 海纜障礙狀況, fetching"))
    try:
        html = http_get(MODA_URL, proxy=args.proxy).decode("utf-8", "replace")
    except SourceUnavailable as e:
        cached = load_status()
        if cached:
            print(tr(f"[WARN] MODA unreachable ({e}); cached snapshot "
                     f"{cached.get('updated_at', '?')}"))
            print(render(cached.get("faults") or []))
            return 0
        print(tr(f"[WARN] MODA unreachable and no cache: {e}"))
        return 0
    faults = parse_faults(html)
    active = [f for f in faults if f["status"] == "fault"]
    status_path = save_status(faults)
    print(tr(f"[OK] {len(faults)} entries, {len(active)} active faults -> {status_path}"))
    print(render(faults))
    return 0


def render(faults: list[dict]) -> str:
    if not faults:
        return tr("  (no fault entries parsed)")
    lines = [tr("cable          seg     status   fault_date  estimated  description")]
    for f in faults:
        est = f.get("estimated_repair") or f.get("repair_date") or "-"
        lines.append(f"{f['name_zh']:<13} {f['segment']:<7} {f['status']:<8} "
                      f"{f['fault_date'] or '-':<11} {est:<10} {f['description_zh'][:36]}")
    return "\n".join(lines)
