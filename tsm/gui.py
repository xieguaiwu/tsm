# -*- coding: utf-8 -*-
"""tsm gui — zero-dependency tkinter front-end (3-platform).

Design rules (Phase 2 task):
- tkinter is stdlib; Pillow stays an OPTIONAL dependency (sat JPEG inline
  display only). No new runtime deps.
- Reuses every existing module's fetch/parse/compute functions — no
  business logic is duplicated here.
- THREAD DISCIPLINE: all network/heavy work runs in threading.Thread;
  results are delivered back to the UI thread via widget.after(0, ...).
  The Tk mainloop never blocks; in-flight buttons are disabled.
- DEGRADE, DON'T DIE: every tab fails independently; SourceUnavailable and
  any other exception land in the status bar (red), the UI survives.

Pure helpers (settings I/O, snapshot selection, platform-open command
construction, formatters) live at module level so tests can exercise them
without a display. Widget smoke tests skip when tkinter/display is absent.
"""

import json
import os
import shlex
import subprocess
import sys
import threading
import webbrowser
from datetime import date, datetime
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import ttk
    TK_OK = True
except ImportError:  # Python built without tkinter (rare; Linux minimal installs)
    tk = None
    ttk = None
    TK_OK = False

try:
    from PIL import Image  # noqa: F401 — optional, sat inline display only
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from tsm import (air, cable, geo, i18n, index_ as idx, mnd, paths, poly,
                 report, sat, sources, watch, wx, zones)
from tsm.i18n import tr
from tsm.sources import SourceUnavailable

SETTINGS_FILE = "gui_settings.json"
TAB_TITLES = ["Overview", "Sea State", "Air", "MND", "Cable",
              "Markets", "Sat", "Zones", "Settings"]

# ────────────────── colors / themes (module-level, testable) ──────────────────

# Row-tag thresholds, centralized so tests can pin them.
ROW_THRESHOLDS = {
    "wave_green": 1.25,      # daily max wave < this → landing-window green
    "wave_red": 3.0,         # daily max wave > this → red
    "mnd_crossed": 0,        # median-line sorties > this → amber row
    "cable_stale_days": 30,  # repaired faults older than this → grey
}

# Component-contribution tint bands (GZEI parts, normalized 0-1).
CONTRIB_THRESHOLDS = {"high": 0.6, "mid": 0.3}

# GZEI level vocabulary mirrors tsm.index_.level_of().
GZEI_LEVELS = ("低", "中低", "中", "高", "极高")

# Two full palettes: tag colors must stay readable on both backgrounds.
THEMES: dict[str, dict] = {
    "light": {
        "bg": "#fafafa", "fg": "#212121", "error_fg": "#b22222",
        "muted_fg": "#757575",
        "selected_bg": "#c5cae9", "selected_fg": "#212121",
        "tree_bg": "#ffffff",
        "row_tags": {
            # tag: (background, foreground) — empty string = inherit
            "ok":           ("#e8f5e9", "#1b5e20"),
            "warn":         ("#fff8e1", "#8a6d00"),
            "danger":       ("#ffebee", "#b71c1c"),
            "military":     ("#ffebee", "#c62828"),
            "suspect":      ("", "#ef6c00"),
            "stale":        ("", "#9e9e9e"),
            "nodata":       ("", "#9e9e9e"),
            "contrib_high": ("#ffebee", ""),
            "contrib_mid":  ("#fff8e1", ""),
            "contrib_low":  ("#e8f5e9", ""),
        },
        "gzei": {
            "低":   {"fg": "#2e7d32", "bg": ""},
            "中低": {"fg": "#f9a825", "bg": ""},
            "中":   {"fg": "#ef6c00", "bg": ""},
            "高":   {"fg": "#c62828", "bg": ""},
            "极高": {"fg": "#ffffff", "bg": "#7f0000"},  # dark-red plate, white text
        },
    },
    "dark": {
        "bg": "#1e1f22", "fg": "#e6e6e6", "error_fg": "#ef9a9a",
        "muted_fg": "#9e9e9e",
        "selected_bg": "#455a64", "selected_fg": "#ffffff",
        "tree_bg": "#26282b",
        "row_tags": {
            "ok":           ("#12351c", "#81c784"),
            "warn":         ("#3b3117", "#ffd54f"),
            "danger":       ("#41161a", "#ef9a9a"),
            "military":     ("#41161a", "#ef9a9a"),
            "suspect":      ("", "#ffb74d"),
            "stale":        ("", "#757575"),
            "nodata":       ("", "#757575"),
            "contrib_high": ("#41161a", ""),
            "contrib_mid":  ("#3b3117", ""),
            "contrib_low":  ("#12351c", ""),
        },
        "gzei": {
            "低":   {"fg": "#66bb6a", "bg": ""},
            "中低": {"fg": "#ffd54f", "bg": ""},
            "中":   {"fg": "#ffa726", "bg": ""},
            "高":   {"fg": "#ef5350", "bg": ""},
            "极高": {"fg": "#ffffff", "bg": "#7f0000"},
        },
    },
}


def gzei_colors(level: str | None, theme: str = "light") -> dict:
    """fg/bg pair for a GZEI level under a theme; unknown/None → muted grey."""
    t = THEMES.get(theme) or THEMES["light"]
    if level not in t["gzei"]:
        return {"fg": t["muted_fg"], "bg": ""}
    return dict(t["gzei"][level])


def wave_row_tag(waves: list) -> str:
    """Sea State row tag from the day's raw wave heights (None = missing)."""
    vals = [w for w in waves if w is not None]
    if not vals:
        return "nodata"
    m = max(vals)
    if m > ROW_THRESHOLDS["wave_red"]:
        return "danger"
    if m >= ROW_THRESHOLDS["wave_green"]:
        return "warn"
    return "ok"


def air_row_tag(cls: str) -> str:
    """Air row tag: military red, suspect orange, others plain."""
    return cls if cls in ("military", "suspect") else ""


def cable_row_tag(status: str | None, fault_date: str | None,
                  today: date | None = None) -> str:
    """Cable row tag: active fault red, fresh repaired green, old grey."""
    if status != "repaired":
        return "danger"
    try:
        d = date.fromisoformat(str(fault_date or "")[:10])
    except ValueError:
        return "nodata"
    ref = today or date.today()
    age = (ref - d).days
    if age > ROW_THRESHOLDS["cable_stale_days"]:
        return "stale"
    return "ok"


def mnd_row_tag(crossed) -> str:
    """MND row tag: any median-line crossing → amber."""
    try:
        n = int(float(crossed))
    except (TypeError, ValueError):
        return ""
    return "warn" if n > ROW_THRESHOLDS["mnd_crossed"] else ""


def contribution_tag(value) -> str:
    """Tint band for a normalized GZEI component contribution (0-1)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "contrib_low"
    if v >= CONTRIB_THRESHOLDS["high"]:
        return "contrib_high"
    if v >= CONTRIB_THRESHOLDS["mid"]:
        return "contrib_mid"
    return "contrib_low"


def air_error_message(err: Exception | None) -> str:
    """Actionable three-part hint for OpenSky being unreachable.
    Field reality: direct TLS to OpenSky gets SNI-reset; clash EU exit works.
    Fragments go through tr() so zh-TW users get the full hint."""
    detail = str(err) if err else tr("unknown error")
    return (tr("OpenSky unreachable — this is a network-layer failure, not a tsm "
               "bug (direct TLS is often SNI-reset; detail: ")
            + f"{detail}).\n"
            + tr("Fix: set a proxy in Settings (e.g. http://127.0.0.1:7897) or switch "
                 "your clash node — EU exit nodes reach OpenSky in ~0.6s.")
            + "\n"
            + tr("Official MND data is unaffected — check the MND tab meanwhile."))


# ────────────────────────── pure helpers (no widgets) ──────────────────────────

def settings_path() -> Path:
    """GUI settings live in the tsm data dir (respects TSM_DATA_DIR)."""
    return paths.data_dir() / SETTINGS_FILE


def load_settings(path: Path | None = None) -> dict:
    path = Path(path or settings_path())
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(settings: dict, path: Path | None = None) -> Path:
    """Atomic write: a crash mid-save must not corrupt the settings file."""
    path = Path(path or settings_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(path)
    return path


def resolve_proxy(cli_proxy: str | None = None, saved: str | None = None) -> str | None:
    """Priority: CLI --proxy > saved settings value > env (https/http/all)."""
    if cli_proxy:
        return cli_proxy
    if saved:
        return saved
    for key in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY", "all_proxy"):
        val = os.environ.get(key)
        if val:
            return val
    return None


def latest_report_snapshot(dirpath: Path | None = None) -> dict | None:
    """Newest parseable *.json in the reports dir (offline-friendly).
    Corrupt files are skipped; missing dir -> None."""
    d = Path(dirpath or paths.reports_dir())
    try:
        candidates = sorted(d.glob("*.json"),
                            key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for p in candidates:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
    return None


def open_command(path: str) -> list[str]:
    """Platform command that opens a file/folder with the default viewer.
    Kept separate from open_in_system so tests can assert construction."""
    if sys.platform == "win32":
        return ["startfile", path]      # executed via os.startfile
    if sys.platform == "darwin":
        return ["open", path]
    return ["xdg-open", path]


def open_in_system(path) -> str:
    """Open a file/folder with the platform default viewer.
    Returns the helper name used (for the status bar)."""
    p = str(path)
    if sys.platform == "win32":
        os.startfile(p)  # type: ignore[attr-defined]  # noqa: S606
        return "startfile"
    if sys.platform == "darwin":
        os.system(f"open {shlex.quote(p)}")  # noqa: S606 (documented branch)
        return "open"
    try:
        subprocess.run(["xdg-open", p], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "xdg-open"
    except OSError:
        webbrowser.open(f"file://{p}")
        return "webbrowser"


def fmt_wave(w) -> str:
    return "--" if w is None else f"{w:.1f}"


def fmt_prob(p) -> str:
    return "--" if p is None else f"{p * 100:.1f}%"


def overview_lines(brief: dict | None) -> list[str]:
    """Overview text from a report snapshot; tolerant of missing sections.
    Every line goes through tr() (zh-CN → identity, zh-TW → translated)."""
    if not brief:
        return [tr("(no report snapshot yet — run `tsm report` or press "
                   "'Compute live GZEI')")]
    lines = [f"snapshot: {str(brief.get('generated_at', '?'))[:16]}"]
    g = brief.get("gzei") or {}
    lines.append(f"GZEI {g.get('gzei', '--')}  level: {g.get('level', '--')}  "
                 f"confidence: {g.get('confidence', '--')}")
    m = brief.get("mnd") or {}
    lines.append(f"MND 7d mean: aircraft {m.get('aircraft', '--')} | "
                 f"crossed-median {m.get('crossed_median', '--')} | "
                 f"naval {m.get('naval', '--')} ({m.get('days', 0)} csv days)")
    a = brief.get("air_live")
    if a:
        lines.append(f"air live: {a.get('total', '?')} airborne "
                     f"(military {a.get('military', '?')}, "
                     f"suspect {a.get('suspect', '?')} — heuristic, low confidence)")
    else:
        lines.append("air live: unavailable")
    s = brief.get("sea")
    if s and s.get("wave_max_today") is not None:
        lines.append(f"sea today: max wave {fmt_wave(s.get('wave_max_today'))} m "
                     f"→ {s.get('class', '--')}")
    else:
        lines.append("sea today: unavailable")
    c = brief.get("cable") or {}
    lines.append(f"cable faults active: {c.get('active_faults', 0)} "
                 f"(strait/Matsu: {len(c.get('strait_matsu') or [])})")
    mk = brief.get("market") or {}
    lines.append(f"market P(动武): {fmt_prob(mk.get('prob'))} "
                 f"[{mk.get('source', '--')}]")
    lines.append(tr("GZEI 是启发式合成指标，非情报产品。"))
    return [tr(line) for line in lines]


def gzei_component_lines(out: dict) -> list[str]:
    """Component breakdown lines from index_.compute output.
    Only the summary line is translated; part names are code identifiers
    (naval_notam_norm ...) and must stay raw."""
    lines = [tr(f"GZEI = {out.get('gzei', '--')}  level: {out.get('level', '--')}  "
                f"confidence: {out.get('confidence', '--')}")]
    for name, p in (out.get("parts") or {}).items():
        mark = p.get("status") if p.get("status") != "OK" else f"{p.get('value', 0):.2f}"
        lines.append(f"  {name:<24} w={p.get('weight', 0):.2f}  {mark}")
    return lines


# ────────────────────────────── the application ──────────────────────────────

class TsmGui:
    """Nine-tab Notebook. All fetches go through _spawn (thread + after)."""

    def __init__(self, root, proxy=None):
        self.root = root
        self.cli_proxy = proxy
        self.settings = load_settings()
        # language: TSM_LANG env > saved settings lang > system locale
        i18n.set_lang(i18n.resolve_lang(
            settings_lang=self.settings.get("lang")))
        self._sat_photo = None   # keep PhotoImage refs (tk GC would blank them)
        self._sat_path = None
        self._air_states: list[dict] = []
        self._auto_id = None
        self._trees: list[ttk.Treeview] = []   # registered for tag (re)coloring
        self._texts: list[tk.Text] = []        # registered for theme (re)coloring
        self._gzei_level = None
        self._status_text, self._status_error, self._status_level = "ready", False, None
        self.theme = (self.settings.get("theme")
                      if self.settings.get("theme") in THEMES else "light")

        root.title(tr("tsm — Taiwan Strait Monitor"))
        root.geometry("1000x700")
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True)
        self.status = ttk.Label(root, text=tr("ready"), anchor="w")
        self.status.pack(fill="x", side="bottom")

        self._build_overview()
        self._build_wx()
        self._build_air()
        self._build_mnd()
        self._build_cable()
        self._build_markets()
        self._build_sat()
        self._build_zones()
        self._build_settings()

        self.apply_theme(self.theme)
        self._load_overview_snapshot()

    # ── infrastructure ──

    def proxy(self) -> str | None:
        return resolve_proxy(cli_proxy=self.cli_proxy,
                             saved=self.settings.get("proxy"))

    # ── theming ──

    def apply_theme(self, theme: str) -> None:
        """Apply the light/dark palette to root, ttk widgets, Text widgets and
        every Treeview's row tags. Safe to re-call — Settings switch is instant."""
        self.theme = theme if theme in THEMES else "light"
        t = THEMES[self.theme]
        try:
            self.root.config(background=t["bg"])
        except tk.TclError:
            pass
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")  # respects fieldbackground/tag colors
        except tk.TclError:
            pass
        style.configure(".", background=t["bg"], foreground=t["fg"],
                        fieldbackground=t["tree_bg"])
        for w in ("TFrame", "TLabel", "TNotebook", "TButton", "TCheckbutton",
                  "TRadiobutton", "TLabelframe"):
            style.configure(w, background=t["bg"], foreground=t["fg"])
        style.configure("TNotebook.Tab", background=t["bg"], foreground=t["fg"],
                        padding=(6, 2))
        style.map("TNotebook.Tab",
                  background=[("selected", t["selected_bg"])],
                  foreground=[("selected", t["selected_fg"])])
        for w in ("TEntry", "TCombobox", "TSpinbox"):
            style.configure(w, fieldbackground=t["tree_bg"], foreground=t["fg"])
        style.configure("Treeview", background=t["tree_bg"],
                        fieldbackground=t["tree_bg"], foreground=t["fg"])
        style.configure("Treeview.Heading", background=t["bg"], foreground=t["fg"])
        style.map("Treeview", background=[("selected", t["selected_bg"])],
                  foreground=[("selected", t["selected_fg"])])
        bold = None
        try:
            import tkinter.font as tkfont
            bold = tkfont.nametofont("TkDefaultFont").copy()
            bold.configure(weight="bold")
        except Exception:  # headless / unusual builds — bold is cosmetic
            bold = None
        for tv in self._trees:
            for tag, (bg, fg) in t["row_tags"].items():
                kw = {}
                if bg:
                    kw["background"] = bg
                if fg:
                    kw["foreground"] = fg
                if tag == "warn" and bold is not None:
                    kw["font"] = bold
                try:
                    tv.tag_configure(tag, **kw)
                except tk.TclError:
                    pass
        for w in self._texts:
            try:
                w.config(background=t["tree_bg"], foreground=t["fg"])
            except tk.TclError:
                pass
        self._apply_gzei(self._gzei_level)
        self.set_status(self._status_text, error=self._status_error,
                        level=self._status_level)

    def set_status(self, text: str, error: bool = False,
                   level: str | None = None) -> None:
        """Status bar; `level` colors the text with the GZEI level palette."""
        self._status_text, self._status_error, self._status_level = text, error, level
        t = THEMES[self.theme]
        if error:
            fg = t["error_fg"]
        elif level:
            c = gzei_colors(level, self.theme)
            fg = c["bg"] or c["fg"]   # 极高: dark-red plate color reads on both bgs
        else:
            fg = t["fg"]
        self.status.config(text=tr(text), foreground=fg)

    def _spawn(self, work, on_done, button=None, busy="fetching...",
               on_error=None) -> None:
        """Run work() in a daemon thread; deliver via after(0) on UI thread.
        on_error(err) replaces the generic red status line when provided."""
        if button is not None:
            button.config(state="disabled")
        self.set_status(busy)

        def runner():
            try:
                res, err = work(), None
            except Exception as e:  # degrade, never die
                res, err = None, e

            def deliver():
                if button is not None:
                    try:
                        button.config(state="normal")
                    except tk.TclError:
                        pass
                if err is not None:
                    if on_error is not None:
                        try:
                            on_error(err)
                        except Exception:
                            self.set_status(f"error: {err}", error=True)
                    else:
                        self.set_status(f"error: {err}", error=True)
                else:
                    on_done(res)
                    # on_done callbacks may set a specific (and possibly
                    # level-colored) status; keep "done" only for the ones
                    # that leave the busy text untouched.
                    if self._status_text == busy:
                        self.set_status("done")

            try:
                self.root.after(0, deliver)
            except tk.TclError:
                pass  # window already destroyed

        threading.Thread(target=runner, daemon=True).start()

    @staticmethod
    def _set_text(widget, content: str) -> None:
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.config(state="disabled")

    @staticmethod
    def _append_text(widget, line: str) -> None:
        widget.config(state="normal")
        widget.insert("end", line + "\n")
        widget.see("end")
        widget.config(state="disabled")

    def _tree(self, f, cols, widths, height=14):
        tv = ttk.Treeview(f, columns=cols, show="headings", height=height)
        for c, w in zip(cols, widths):
            tv.heading(c, text=tr(c))
            tv.column(c, width=w, anchor="center")
        self._trees.append(tv)
        return tv

    def _text(self, parent, **kw) -> tk.Text:
        w = tk.Text(parent, **kw)
        self._texts.append(w)
        return w

    # ── Overview ──

    def _build_overview(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Overview"))
        top = ttk.Frame(f)
        top.pack(fill="x", padx=8, pady=6)
        self.gzei_big = ttk.Label(top, text="--", font=("TkDefaultFont", 28, "bold"))
        self.gzei_big.pack(side="left")
        self.gzei_level = ttk.Label(top, text="", font=("TkDefaultFont", 13))
        self.gzei_level.pack(side="left", padx=12)
        self.btn_gzei = ttk.Button(top, text=tr("Compute live GZEI"), command=self.on_gzei)
        self.btn_gzei.pack(side="right")
        self.txt_overview = self._text(f, height=13, width=110, state="disabled")
        self.txt_overview.pack(fill="both", expand=True, padx=8, pady=4)
        row = ttk.Frame(f)
        row.pack(fill="x", padx=8, pady=2)
        self.auto_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text=tr("auto-refresh every"), variable=self.auto_var,
                        command=self._toggle_auto).pack(side="left")
        self.auto_min = tk.IntVar(value=30)
        ttk.Spinbox(row, from_=1, to=360, textvariable=self.auto_min,
                    width=5).pack(side="left", padx=4)
        ttk.Label(row, text=tr("min (watch one_cycle)")).pack(side="left")
        self.txt_watch = self._text(f, height=7, width=110, state="disabled")
        self.txt_watch.pack(fill="both", expand=False, padx=8, pady=4)

    def _apply_gzei(self, level: str | None) -> None:
        """Color the big number + level label from the level palette.
        极高 gets the dark-red plate with white text; no data → muted grey."""
        self._gzei_level = level
        c = gzei_colors(level, self.theme)
        try:
            self.gzei_big.config(foreground=c["fg"],
                                 background=c["bg"] or THEMES[self.theme]["bg"])
            self.gzei_level.config(foreground=c["fg"])
        except tk.TclError:
            pass

    def _style_overview(self, gzei_line: int | None,
                        pairs: list[tuple[int, str]]) -> None:
        """Color the GZEI summary line + component tint lines in txt_overview.
        Line numbers are 1-indexed Text lines; pairs = (line, tag)."""
        c = gzei_colors(self._gzei_level, self.theme)
        self.txt_overview.tag_configure("gzei", foreground=c["fg"],
                                        background=c["bg"] or "")
        for tag in ("contrib_high", "contrib_mid", "contrib_low"):
            self.txt_overview.tag_configure(
                tag, background=THEMES[self.theme]["row_tags"][tag][0])
        self.txt_overview.tag_remove("gzei", "1.0", "end")
        for tag in ("contrib_high", "contrib_mid", "contrib_low"):
            self.txt_overview.tag_remove(tag, "1.0", "end")
        if gzei_line:
            self.txt_overview.tag_add("gzei", f"{gzei_line}.0", f"{gzei_line}.end")
        for line, tag in pairs:
            self.txt_overview.tag_add(tag, f"{line}.0", f"{line}.end")

    def _load_overview_snapshot(self):
        brief = latest_report_snapshot()
        self._set_text(self.txt_overview, "\n".join(overview_lines(brief)))
        g = (brief or {}).get("gzei") or {}
        level = g.get("level")
        self.gzei_big.config(text=str(g.get("gzei", "--")))
        self.gzei_level.config(text=tr(f"{level or ''}  "
                                       f"(confidence {g.get('confidence', '--')})"))
        self._apply_gzei(level)
        # line 2 of overview_lines is the GZEI summary line
        self._style_overview(gzei_line=2 if g else None, pairs=[])
        if brief and g:
            self.set_status(f"loaded snapshot — GZEI {g.get('gzei', '--')} "
                            f"({level}, confidence {g.get('confidence', '--')})",
                            level=level)
        else:
            self.set_status("loaded latest report snapshot" if brief
                            else "no report snapshot yet — press 'Compute live GZEI'")

    def on_gzei(self):
        def work():
            components, notes = idx.gather(proxy=self.proxy())
            return notes, idx.compute(components)

        def done(res):
            notes, out = res
            comp = gzei_component_lines(out)
            self._set_text(self.txt_overview, "\n".join(notes + [""] + comp))
            self.gzei_big.config(text=f"{out['gzei']:.1f}")
            self.gzei_level.config(text=tr(f"{out['level']}  "
                                           f"(confidence {out['confidence']})"))
            self._apply_gzei(out["level"])
            # comp[0] is the GZEI line → text line len(notes)+2; parts follow in
            # index_.compute order; tint air/crossed/sea by contribution.
            gzei_line = len(notes) + 2
            order = ["air_norm", "crossed_norm", "naval_notam_norm",
                     "sea_state_invasion_favor", "month_factor"]
            tinted = {"air_norm", "crossed_norm", "sea_state_invasion_favor"}
            parts = out.get("parts") or {}
            pairs = [(gzei_line + i, contribution_tag(parts[name].get("value")))
                     for i, name in enumerate(order, start=1)
                     if name in tinted and parts.get(name, {}).get("status") == "OK"]
            self._style_overview(gzei_line=gzei_line, pairs=pairs)
            self.set_status(f"GZEI {out['gzei']:.1f} ({out['level']}) computed live",
                            level=out["level"])

        self._spawn(work, done, button=self.btn_gzei, busy="computing GZEI...")

    def _toggle_auto(self):
        if self.auto_var.get():
            self._auto_tick()
        elif self._auto_id is not None:
            self.root.after_cancel(self._auto_id)
            self._auto_id = None
            self.set_status("auto-refresh off")

    def _auto_tick(self):
        if not self.auto_var.get():
            return
        try:
            minutes = max(1, int(self.auto_min.get()))
        except (tk.TclError, ValueError, TypeError):
            minutes = 30

        def work():
            return watch.one_cycle(proxy=self.proxy())

        def done(line):
            self._append_text(self.txt_watch, line)
            self.set_status("auto-refresh cycle done")

        self._spawn(work, done)
        self._auto_id = self.root.after(minutes * 60000, self._auto_tick)

    # ── Sea State ──

    def _build_wx(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Sea State"))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=4)
        self.btn_wx = ttk.Button(bar, text=tr("Refresh"), command=self.on_wx)
        self.btn_wx.pack(side="left")
        ttk.Label(bar, text=tr("Open-Meteo Marine — 5 strait points, "
                               "14-day daily max wave (m)")).pack(side="left", padx=8)
        self.tv_wx = self._tree(f, ("date", "P1", "P2", "P3", "P4", "P5", "flag"),
                                (100, 60, 60, 60, 60, 60, 60), height=15)
        # row tags: ok=green landing window / warn=amber / danger=red / nodata=grey
        self.tv_wx.pack(fill="both", expand=True, padx=8, pady=4)
        self.txt_wxmonth = self._text(f, height=8, width=110, state="disabled")
        self.txt_wxmonth.pack(fill="x", padx=8, pady=4)

    def on_wx(self):
        def work():
            return wx.fetch_marine(geo.GRID_POINTS, proxy=self.proxy())

        def done(fetched):
            self._fill_wx(fetched)

        self._spawn(work, done, button=self.btn_wx)

    def _fill_wx(self, fetched):
        """Populate the Sea State tree with per-day wave tags (testable)."""
        ok = [d for d in fetched if not d.get("unavail")]
        self.tv_wx.delete(*self.tv_wx.get_children())
        if not ok:
            self.set_status("sea state: all points unavailable", error=True)
            return
        days = ok[0]["daily"]["time"]
        for i, day in enumerate(days):
            cells, warn, raw = [], False, []
            for pd in fetched:
                if pd.get("unavail"):
                    cells.append("--")
                    continue
                w = pd["daily"]["wave_height_max"][i]
                cells.append(fmt_wave(w))
                raw.append(w)
                if w is not None and w >= 2.0:
                    warn = True
            tag = wave_row_tag(raw)
            self.tv_wx.insert("", "end",
                              values=(day, *cells, "WARN" if warn else ""),
                              tags=(tag,))
        self._set_text(self.txt_wxmonth, wx.render_month_table())

    # ── Air ──

    def _build_air(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Air"))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=4)
        self.btn_air = ttk.Button(bar, text=tr("Refresh"), command=self.on_air)
        self.btn_air.pack(side="left")
        self.btn_record = ttk.Button(bar, text=tr("Record to history"),
                                     command=self.on_air_record, state="disabled")
        self.btn_record.pack(side="left", padx=6)
        self.lbl_air = ttk.Label(bar, text=tr("OpenSky anonymous — heuristic "
                                              "classification (low confidence)"))
        self.lbl_air.pack(side="left", padx=8)
        self.tv_air = self._tree(f, ("class", "callsign", "lat", "lon",
                                     "vel_kts", "reason"),
                                 (80, 90, 70, 70, 70, 320), height=17)
        self.tv_air.pack(fill="both", expand=True, padx=8, pady=4)
        # actionable hint for OpenSky network failures (hidden until needed)
        self.lbl_air_help = ttk.Label(f, text="", wraplength=950, justify="left")

    def _show_air_error(self, err: Exception) -> None:
        """OpenSky down → three-part actionable hint on-page + red status."""
        try:
            self.lbl_air_help.config(text=air_error_message(err),
                                     foreground=THEMES[self.theme]["error_fg"])
            self.lbl_air_help.pack(fill="x", padx=8, pady=4, side="bottom")
        except tk.TclError:
            pass
        self.set_status("air: OpenSky unreachable — see the hint on the Air tab",
                        error=True)

    def _hide_air_error(self) -> None:
        try:
            self.lbl_air_help.pack_forget()
        except tk.TclError:
            pass

    def on_air(self):
        def work():
            return air.parse_states(air.fetch_states(proxy=self.proxy()))

        def done(states):
            self._fill_air(states)

        self._spawn(work, done, button=self.btn_air, on_error=self._show_air_error)

    def _fill_air(self, states):
        """Populate the Air tree with military/suspect row tags (testable)."""
        self._hide_air_error()
        self._air_states = states
        s = air.summarize(states)
        self.lbl_air.config(text=tr(f"total {s['total']} | military {s['military']} "
                                    f"| suspect {s['suspect']} | civil {s['civil']} "
                                    f"| unknown {s['unknown']}"))
        self.tv_air.delete(*self.tv_air.get_children())
        for st in states:
            cls, reason = air.classify(st)
            if cls not in ("military", "suspect"):
                continue
            tag = air_row_tag(cls)
            kw = {} if not tag else {"tags": (tag,)}
            self.tv_air.insert("", "end", values=(
                cls, st.get("callsign") or "-",
                f"{(st.get('lat') or 0):.2f}", f"{(st.get('lon') or 0):.2f}",
                f"{(st.get('velocity') or 0) * 1.94384:.0f}", reason), **kw)
        self.btn_record.config(state="normal" if states else "disabled")

    def on_air_record(self):
        states = self._air_states

        def work():
            return air.record(states)

        def done(n):
            self.set_status(f"recorded; history now {n} days")

        self._spawn(work, done, button=self.btn_record, busy="recording...")

    # ── MND ──

    def _build_mnd(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("MND"))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=4)
        self.btn_mnd = ttk.Button(bar, text=tr("Refresh (local CSV)"),
                                  command=self.on_mnd)
        self.btn_mnd.pack(side="left")
        self.btn_mnd_fetch = ttk.Button(bar, text=tr("Fetch latest (online)"),
                                        command=self.on_mnd_fetch)
        self.btn_mnd_fetch.pack(side="left", padx=6)
        ttk.Label(bar, text=tr("official ROC MND daily PLA counts "
                               "(0600-0600 UTC+8 window)")).pack(side="left", padx=8)
        self.tv_mnd = self._tree(f, ("date", "aircraft", "crossed", "adiz",
                                     "naval", "official"),
                                 (100, 80, 80, 80, 80, 80), height=18)
        # rows with median-line crossings > 0 get the amber+bold 'warn' tag
        self.tv_mnd.pack(fill="both", expand=True, padx=8, pady=4)

    def _reload_mnd(self):
        rows = sorted(mnd.load_csv().values(), key=lambda d: d["date"],
                      reverse=True)[:60]
        self.tv_mnd.delete(*self.tv_mnd.get_children())
        for d in rows:
            tag = mnd_row_tag(d.get("crossed_median"))
            kw = {} if not tag else {"tags": (tag,)}
            self.tv_mnd.insert("", "end", values=(
                d["date"], d["aircraft_total"], d["crossed_median"],
                d["entered_adiz"], d["vessels_naval"], d["vessels_official"]),
                **kw)

    def on_mnd(self):
        self._reload_mnd()
        roll = mnd.rolling(window=7)
        self.set_status(f"loaded {len(self.tv_mnd.get_children())} csv days; "
                        f"7d mean aircraft {roll['aircraft']:.1f}, "
                        f"crossed {roll['crossed_median']:.1f}")

    def on_mnd_fetch(self):
        def work():
            reports = mnd.fetch_latest(3, proxy=self.proxy())
            if reports:
                mnd.upsert_csv(reports)
            return reports

        def done(reports):
            self._reload_mnd()
            n = len(reports or [])
            self.set_status(f"fetched {n} reports; register reloaded")

        self._spawn(work, done, button=self.btn_mnd_fetch,
                    busy="fetching MND site (needs proxy)...")

    # ── Cable ──

    def _build_cable(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Cable"))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=4)
        self.btn_cable = ttk.Button(bar, text=tr("Refresh"), command=self.on_cable)
        self.btn_cable.pack(side="left")
        ttk.Label(bar, text=tr("MODA 海纜障礙狀況 — falls back to cached snapshot "
                               "when unreachable")).pack(side="left", padx=8)
        self.tv_cable = self._tree(f, ("name", "segment", "status", "fault_date",
                                       "est_repair", "description"),
                                   (140, 80, 80, 90, 90, 300), height=18)
        # active fault rows red, fresh repaired green, >30d repaired grey
        self.tv_cable.pack(fill="both", expand=True, padx=8, pady=4)

    def on_cable(self):
        def work():
            try:
                html = sources.http_get(cable.MODA_URL,
                                        proxy=self.proxy()).decode("utf-8", "replace")
                faults = cable.parse_faults(html)
                cable.save_status(faults)
                return faults
            except SourceUnavailable:
                cached = cable.load_status()
                if cached:
                    return cached.get("faults") or []
                raise

        def done(faults):
            self._fill_cable(faults)

        self._spawn(work, done, button=self.btn_cable)

    def _fill_cable(self, faults):
        """Populate the Cable tree with fault/repaired/stale tags (testable)."""
        self.tv_cable.delete(*self.tv_cable.get_children())
        for fl in faults:
            est = fl.get("estimated_repair") or fl.get("repair_date") or "-"
            tag = cable_row_tag(fl.get("status"), fl.get("fault_date"))
            self.tv_cable.insert("", "end", values=(
                fl.get("name_zh", "-"), fl.get("segment", "-"),
                fl.get("status", "-"), fl.get("fault_date") or "-",
                est, (fl.get("description_zh") or "")[:60]), tags=(tag,))

    # ── Markets ──

    def _build_markets(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Markets"))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=4)
        self.btn_poly = ttk.Button(bar, text=tr("Refresh"), command=self.on_poly)
        self.btn_poly.pack(side="left")
        ttk.Label(bar, text=tr("Polymarket (real, w=1.0) + Manifold (play, w=0.4) "
                               "— crowd beliefs, not forecasts")).pack(side="left", padx=8)
        self.txt_poly = self._text(f, height=16, width=110, state="disabled")
        self.txt_poly.pack(fill="both", expand=True, padx=8, pady=4)

    def on_poly(self):
        def work():
            return poly.gather(proxy=self.proxy())

        def done(snap):
            self._set_text(self.txt_poly, poly.render(snap))

        self._spawn(work, done, button=self.btn_poly)

    # ── Sat ──

    def _build_sat(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Sat"))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=4)
        ttk.Label(bar, text=tr("date (YYYY-MM-DD):")).pack(side="left")
        self.sat_date = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        ttk.Entry(bar, textvariable=self.sat_date, width=12).pack(side="left", padx=4)
        self.btn_sat = ttk.Button(bar, text=tr("Download latest truecolor"),
                                  command=self.on_sat)
        self.btn_sat.pack(side="left", padx=6)
        self.btn_sat_open = ttk.Button(bar, text=tr("Open with system viewer"),
                                       command=self.on_sat_open, state="disabled")
        self.btn_sat_open.pack(side="left", padx=6)
        self.lbl_sat = ttk.Label(f, text=tr("(no image loaded)"))
        self.lbl_sat.pack(fill="both", expand=True, padx=8, pady=4)
        if not HAS_PIL:
            ttk.Label(f, foreground="#8a6d3b", wraplength=900, justify="left",
                      text=tr("Pillow not installed: GIBS JPEG tiles cannot be shown "
                              "inline (Tk PhotoImage reads PNG/GIF). Download, then "
                              "'Open with system viewer' — or pip install Pillow.")
                      ).pack(fill="x", padx=8, pady=2)

    def _show_image(self, path) -> bool:
        """Inline PNG display (needs Pillow-produced PNG + Tk 8.6+)."""
        if not HAS_PIL or Path(path).suffix.lower() != ".png":
            return False
        try:
            photo = tk.PhotoImage(data=Path(path).read_bytes())
            factor = 1
            while max(photo.width(), photo.height()) // factor > 900:
                factor += 1
            if factor > 1:
                photo = photo.subsample(factor, factor)
            self._sat_photo = photo
            self.lbl_sat.config(image=photo, text="")
            return True
        except (tk.TclError, OSError):
            return False

    def on_sat(self):
        date_str = self.sat_date.get().strip()
        try:
            date.fromisoformat(date_str)
        except ValueError:
            self.set_status(f"bad date: {date_str} (need YYYY-MM-DD)", error=True)
            return

        def work():
            return sat.save_image(geo.STRAIT_BBOX, date_str, proxy=self.proxy())

        def done(res):
            dest, used = res
            if dest is None:
                self.set_status(f"no GIBS data within 10 days back from {date_str}",
                                error=True)
                return
            self._sat_path = dest
            self.btn_sat_open.config(state="normal")
            note = "" if used == date_str else f" (data lag: newest available {used})"
            if self._show_image(dest):
                self.set_status(f"loaded {dest.name}{note}")
            else:
                self.lbl_sat.config(text=f"saved {dest} "
                                         f"({dest.stat().st_size // 1024} KB){note}\n"
                                         "inline display needs Pillow (PNG); "
                                         "use 'Open with system viewer'.")
                self.set_status(f"saved {dest}{note} — open with system viewer")

        self._spawn(work, done, button=self.btn_sat,
                    busy="downloading GIBS tiles (walk-back ≤10 days)...")

    def on_sat_open(self):
        if not self._sat_path:
            self.set_status("no image downloaded yet", error=True)
            return
        helper = open_in_system(self._sat_path)
        self.set_status(f"opened via {helper}")

    # ── Zones ──

    def _build_zones(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Zones"))
        self.tv_zones = self._tree(f, ("name", "end_date", "status", "source"),
                                   (200, 110, 80, 260), height=14)
        self.tv_zones.pack(fill="both", expand=True, padx=8, pady=4)
        form = ttk.Frame(f)
        form.pack(fill="x", padx=8, pady=4)
        ttk.Label(form, text=tr("name:")).pack(side="left")
        self.z_name = tk.StringVar()
        ttk.Entry(form, textvariable=self.z_name, width=18).pack(side="left", padx=3)
        ttk.Label(form, text=tr("end (YYYY-MM-DD):")).pack(side="left")
        self.z_end = tk.StringVar()
        ttk.Entry(form, textvariable=self.z_end, width=12).pack(side="left", padx=3)
        ttk.Label(form, text=tr("source:")).pack(side="left")
        self.z_src = tk.StringVar()
        ttk.Entry(form, textvariable=self.z_src, width=24).pack(side="left", padx=3)
        ttk.Button(form, text=tr("Add"), command=self.on_zone_add).pack(side="left", padx=3)
        ttk.Button(form, text=tr("Remove selected"),
                   command=self.on_zone_rm).pack(side="left", padx=3)
        self._reload_zones()

    def _reload_zones(self):
        today = datetime.now().strftime("%Y-%m-%d")
        self.tv_zones.delete(*self.tv_zones.get_children())
        for z in zones.load_all():
            status = (tr("ACTIVE") if (z.get("end_date") or "0000") >= today
                      else tr("expired"))
            self.tv_zones.insert("", "end", values=(
                z.get("name", "-"), z.get("end_date", "-"), status,
                z.get("source", "-")))

    def on_zone_add(self):
        name, end = self.z_name.get().strip(), self.z_end.get().strip()
        if not name or not end:
            self.set_status("zone add needs name and end date", error=True)
            return
        try:
            n = zones.add(name, end, self.z_src.get().strip())
        except ValueError as e:
            self.set_status(str(e), error=True)
            return
        self._reload_zones()
        self.set_status(f"zone added; register holds {n} entries")

    def on_zone_rm(self):
        sel = self.tv_zones.selection()
        if not sel:
            self.set_status("select a zone row first", error=True)
            return
        name = str(self.tv_zones.item(sel[0], "values")[0])
        n = zones.remove(name)
        self._reload_zones()
        self.set_status(f"zone removed; register holds {n} entries")

    # ── Settings ──

    def _build_settings(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=tr("Settings"))
        row1 = ttk.Frame(f)
        row1.pack(fill="x", padx=8, pady=8)
        ttk.Label(row1, text=tr("HTTP proxy:")).pack(side="left")
        self.var_proxy = tk.StringVar(value=self.settings.get("proxy") or "")
        ttk.Entry(row1, textvariable=self.var_proxy,
                  width=32).pack(side="left", padx=6)
        ttk.Button(row1, text=tr("Save"),
                   command=self.on_save_settings).pack(side="left")
        ttk.Label(f, text=tr("(empty = env proxy / direct; a saved value wins over "
                             "env; CLI --proxy always wins)")).pack(anchor="w", padx=8)
        row2 = ttk.Frame(f)
        row2.pack(fill="x", padx=8, pady=8)
        ttk.Label(row2, text=tr("Theme:")).pack(side="left")
        self.var_theme = tk.StringVar(value=self.theme)
        cb = ttk.Combobox(row2, textvariable=self.var_theme,
                          values=["light", "dark"], state="readonly", width=8)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.on_theme_change())
        ttk.Button(row2, text=tr("Apply theme"),
                   command=self.on_theme_change).pack(side="left")
        row_lang = ttk.Frame(f)
        row_lang.pack(fill="x", padx=8, pady=8)
        ttk.Label(row_lang, text=tr("Language:")).pack(side="left")
        self.var_lang = tk.StringVar(value=i18n.current())
        lang_cb = ttk.Combobox(row_lang, textvariable=self.var_lang,
                               values=["zh-CN", "zh-TW"], state="readonly",
                               width=8)
        lang_cb.pack(side="left", padx=6)
        lang_cb.bind("<<ComboboxSelected>>", lambda _e: self.on_lang_change())
        row3 = ttk.Frame(f)
        row3.pack(fill="x", padx=8, pady=8)
        ttk.Label(row3, text=tr("data dir: ") + str(paths.data_dir())).pack(side="left")
        ttk.Button(row3, text=tr("Open data folder"),
                   command=self.on_open_datadir).pack(side="left", padx=8)
        info = tr("Settings persist to gui_settings.json inside the data dir.\n"
                  "TSM_DATA_DIR env overrides the data dir location (highest priority).\n"
                  "Theme (light/dark) applies instantly and persists across restarts.\n"
                  "Linux needs python3-tk for this GUI; Windows/macOS official Python "
                  "ships tkinter.\nPillow is optional (satellite inline display only).")
        ttk.Label(f, text=info, justify="left").pack(anchor="w", padx=8, pady=8)

    def on_lang_change(self):
        """Persist the language choice; simple-reliable semantics: the new
        language fully applies after a GUI restart (status bar says so)."""
        lang = self.var_lang.get()
        i18n.set_lang(lang)
        self.settings["lang"] = lang
        dest = save_settings(self.settings)
        self.set_status(tr("language saved — restart the GUI to apply everywhere")
                        + f" -> {dest}")

    def on_theme_change(self):
        theme = self.var_theme.get()
        self.apply_theme(theme)
        self.settings["theme"] = self.theme
        dest = save_settings(self.settings)
        self.set_status(f"theme -> {self.theme}; settings saved -> {dest}")

    def on_save_settings(self):
        self.settings["proxy"] = self.var_proxy.get().strip()
        dest = save_settings(self.settings)
        self.set_status(f"settings saved -> {dest}")

    def on_open_datadir(self):
        d = paths.data_dir()
        d.mkdir(parents=True, exist_ok=True)
        helper = open_in_system(d)
        self.set_status(f"opened data dir via {helper}")


def run(args) -> int:
    """CLI entry: `tsm gui [--proxy URL]`."""
    if not TK_OK:
        print(tr("[FAIL] tkinter not available — Linux: install python3-tk; "
                 "Windows/macOS official Python includes it."))
        return 2
    root = tk.Tk()
    try:
        TsmGui(root, proxy=getattr(args, "proxy", None))
        root.mainloop()
    except tk.TclError as e:
        print(f"{tr('cannot start GUI (no display?)')}: {e}")
        return 2
    return 0
