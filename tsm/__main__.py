# -*- coding: utf-8 -*-
"""python -m tsm — cross-platform entry point.

Works everywhere the launcher script doesn't:
  Linux/macOS:  python3 -m tsm ...
  Windows:      py -m tsm ...
"""

import sys

from tsm.cli import main

if __name__ == "__main__":
    sys.exit(main())
