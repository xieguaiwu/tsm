# -*- coding: utf-8 -*-
"""tsm CLI entry point. Single-shot subcommands, no interactive TUI."""

import argparse
import sys

from tsm import __version__


def cmd_version(_args):
    print(f"tsm {__version__}")


def build_parser():
    p = argparse.ArgumentParser(
        prog="tsm",
        description="Taiwan Strait Monitor — public-data CLI (key-free).",
    )
    p.add_argument("--proxy", default=None,
                   help="HTTP proxy, e.g. http://127.0.0.1:7897. Default: read env.")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("wx", help="14-day sea-state forecast + amphibious window table")
    sub.add_parser("air", help="current aircraft over the strait (OpenSky, anonymous)")
    sub.add_parser("sat", help="download today's truecolor satellite image (NASA GIBS)")
    sub.add_parser("index", help="compute Gray-Zone Escalation Index (GZEI)")
    sub.add_parser("watch", help="loop wx+air+index every N minutes")
    sub.add_parser("version", help="print version")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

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
    else:
        parser.print_usage(sys.stderr)
        return 2

    try:
        return run(args) or 0
    except KeyboardInterrupt:
        print("\n[OK] interrupted, exiting")
        return 130


if __name__ == "__main__":
    sys.exit(main())
