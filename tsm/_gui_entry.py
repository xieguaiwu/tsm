# -*- coding: utf-8 -*-
"""PyInstaller GUI entry point (`tsm-gui` onefile / TSM.app).

Lives inside the tsm package so PyInstaller's module analysis sees
tsm.gui directly; `--collect-all tsm` then pulls in the packaged seed
CSV (tsm/data/) that importlib.resources needs when frozen.

The GUI reads its saved proxy from gui_settings.json, so a bare
Namespace(proxy=None) is the correct CLI-equivalent invocation.
"""

import argparse
import sys

from tsm.gui import run


def main() -> int:
    return run(argparse.Namespace(proxy=None))


if __name__ == "__main__":
    sys.exit(main())
