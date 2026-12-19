# -*- coding: utf-8 -*-
"""tsm zones — manage the manual NOTAM/exercise-zone register (zones.json).

File format: {"zones": [{"name": str, "end_date": "YYYY-MM-DD",
                         "source": str(optional)}, ...]}
Only records facts the user supplies; no automated legislation.
"""

import json
from datetime import datetime
from pathlib import Path

from tsm import paths
from tsm.i18n import tr


def load_all(path: Path | None = None) -> list[dict]:
    path = path or paths.zones_path()
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("zones") or []
    except (OSError, json.JSONDecodeError):
        return []


def _save(zones: list[dict], path: Path | None) -> None:
    path = path or paths.zones_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"zones": zones}, ensure_ascii=False, indent=1),
                    encoding="utf-8")


def add(name: str, end_date: str, source: str = "", path: Path | None = None) -> int:
    # validate end_date: a malformed date would count as ACTIVE forever
    # (string compare "garbage" >= "0000" is True)
    try:
        datetime.strptime(end_date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"end_date must be YYYY-MM-DD, got: {end_date}")
    zones = load_all(path)
    zones = [z for z in zones if z.get("name") != name]
    zones.append({"name": name, "end_date": end_date, "source": source})
    _save(zones, path)
    return len(zones)


def remove(name: str, path: Path | None = None) -> int:
    zones = [z for z in load_all(path) if z.get("name") != name]
    _save(zones, path)
    return len(zones)


def active_count(path: Path | None = None) -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    return sum(1 for z in load_all(path) if (z.get("end_date") or "0000") >= today)


def render(path: Path | None = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    zones = load_all(path)
    if not zones:
        return tr("[OK] zones register empty")
    lines = [tr("name                          end_date    status   source")]
    for z in zones:
        status = (tr("ACTIVE") if (z.get("end_date") or "0000") >= today
                  else tr("expired"))
        lines.append(f"{z.get('name', '-'):<30}{z.get('end_date', '-'):<12}{status:<8}  {z.get('source', '-')}")
    return "\n".join(lines)


def run(args) -> int:
    if args.zones_cmd == "list":
        print(render())
        return 0
    if args.zones_cmd == "add":
        if not (args.name and args.end):
            print(tr("[FAIL] zones add needs --name and --end YYYY-MM-DD"))
            return 2
        try:
            n = add(args.name, args.end, args.source or "")
        except ValueError as e:
            print(tr(f"[FAIL] {e}"))
            return 2
        print(tr(f"[OK] zone added; register now holds {n} entries"))
        return 0
    if args.zones_cmd == "rm":
        n = remove(args.name or "")
        print(tr(f"[OK] zone removed; register now holds {n} entries"))
        return 0
    print(tr("[FAIL] unknown zones command"))
    return 2
