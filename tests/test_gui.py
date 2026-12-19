# -*- coding: utf-8 -*-
"""Tests for tsm.gui — pure helpers only; widget smoke skips without display."""

import json
import os
import sys
from datetime import date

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


# ─────────────────────── GZEI level colors ───────────────────────

def test_gzei_colors_light_mapping():
    assert gui.gzei_colors("低")["fg"] == "#2e7d32"
    assert gui.gzei_colors("中低")["fg"] == "#f9a825"
    assert gui.gzei_colors("中")["fg"] == "#ef6c00"
    assert gui.gzei_colors("高")["fg"] == "#c62828"
    assert gui.gzei_colors("极高") == {"fg": "#ffffff", "bg": "#7f0000"}


def test_gzei_colors_unknown_is_muted_grey():
    assert gui.gzei_colors(None)["fg"] == gui.THEMES["light"]["muted_fg"]
    assert gui.gzei_colors("??")["bg"] == ""


def test_gzei_colors_dark_variants_differ_from_light():
    for lv in gui.GZEI_LEVELS:
        light, dark = gui.gzei_colors(lv), gui.gzei_colors(lv, "dark")
        if lv == "极高":
            continue  # dark-red plate is deliberately theme-invariant
        assert light["fg"] != dark["fg"]


def test_gzei_colors_invalid_theme_falls_back_to_light():
    assert gui.gzei_colors("低", "nope") == gui.gzei_colors("低", "light")


# ─────────────────────── row-tag threshold helpers ───────────────────────

def test_row_thresholds_constants_pinned():
    assert gui.ROW_THRESHOLDS["wave_green"] == 1.25
    assert gui.ROW_THRESHOLDS["wave_red"] == 3.0
    assert gui.ROW_THRESHOLDS["mnd_crossed"] == 0
    assert gui.ROW_THRESHOLDS["cable_stale_days"] == 30


def test_wave_row_tag_bands():
    assert gui.wave_row_tag([1.0, 0.8, None]) == "ok"      # < 1.25 green
    assert gui.wave_row_tag([1.25]) == "warn"              # boundary → amber
    assert gui.wave_row_tag([2.9, 1.0]) == "warn"          # 1.25–3 amber
    assert gui.wave_row_tag([3.0, 1.0]) == "warn"
    assert gui.wave_row_tag([3.1]) == "danger"             # > 3 red
    assert gui.wave_row_tag([None, None]) == "nodata"      # all missing → grey


def test_air_row_tag():
    assert gui.air_row_tag("military") == "military"
    assert gui.air_row_tag("suspect") == "suspect"
    assert gui.air_row_tag("civil") == ""
    assert gui.air_row_tag("unknown") == ""


def test_cable_row_tag():
    assert gui.cable_row_tag("fault", "2026-12-01") == "danger"
    assert gui.cable_row_tag("repaired", "2026-12-01") == "ok"
    assert gui.cable_row_tag("repaired", "2026-01-01",
                             today=date(2026, 12, 11)) == "stale"  # > 30d grey
    assert gui.cable_row_tag("repaired", "") == "nodata"
    assert gui.cable_row_tag(None, None) == "danger"  # unknown status = active


def test_mnd_row_tag():
    assert gui.mnd_row_tag(0) == ""
    assert gui.mnd_row_tag(3) == "warn"
    assert gui.mnd_row_tag("2") == "warn"      # csv string values tolerated
    assert gui.mnd_row_tag(None) == ""
    assert gui.mnd_row_tag("garbage") == ""


def test_contribution_tag_bands():
    assert gui.contribution_tag(0.9) == "contrib_high"
    assert gui.contribution_tag(0.6) == "contrib_high"
    assert gui.contribution_tag(0.4) == "contrib_mid"
    assert gui.contribution_tag(0.3) == "contrib_mid"
    assert gui.contribution_tag(0.1) == "contrib_low"
    assert gui.contribution_tag(None) == "contrib_low"


def test_air_error_message_three_actionable_parts():
    msg = gui.air_error_message(RuntimeError("SSL UNEXPECTED_EOF"))
    low = msg.lower()
    assert "network-layer" in low                       # ① what happened
    assert "settings" in low and "7897" in low          # ② how to fix
    assert "mnd" in low                                 # ③ unaffected layer
    assert "SNI" in msg or "sni" in low


# ─────────────────────── theme structure ───────────────────────

def test_themes_structure_light_and_dark():
    assert set(gui.THEMES) == {"light", "dark"}
    for name in ("light", "dark"):
        t = gui.THEMES[name]
        assert {"bg", "fg", "error_fg", "muted_fg", "selected_bg",
                "selected_fg", "tree_bg", "row_tags", "gzei"} <= set(t)
        assert set(t["gzei"]) == set(gui.GZEI_LEVELS)
        for tag in ("ok", "warn", "danger", "military", "suspect",
                    "stale", "nodata", "contrib_high", "contrib_mid",
                    "contrib_low"):
            assert tag in t["row_tags"]
            bg, fg = t["row_tags"][tag]
            assert isinstance(bg, str) and isinstance(fg, str)


def test_theme_row_tag_variants_differ():
    for tag in ("ok", "warn", "danger"):
        assert gui.THEMES["light"]["row_tags"][tag] != \
               gui.THEMES["dark"]["row_tags"][tag]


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


def test_gui_zone_add_error_color_survives_theme_switch(tk_root, tmp_path,
                                                       monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.z_name.set("BAD")
    g.z_end.set("garbage")
    g.on_zone_add()
    g.apply_theme("dark")
    assert str(g.status.cget("foreground")) == gui.THEMES["dark"]["error_fg"]


def test_gui_mnd_local_refresh(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.on_mnd()  # seeded register may be absent in the isolated dir -> empty ok
    assert isinstance(g.tv_mnd.get_children(), tuple)


# ─────────────────────── widget: colors / tags / theme ───────────────────────

def test_gui_apply_gzei_colors(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g._apply_gzei("高")
    assert str(g.gzei_big.cget("foreground")) == "#c62828"
    assert str(g.gzei_level.cget("foreground")) == "#c62828"
    g._apply_gzei("极高")
    assert str(g.gzei_big.cget("background")) == "#7f0000"
    assert str(g.gzei_big.cget("foreground")) == "#ffffff"
    g._apply_gzei(None)
    assert str(g.gzei_big.cget("foreground")) == gui.THEMES["light"]["muted_fg"]


def test_gui_snapshot_colors_status_and_text(tk_root, tmp_path, monkeypatch):
    rdir = tmp_path / "reports"
    rdir.mkdir()
    (rdir / "s.json").write_text(json.dumps(
        {"generated_at": "2026-12-11T09:00",
         "gzei": {"gzei": 90.0, "level": "极高", "confidence": "low"}}),
        encoding="utf-8")
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    assert g.gzei_big.cget("text") == "90.0"
    assert str(g.gzei_big.cget("foreground")) == "#ffffff"  # 极高 white-on-darkred
    assert str(g.gzei_big.cget("background")) == "#7f0000"
    assert "GZEI 90.0" in g.status.cget("text")
    assert str(g.status.cget("foreground")) == "#7f0000"    # status bar colored
    assert "gzei" in g.txt_overview.tag_names("2.0")       # summary line tinted


def test_gui_live_gzei_colors_components(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    out = {"gzei": 55.0, "level": "中", "confidence": "medium", "parts": {
        "air_norm": {"value": 0.9, "weight": 0.4, "status": "OK"},
        "crossed_norm": {"value": 0.4, "weight": 0.15, "status": "OK"},
        "naval_notam_norm": {"value": 0.0, "weight": 0.2, "status": "UNAVAIL"},
        "sea_state_invasion_favor": {"value": 0.1, "weight": 0.15,
                                     "status": "OK"},
        "month_factor": {"value": 0.5, "weight": 0.1, "status": "OK"}}}
    g.gzei_big.config(text="55.0")
    g._apply_gzei(out["level"])
    notes = ["note one"]
    comp = gui.gzei_component_lines(out)
    g._set_text(g.txt_overview, "\n".join(notes + [""] + comp))
    gzei_line = len(notes) + 2
    order = ["air_norm", "crossed_norm", "naval_notam_norm",
             "sea_state_invasion_favor", "month_factor"]
    tinted = {"air_norm", "crossed_norm", "sea_state_invasion_favor"}
    pairs = [(gzei_line + i, gui.contribution_tag(out["parts"][n]["value"]))
             for i, n in enumerate(order, start=1)
             if n in tinted and out["parts"][n]["status"] == "OK"]
    g._style_overview(gzei_line=gzei_line, pairs=pairs)
    assert str(g.gzei_big.cget("foreground")) == "#ef6c00"      # 中 orange
    assert "contrib_high" in g.txt_overview.tag_names(f"{gzei_line + 1}.0")
    assert "contrib_mid" in g.txt_overview.tag_names(f"{gzei_line + 2}.0")
    assert "contrib_low" in g.txt_overview.tag_names(f"{gzei_line + 4}.0")


def test_gui_theme_switch_persists(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    assert g.theme == "light"
    g.var_theme.set("dark")
    g.on_theme_change()
    assert g.theme == "dark"
    assert gui.load_settings()["theme"] == "dark"
    assert str(g.status.cget("foreground")) == gui.THEMES["dark"]["fg"]
    g.var_theme.set("light")
    g.on_theme_change()
    assert g.theme == "light"
    assert gui.load_settings()["theme"] == "light"


def test_gui_theme_invalid_value_keeps_light(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g.apply_theme("neon")
    assert g.theme == "light"


def test_gui_wx_row_tags(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    fetched = [
        {"unavail": False, "daily": {"time": ["2026-12-11", "2026-12-12"],
                                     "wave_height_max": [1.0, 3.5]}},
        {"unavail": False, "daily": {"time": ["2026-12-11", "2026-12-12"],
                                     "wave_height_max": [0.5, 3.6]}},
        {"unavail": True, "daily": {"time": [], "wave_height_max": []}},
    ]
    g._fill_wx(fetched)
    kids = g.tv_wx.get_children()
    assert len(kids) == 2
    assert tuple(g.tv_wx.item(kids[0], "tags")) == ("ok",)
    assert tuple(g.tv_wx.item(kids[1], "tags")) == ("danger",)


def test_gui_air_row_tags(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    states = [
        {"callsign": "PLAAF1", "lat": 24.0, "lon": 119.0, "velocity": 400.0},
        {"callsign": "1234", "lat": 23.5, "lon": 118.5, "velocity": 300.0},
    ]
    g._fill_air(states)
    kids = g.tv_air.get_children()
    assert len(kids) == 2
    assert tuple(g.tv_air.item(kids[0], "tags")) == ("military",)
    assert tuple(g.tv_air.item(kids[1], "tags")) == ("suspect",)


def test_gui_air_error_shows_actionable_hint(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g._show_air_error(RuntimeError("SSL UNEXPECTED_EOF"))
    assert "OpenSky unreachable" in g.lbl_air_help.cget("text")
    assert "7897" in g.lbl_air_help.cget("text")
    assert str(g.lbl_air_help.cget("foreground")) == gui.THEMES["light"]["error_fg"]
    assert "Air tab" in g.status.cget("text")
    # a successful fetch hides the hint again
    g._fill_air([])
    try:
        packed = bool(g.lbl_air_help.pack_info())
    except gui.tk.TclError:
        packed = False
    assert not packed


def test_gui_cable_row_tags(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    g._fill_cable([
        {"name_zh": "臺馬二號", "segment": "M2", "status": "fault",
         "fault_date": "2026-12-01", "description_zh": "x"},
        {"name_zh": "fresh", "segment": "S", "status": "repaired",
         "fault_date": "2026-12-10", "description_zh": "y"},
        {"name_zh": "old", "segment": "T", "status": "repaired",
         "fault_date": "2020-01-01", "description_zh": "z"},
    ])
    kids = g.tv_cable.get_children()
    assert tuple(g.tv_cable.item(kids[0], "tags")) == ("danger",)
    assert tuple(g.tv_cable.item(kids[1], "tags")) == ("ok",)
    assert tuple(g.tv_cable.item(kids[2], "tags")) == ("stale",)


def test_gui_mnd_row_tags(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    fake = {
        "2026-12-11": {"date": "2026-12-11", "aircraft_total": 10,
                       "crossed_median": 2, "entered_adiz": 1,
                       "vessels_naval": 3, "vessels_official": 3},
        "2026-12-10": {"date": "2026-12-10", "aircraft_total": 5,
                       "crossed_median": 0, "entered_adiz": 0,
                       "vessels_naval": 0, "vessels_official": 0},
    }
    monkeypatch.setattr(gui.mnd, "load_csv", lambda *a, **k: fake)
    g.on_mnd()
    kids = g.tv_mnd.get_children()
    assert tuple(g.tv_mnd.item(kids[0], "tags")) == ("warn",)   # crossed > 0
    assert not g.tv_mnd.item(kids[1], "tags")                   # plain row


def test_gui_trees_registered_for_theme(tk_root, tmp_path, monkeypatch):
    g = _isolated_gui(tk_root, tmp_path, monkeypatch)
    assert len(g._trees) == 5   # wx, air, mnd, cable, zones
    assert len(g._texts) == 4   # overview, watch, wxmonth, poly
    g.apply_theme("dark")
    # tag colors re-applied on every tree after a theme switch
    assert g.tv_wx.tag_configure("ok")["background"] == \
        gui.THEMES["dark"]["row_tags"]["ok"][0]
