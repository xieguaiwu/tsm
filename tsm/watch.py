# -*- coding: utf-8 -*-
"""tsm watch — loop wx+air+index, one status line per cycle.

Non-interactive by design (no TTY input loop): runs N cycles with an
interval, Ctrl+C exits cleanly (SIGINT default; cli.main already catches).
"""

import time
from datetime import datetime

from tsm import air, geo, index_, wx
from tsm.i18n import tr
from tsm.sources import SourceUnavailable


def one_cycle(proxy=None) -> str:
    ts = datetime.now().strftime("%m-%d %H:%M")
    # air
    military = suspect = total = None
    try:
        states = air.parse_states(air.fetch_states(proxy=proxy))
        summary = air.summarize(states)
        military, suspect, total = summary["military"], summary["suspect"], summary["total"]
        try:
            air.record(states)  # watch runs feed the 7d history too
        except OSError:
            pass
    except SourceUnavailable:
        pass
    # sea state max wave today
    wave_max = None
    try:
        fetched = wx.fetch_marine(geo.GRID_POINTS[:1], proxy=proxy)
        if not fetched[0].get("unavail"):
            wave = fetched[0]["daily"]["wave_height_max"][0]
            wave_max = None if wave is None else wave
    except SourceUnavailable:
        pass
    # index
    try:
        components, _notes = index_.gather(proxy=proxy)
        out = index_.compute(components)
        gzei, level = f"{out['gzei']:.1f}", out["level"]
    except Exception:
        gzei, level = "--", "--"
    parts = []
    parts.append(f"GZEI={gzei} {tr(level) if level != '--' else level}")
    parts.append(f"wave_max={'--' if wave_max is None else f'{wave_max:.1f}m'}")
    parts.append("aircraft=" + ("--" if total is None else
                                f"{total}({military}M/{suspect}S)"))
    return tr(f"[OK] {ts} " + " | ".join(parts))


def run(args) -> int:
    interval = max(1, args.interval)
    cycles = args.cycles
    done = 0
    while cycles <= 0 or done < cycles:
        print(one_cycle(proxy=args.proxy), flush=True)
        done += 1
        if cycles <= 0 or done < cycles:
            time.sleep(interval * 60)
    return 0
