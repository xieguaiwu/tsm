# -*- coding: utf-8 -*-
"""Geographic constants for the Taiwan Strait monitor.

All coordinates are (lat, lon). BBOX order is (west, south, east, north).

Month amphibious-window scores are literature-derived constants:
northeast monsoon Oct-Mar produces 2-3 m seas (GlobalSecurity.org,
Medium/powermeridian), typhoon season Jun-Aug blocks amphibious ops
(Easton via warontherocks.com). Remaining windows: Mar-May and Sep-Oct;
April is the common optimum, October second (also matches PLA exercise
cadence: Joint Sword-2023 Apr, Strait Thunder-2025A Apr).
"""

# (west, south, east, north) — Taiwan Strait + adjacent waters
STRAIT_BBOX = (117.0, 21.0, 124.0, 26.5)

# 5 sampling points across the strait: (lat, lon)
GRID_POINTS = [
    (25.0, 119.5),
    (24.5, 120.0),
    (23.5, 119.0),
    (24.0, 119.8),
    (25.5, 120.5),
]

# month -> amphibious-window score (0-10), pre-registered in docs/formula.md
MONTH_WINDOW_SCORES = {
    1: 0.5,
    2: 1.0,
    3: 5.5,
    4: 9.0,
    5: 7.5,
    6: 3.0,
    7: 1.0,
    8: 1.5,
    9: 4.5,
    10: 8.0,
    11: 3.0,
    12: 1.0,
}
