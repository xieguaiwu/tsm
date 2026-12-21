# -*- coding: utf-8 -*-
"""Dump Python parser outputs for the repo fixtures as JSON.

Used by pwa/tests/run_tests.mjs to verify the JS port matches the Python
originals exactly. Pure function of the repo's tests/fixtures — offline.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root

from tsm import cable, mnd  # noqa: E402

FIX = Path(__file__).resolve().parents[2] / "tests" / "fixtures"

out = {
    "list_page": mnd.parse_list_page((FIX / "list_page.html").read_text(encoding="utf-8")),
    "detail_page": mnd.parse_detail_page((FIX / "detail_page.html").read_text(encoding="utf-8")),
    "moda_faults": cable.parse_faults((FIX / "moda_fault.html").read_text(encoding="utf-8")),
}
print(json.dumps(out, ensure_ascii=False, indent=1))
