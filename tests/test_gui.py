# -*- coding: utf-8 -*-
"""Tests for tsm.gui — pure helpers only; widget smoke skips without display."""

import json
import os
import sys

import pytest

from tsm import gui


# ─────────────────────────── settings I/O ───────────────────────────

def test_settings_roundtrip(tmp_path):
    p = tmp_path / "gui_settings.json"
    gui.save_settings({"proxy": "http://127.0.0.1:7897"}, path=p)
    assert gui.load_settings(path=p)["proxy"] == "http://127.0.0.1:7897"


def test_load_settings_missing_is_empty(tmp_path):
    assert gui.load_settings(path=tmp_path / "nope.json") == {}


def test_load_settings_corrupt_is_empty(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    assert gui.load_settings(path=p) == {}


def test_save_settings_atomic_no_tmp_leftover(tmp_path):
    p = gui.save_settings({"proxy": "http://x:1"}, path=tmp_path / "s.json")
    assert p.exists()
    assert not (tmp_path / "s.json.tmp").exists()


# ─────────────────────────── proxy resolution ───────────────────────────

def _clear_proxy_env(monkeypatch):
    for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY", "all_proxy"):
        monkeypatch.delenv(k, raising=False)


def test_resolve_proxy_priority(monkeypatch):
    _clear_proxy_env(monkeypatch)
    assert gui.resolve_proxy(cli_proxy="http://cli:1",
                             saved="http://saved:2") == "http://cli:1"
    assert gui.resolve_proxy(saved="http://saved:2") == "http://saved:2"
    assert gui.resolve_proxy() is None


def test_resolve_proxy_env_fallback(monkeypatch):
    _clear_proxy_env(monkeypatch)
    monkeypatch.setenv("https_proxy", "http://env:9")
    assert gui.resolve_proxy() == "http://env:9"
    monkeypatch.delenv("https_proxy")
    monkeypatch.setenv("http_proxy", "http://env8:8")
    assert gui.resolve_proxy() == "http://env8:8"


# ─────────────────────────── report snapshot selection ───────────────────────────

def test_latest_report_snapshot_picks_newest(tmp_path):
    old = tmp_path / "2026-12-10.json"
    new = tmp_path / "2026-12-11.json"
    old.write_text(json.dumps({"gzei": {"gzei": 1}}), encoding="utf-8")
    new.write_text(json.dumps({"gzei": {"gzei": 2}}), encoding="utf-8")
    os.utime(old, (1, 1))  # force mtime ordering regardless of write order
    assert gui.latest_report_snapshot(tmp_path)["gzei"]["gzei"] == 2


def test_latest_report_snapshot_skips_corrupt(tmp_path):
    (tmp_path / "a.json").write_text("{broken", encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    assert gui.latest_report_snapshot(tmp_path) == {"ok": True}


def test_latest_report_snapshot_missing_dir(tmp_path):
    assert gui.latest_report_snapshot(tmp_path / "void") is None


# ─────────────────────────── platform open helper ───────────────────────────

def test_open_command_construction(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert gui.open_command("C:\\x") == ["startfile", "C:\\x"]
    monkeypatch.setattr(sys, "platform", "darwin")
    assert gui.open_command("/tmp/x") == ["open", "/tmp/x"]
    monkeypatch.setattr(sys, "platform", "linux")
    assert gui.open_command("/tmp/x") == ["xdg-open", "/tmp/x"]


def test_open_in_system_dispatch_win32(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(os, "startfile",
                        lambda p: calls.append(("startfile", p)), raising=False)
    assert gui.open_in_system(tmp_path) == "startfile"
    assert calls == [("startfile", str(tmp_path))]


def test_open_in_system_dispatch_linux(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(sys, "platform", "linux")

    def fake_run(cmd, **kw):
        calls.append(cmd)

    monkeypatch.setattr(gui.subprocess, "run", fake_run)
    assert gui.open_in_system(tmp_path) == "xdg-open"
    assert calls == [["xdg-open", str(tmp_path)]]


# ─────────────────────────── formatters ───────────────────────────

def test_fmt_helpers():
    assert gui.fmt_wave(None) == "--"
    assert gui.fmt_wave(2.0) == "2.0"
    assert gui.fmt_prob(None) == "--"
    assert gui.fmt_prob(0.038) == "3.8%"


def test_overview_lines_empty():
    lines = gui.overview_lines(None)
    assert any("no report snapshot" in l for l in lines)


def test_overview_lines_full_brief():
    brief = {"generated_at": "2026-12-11T09:00:00",
             "gzei": {"gzei": 12.9, "level": "低", "confidence": "medium"},
             "mnd": {"aircraft": 8.8, "crossed_median": 1.2, "naval": 4.0,
                     "days": 421},
             "air_live": {"total": 35, "military": 0, "suspect": 1},
             "sea": {"wave_max_today": 2.4, "class": "prohibitive"},
             "cable": {"active_faults": 10, "strait_matsu": ["x"]},
             "market": {"prob": 0.038, "source": "live"}}
    lines = gui.overview_lines(brief)
    assert any("12.9" in l for l in lines)
    assert any("prohibitive" in l for l in lines)
    assert any("3.8%" in l for l in lines)
    assert any("421" in l for l in lines)


def test_overview_lines_tolerates_missing_sections():
    lines = gui.overview_lines({"generated_at": "2026-12-11T09:00",
                                "gzei": {"gzei": 5.0, "level": "低",
                                         "confidence": "low"}})
    assert any("5.0" in l for l in lines)
    assert any("unavailable" in l for l in lines)


def test_gzei_component_lines():
    out = {"gzei": 12.9, "level": "低", "confidence": "medium", "parts": {
        "air_norm": {"value": 0.25, "weight": 0.4, "status": "OK"},
        "naval_notam_norm": {"value": 0.0, "weight": 0.2, "status": "UNAVAIL"}}}
    lines = gui.gzei_component_lines(out)
    assert any("UNAVAIL" in l for l in lines)
    assert any("0.25" in l for l in lines)


# ─────────────────────────── CLI wiring ───────────────────────────

def test_cli_gui_subcommand():
    from tsm.cli import build_parser
    args = build_parser().parse_args(["gui", "--proxy", "http://x:1"])
    assert args.command == "gui" and args.proxy == "http://x:1"
    assert build_parser().parse_args(["gui"]).proxy is None


# ─────────────────────────── widget smoke (display-gated) ───────────────────────────

def _make_root():
    if not gui.TK_OK:
        return None
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        return root
    except Exception:
        return None


@pytest.fixture
def tk_root():
    root = _make_root()
    if root is None:
        pytest.skip("tkinter/display unavailable (headless)")
    yield root
    root.destroy()


def _isolated_gui(tk_root, tmp_path, monkeypatch):
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path))
    return gui.TsmGui(tk_root, proxy=None)


def test_gui_builds_nine_tabs(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    texts = [g.nb.tab(t, "text") for t in g.nb.tabs()]
    assert texts == gui.TAB_TITLES


def test_gui_overview_loads_snapshot(tk_root, tmp_path, monkeypatch):
    rdir = tmp_path / "reports"
    rdir.mkdir()
    (rdir / "2026-12-11.json").write_text(json.dumps(
        {"generated_at": "2026-12-11T09:00",
         "gzei": {"gzei": 5.0, "level": "低", "confidence": "low"}}),
        encoding="utf-8")
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    assert "5.0" in g.txt_overview.get("1.0", "end")
    assert g.gzei_big.cget("text") == "5.0"


def test_gui_settings_save(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.var_proxy.set("http://p:1")
    g.on_save_settings()
    assert gui.load_settings()["proxy"] == "http://p:1"


def test_gui_zone_add_rm(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.z_name.set("EX-1")
    g.z_end.set("2027-01-01")
    g.on_zone_add()
    assert len(g.tv_zones.get_children()) == 1
    g.tv_zones.selection_set(g.tv_zones.get_children()[0])
    g.on_zone_rm()
    assert not g.tv_zones.get_children()


def test_gui_zone_add_rejects_bad_date(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.z_name.set("BAD")
    g.z_end.set("garbage")
    g.on_zone_add()
    assert str(g.status.cget("foreground")) == "#b22222"  # red = error path
    assert "YYYY-MM-DD" in g.status.cget("text")
    assert not g.tv_zones.get_children()


def test_gui_mnd_local_refresh(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.on_mnd()  # seeded register may be absent in the isolated dir -> empty ok
    assert isinstance(g.tv_mnd.get_children(), tuple)
