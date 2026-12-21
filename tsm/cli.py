# -*- coding: utf-8 -*-
"""tsm CLI entry point. Single-shot subcommands, no interactive TUI."""

import argparse
import sys

from tsm import __version__, i18n


def cmd_version(_args):
    print(f"tsm {__version__}")


def build_parser():
    p = argparse.ArgumentParser(
        prog="tsm",
        description="Taiwan Strait Monitor — public-data CLI (key-free).",
    )
    # --proxy accepted both globally and after the subcommand
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--proxy", default=None,
                        help="HTTP proxy, e.g. http://127.0.0.1:7897. Default: read env.")
    p.add_argument("--proxy", default=None,
                   help="HTTP proxy, e.g. http://127.0.0.1:7897. Default: read env.")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, help=None, **kw):
        return sub.add_parser(name, help=help, parents=[common], **kw)

    add("wx", help="14-day sea-state forecast + amphibious window table")
    add("air", help="current aircraft over the strait (OpenSky, anonymous)")
    sp_sat = add("sat", help="download truecolor satellite image (NASA GIBS)")
    sp_sat.add_argument("--date", default=None, help="YYYY-MM-DD; default: newest available")
    sp_watch = add("watch", help="loop wx+air+index every N minutes")
    sp_watch.add_argument("--interval", type=int, default=30, help="minutes between cycles (default 30)")
    sp_watch.add_argument("--cycles", type=int, default=0, help="number of cycles; 0 = infinite")
    add("index", help="compute Gray-Zone Escalation Index (GZEI)")
    sp_mnd = add("mnd", help="official ROC MND daily PLA counts")
    sp_mnd.add_argument("--days", type=int, default=3, help="how many latest reports to fetch")
    sp_z = add("zones", help="manage the manual NOTAM/exercise register")
    zsub = sp_z.add_subparsers(dest="zones_cmd", required=True)
    zl = zsub.add_parser("list", help="list registered zones", parents=[common])
    za = zsub.add_parser("add", help="add a zone entry", parents=[common])
    za.add_argument("--name", required=True)
    za.add_argument("--end", required=True, help="end date YYYY-MM-DD")
    za.add_argument("--source", default="", help="source URL or note")
    zr = zsub.add_parser("rm", help="remove a zone entry by name", parents=[common])
    zr.add_argument("--name", required=True)
    add("cable", help="submarine cable fault status (MODA)")
    add("poly", help="prediction-market odds for a China-Taiwan conflict")
    sp_rep = add("report", help="daily brief: all layers + GZEI + JSON snapshot")
    sp_rep.add_argument("--no-save", action="store_true", help="skip JSON snapshot")
    add("gui", help="tkinter GUI (zero-dependency, 3-platform)")
    from tsm import webui as _webui
    sp_serve = add("serve", help="local web dashboard (browser, zero-dependency)")
    sp_serve.add_argument("--port", type=int, default=_webui.DEFAULT_PORT,
                          help=f"port to listen on (default {_webui.DEFAULT_PORT})")
    sp_serve.add_argument("--host", default="127.0.0.1",
                          help="bind address (default 127.0.0.1; "
                               "0.0.0.0 exposes to the LAN)")
    sp_serve.add_argument("--no-browser", action="store_true",
                          help="do not auto-open the browser")
    sub.add_parser("version", help="print version")
    return p


def _reconfigure_streams() -> None:
    """Force UTF-8 stdio so Chinese output survives cp936/cp1252 consoles.
    Best-effort: old Pythons or exotic streams may not support reconfigure."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _bootstrap_seed() -> None:
    """First run: copy the packaged 421-day MND seed into the register so
    GZEI's air component is meaningful immediately. Never overwrites."""
    try:
        from tsm import mnd
        mnd.ensure_seeded()
    except Exception:
        pass


def main(argv=None):
    _reconfigure_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    # language: TSM_LANG env > GUI settings lang field > system locale
    i18n.set_lang(i18n.resolve_lang())
    _bootstrap_seed()

    if args.command == "version":
        cmd_version(args)
        return 0


    # Wired in later tasks; missing modules fail loudly, not silently.
    if args.command == "wx":
        from tsm.wx import run
    elif args.command == "air":
        from tsm.air import run
    elif args.command == "sat":
        from tsm.sat import run
    elif args.command == "index":
        from tsm.index_ import run
    elif args.command == "watch":
        from tsm.watch import run
    elif args.command == "zones":
        from tsm.zones import run
    elif args.command == "mnd":
        from tsm.mnd import run
    elif args.command == "poly":
        from tsm.poly import run
    elif args.command == "cable":
        from tsm.cable import run
    elif args.command == "report":
        from tsm.report import run
    elif args.command == "gui":
        from tsm.gui import run
    elif args.command == "serve":
        from tsm.webui import run
    else:
        parser.print_usage(sys.stderr)
        return 2

    try:
        return run(args) or 0
    except KeyboardInterrupt:
        print("\n[OK] " + i18n.tr("interrupted, exiting"))
        return 130


if __name__ == "__main__":
    sys.exit(main())
