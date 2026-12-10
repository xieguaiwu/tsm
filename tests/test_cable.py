# -*- coding: utf-8 -*-
"""Tests for tsm.cable — MODA fault table parsing (real page fixture)."""

from pathlib import Path

from tsm import cable


FIX = Path(__file__).parent / "fixtures" / "moda_fault.html"


def test_parse_real_moda_fixture():
    faults = cable.parse_faults(FIX.read_text(encoding="utf-8", errors="replace"))
    assert len(faults) >= 3  # TDM2 has multiple continuation rows
    tdm2 = [f for f in faults if f["segment"] == "TDM2"]
    assert tdm2, "TDM2 entry expected"
    assert tdm2[0]["slug"] == "cross-straits-cable-network"
    assert tdm2[0]["fault_date"] == "2025-10-07"
    assert all(f["status"] in ("fault", "repaired") for f in faults)


def test_roc_to_iso():
    assert cable._roc_to_iso("114/10/7") == "2025-10-07"
    assert cable._roc_to_iso("116/1/29") == "2027-01-29"
    assert cable._roc_to_iso("bad") == ""


def test_determine_status():
    assert cable._determine_status("斷纜", "") == "fault"
    assert cable._determine_status("已修復", "") == "repaired"
    assert cable._determine_status("斷纜", "2020-01-01") == "repaired"
    assert cable._determine_status("斷纜", "2099-01-01") == "fault"


def test_extract_segment():
    assert cable._extract_segment("臺馬二號海纜\n ( TDM2 )") == "TDM2"
    assert cable._extract_segment("APG 海纜") == "APG"


def test_resolve_slug_aliases():
    assert cable._resolve_slug("臺馬二號海纜", "TDM2") == "cross-straits-cable-network"
    assert cable._resolve_slug("海峽光纜一號", "TSE-1") == "taiwan-strait-express-1-tse-1"
