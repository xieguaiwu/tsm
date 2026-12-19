# -*- coding: utf-8 -*-
"""tsm mnd — official daily PLA activity counts from Taiwan MND.

Ported from madeye/taiwan-strait-monitor (MIT), scraper/fetcher.py +
scraper/parser.py, reworked to stdlib-only (urllib + html.parser, no
requests/bs4/lxml). Regex extraction tables are verbatim ports; upstream
credit and license in NOTICE.md. Data seed: upstream data/summary.csv.

MND publishes daily reports: 共機N架次 / 逾越中線N架次 / 共艦N艘 / 公務船N艘.
Report window: 0600 to 0600 (UTC+8), dates are ROC calendar (民國 +1911).
"""

import json
import re
from datetime import datetime
from html.parser import HTMLParser
from importlib.resources import files as _resource_files
from pathlib import Path
from urllib.parse import urljoin

from tsm import paths, sources
from tsm.i18n import tr
from tsm.sources import SourceUnavailable

BASE_URL = "https://www.mnd.gov.tw"
LIST_URL = ("https://www.mnd.gov.tw/PublishTable.aspx"
            "?Types=%E5%8D%B3%E6%99%82%E8%BB%8D%E4%BA%8B%E5%8B%95%E6%85%8B"
            "&title=%E5%9C%8B%E9%98%B2%E6%B6%88%E6%81%AF")

CSV_HEADER = "date,aircraft_total,crossed_median,entered_adiz,vessels_naval,vessels_official\n"
SEED_RESOURCE = "data/mnd_summary_seed.csv"  # packaged 421-day official seed

# ported from scraper/parser.py (MIT) — zone centroids for region labels
ZONE_CENTROIDS = {
    "north": (25.5, 121.0),
    "central": (24.8, 120.0),
    "southwest": (22.5, 119.5),
    "southeast": (22.5, 121.5),
    "south": (22.0, 120.5),
}


class _TextExtractor(HTMLParser):
    """Collect text content and <img src> URLs (stdlib bs4 replacement)."""

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.imgs: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        if tag == "img":
            for k, v in attrs:
                if k == "src" and v:
                    self.imgs.append(v)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def html_to_text(html: str) -> str:
    p = _TextExtractor()
    p.feed(html)
    return "\n".join(p.parts)


def parse_roc_date_compact(date_str: str) -> str:
    """'115.03.19' -> '2026-03-19'."""
    parts = date_str.strip().split(".")
    year, month, day = int(parts[0]) + 1911, int(parts[1]), int(parts[2])
    return f"{year:04d}-{month:02d}-{day:02d}"


def parse_roc_date_prose(text: str) -> str:
    """'中華民國115年3月18日' -> '2026-03-18'."""
    m = re.search(r"(\d+)年(\d+)月(\d+)日", text)
    if not m:
        raise ValueError(f"Cannot parse ROC date from: {text}")
    return f"{int(m.group(1)) + 1911:04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def parse_list_page(html: str) -> list[dict]:
    """List page -> [{id, date, url}] newest-first. Regex port of upstream."""
    reports = []
    for href_m in re.finditer(r'href="([^"]*news/plaact/(\d+)[^"]*)"', html):
        url, report_id = href_m.group(1), href_m.group(2)
        date_str = ""
        # compact ROC date near the link (upstream scans link parent text)
        window = html[max(0, href_m.start() - 200): href_m.end() + 200]
        dm = re.search(r"(\d{2,3}\.\d{1,2}\.\d{1,2})", window)
        if dm:
            try:
                date_str = parse_roc_date_compact(dm.group(1))
            except (ValueError, IndexError):
                date_str = ""
        reports.append({"id": report_id, "date": date_str, "url": url})
    return reports


def parse_detail_page(html: str) -> dict:
    """Detail page -> structured counts. Regex table ported verbatim (MIT)."""
    text = html_to_text(html)
    squashed = re.sub(r"\s+", "", text)  # counts may be split by tags/newlines

    period_m = re.search(
        r"(\d+)年(\d+)月(\d+)日[^至]*0600時至(?:(\d+)年)?(\d+)月(\d+)日[^0-9]*0600時",
        squashed)
    if not period_m:
        raise ValueError("Cannot find date period in detail page")
    start_year, start_month, start_day = (int(period_m.group(i)) for i in (1, 2, 3))
    end_year = int(period_m.group(4)) if period_m.group(4) else start_year
    end_month, end_day = int(period_m.group(5)), int(period_m.group(6))
    end_date = f"{end_year + 1911:04d}-{end_month:02d}-{end_day:02d}"

    aircraft_m = re.search(r"共機(\d+)架次", squashed)
    aircraft_total = int(aircraft_m.group(1)) if aircraft_m else 0

    median_m = re.search(r"逾越(?:海峽)?中線[^（(）)0-9]*(\d+)架次", squashed)
    crossed_median = int(median_m.group(1)) if median_m else 0

    adiz_m = re.search(r"進入[^0-9]*空域(\d+)架次", squashed)
    entered_adiz = int(adiz_m.group(1)) if adiz_m else crossed_median

    adiz_regions = []
    for label, key in (("北部", "north"), ("中部", "central"), ("西南", "southwest")):
        if label in squashed and "空域" in squashed:
            adiz_regions.append(key)
    if ("東南" in squashed or "東部" in squashed) and "空域" in squashed:
        adiz_regions.append("southeast")
    if re.search(r"南部(?!.*西南)", squashed) and "空域" in squashed:
        adiz_regions.append("south")

    naval_m = re.search(r"共艦(\d+)艘", squashed)
    official_m = re.search(r"公務船(\d+)艘", squashed)

    map_image_url = ""
    for img in re.finditer(r'<img[^>]+src="([^"]+)"', html):
        if "NewUpload" in img.group(1) and img.group(1).upper().endswith(".JPG"):
            map_image_url = img.group(1)
            break

    return {
        "date": end_date,
        "aircraft_total": aircraft_total,
        "crossed_median": crossed_median,
        "entered_adiz": entered_adiz,
        "adiz_regions": adiz_regions,
        "vessels_naval": int(naval_m.group(1)) if naval_m else 0,
        "vessels_official": int(official_m.group(1)) if official_m else 0,
        "map_image_url": urljoin(BASE_URL, map_image_url) if map_image_url else "",
    }


def _seed_text() -> str | None:
    """Seed CSV shipped inside the package (works from wheel/sdist/repo).

    Primary source: tsm/seed_data.py module constant (plain bytecode —
    bundled by PyInstaller deterministically on every Python version).
    Fallback: importlib.resources data file (kept for wheel/dev parity).
    """
    try:
        from tsm.seed_data import SEED_CSV
        if SEED_CSV:
            return SEED_CSV
    except Exception:
        pass
    try:
        res = _resource_files("tsm").joinpath(SEED_RESOURCE)
        if res.is_file():
            return res.read_text(encoding="utf-8")
    except Exception:
        pass
    return None


def ensure_seeded(path: Path | None = None) -> bool:
    """First-run bootstrap: copy the packaged 421-day official seed into the
    register when it does not exist yet. Returns True if seeding happened.
    Never overwrites an existing register."""
    path = path or paths.mnd_csv()
    if path.exists():
        return False
    text = _seed_text()
    if not text:
        return False
    # normalize to the 6-column register header (seed carries a legacy
    # trailing map_image column from upstream)
    rows = [CSV_HEADER.strip()]
    for line in text.strip().splitlines()[1:]:
        parts = line.split(",")
        if len(parts) >= 6 and re.match(r"\d{4}-\d{2}-\d{2}$", parts[0]):
            rows.append(",".join(parts[:6]))
    if len(rows) < 2:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    tmp.write_text("\n".join(rows) + "\n", encoding="utf-8")
    tmp.replace(path)
    return True


def load_csv(path: Path | None = None) -> dict[str, dict]:
    path = path or paths.mnd_csv()
    out: dict[str, dict] = {}
    try:
        lines = path.read_text(encoding="utf-8").strip().splitlines()[1:]
    except OSError:
        return out
    for line in lines:
        parts = line.split(",")
        if len(parts) >= 6 and re.match(r"\d{4}-\d{2}-\d{2}$", parts[0]):
            out[parts[0]] = {
                "date": parts[0],
                "aircraft_total": int(parts[1] or 0),
                "crossed_median": int(parts[2] or 0),
                "entered_adiz": int(parts[3] or 0),
                "vessels_naval": int(parts[4] or 0),
                "vessels_official": int(parts[5] or 0),
            }
    return out


def upsert_csv(rows: list[dict], path: Path | None = None) -> int:
    path = path or paths.mnd_csv()
    existing = load_csv(path)
    for r in rows:
        existing[r["date"]] = r
    ordered = sorted(existing.values(), key=lambda d: d["date"])
    path.parent.mkdir(parents=True, exist_ok=True)
    # atomic write: crash mid-write must not corrupt the register
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(CSV_HEADER)
        for d in ordered:
            f.write(f"{d['date']},{d['aircraft_total']},{d['crossed_median']},"
                    f"{d['entered_adiz']},{d['vessels_naval']},{d['vessels_official']}\n")
    tmp.replace(path)
    return len(ordered)


def rolling(path: Path | None = None, window: int = 7) -> dict:
    """7-day means of official counts (tail of CSV)."""
    days = sorted(load_csv(path).values(), key=lambda d: d["date"])[-window:]
    if not days:
        return {"days": 0, "aircraft": 0.0, "crossed_median": 0.0, "naval": 0.0}
    n = len(days)
    return {
        "days": n,
        "aircraft": sum(d["aircraft_total"] for d in days) / n,
        "crossed_median": sum(d["crossed_median"] for d in days) / n,
        "naval": sum(d["vessels_naval"] for d in days) / n,
    }


def fetch_latest(n_days: int = 3, proxy=None) -> list[dict]:
    """Fetch newest n_days reports from MND site. Returns parsed dicts."""
    from tsm.sources import http_get

    n_days = max(1, min(int(n_days), 30))
    list_html = http_get(LIST_URL, proxy=proxy).decode("utf-8", "replace")
    entries = parse_list_page(list_html)[:n_days]
    out = []
    for e in entries:
        url = urljoin(BASE_URL, e["url"])
        detail_html = http_get(url, proxy=proxy).decode("utf-8", "replace")
        try:
            report = parse_detail_page(detail_html)
        except ValueError:
            continue
        report["report_id"] = e["id"]
        out.append(report)
    return out


def run(args) -> int:
    print(tr(f"[OK] Taiwan MND PLA daily reports, fetching latest {args.days}"))
    try:
        reports = fetch_latest(args.days, proxy=args.proxy)
    except SourceUnavailable as e:
        print(tr(f"[WARN] MND site unavailable: {e}"))
        return 0
    if reports:
        total = upsert_csv(reports)
        print(tr(f"[OK] upserted {len(reports)} reports; register now {total} days "
                 f"({paths.mnd_csv()})"))
        for r in reports:
            print(tr(f"  {r['date']}  共機{r['aircraft_total']} 架次 "
                     f"(中線 {r['crossed_median']}) 共艦{r['vessels_naval']} "
                     f"公務船{r['vessels_official']}  區域: {','.join(r['adiz_regions']) or '-'}"))
    else:
        print(tr("[WARN] no reports parsed today"))
    roll = rolling(window=7)
    print(tr(f"[OK] 7d mean: aircraft {roll['aircraft']:.1f}, crossed-median "
             f"{roll['crossed_median']:.1f}, naval {roll['naval']:.1f} "
             f"(over {roll['days']} csv days)"))
    print(tr("Counts are official ROC MND aggregates; 0600-0600 UTC+8 window."))
    return 0
