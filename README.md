[**English**](#) | [**中文版**](README_zh.md)

# tsm — Taiwan Strait Monitor

A key-free, zero-dependency CLI that aggregates **public, unauthenticated data sources** on the Taiwan Strait into a daily situation picture: official ROC MND sortie counts, live air traffic, sea-state windows, submarine-cable faults, prediction-market odds — plus a pre-registered composite **Gray-Zone Escalation Index (GZEI)**.

> GZEI is a heuristic composite index, **not an intelligence product**.

## Download & Run (no Python needed)

Prebuilt binaries are attached to every [release](https://github.com/xieguiawu/tsm/releases/latest) — grab the zip for your platform, unzip, run. No Python, no pip, no keys.

| Platform | Download | How to start |
|---|---|---|
| Windows x64 | `tsm-v*-windows-x64.zip` | Unzip → double-click **tsm-gui.exe** (or `tsm.exe report` in a terminal) |
| macOS Apple Silicon | `tsm-v*-macos-arm64.zip` | Unzip → **right-click TSM.app → Open** |

Both binaries are unsigned open source, so the OS asks once on first launch:

- **Windows SmartScreen**: "Windows protected your PC" → *More info* → *Run anyway*.
- **macOS Gatekeeper**: right-click TSM.app → *Open* → *Open*. If it still refuses: `xattr -d com.apple.quarantine TSM.app`.

Each zip includes a short `USAGE.txt` / `HOW-TO-RUN.txt` with the same steps. Already have Python 3.10+? The lighter path is `pip install .` (see [Install](#install)).

## Commands

| Command | What it does | Source (no key needed) |
|---|---|---|
| `tsm report` | **Daily brief**: all layers at once + GZEI + JSON snapshot | all |
| `tsm mnd` | **Official** daily PLA counts (sorties, median-line crossings, naval/official vessels); local CSV register seeded with 421 days of official aggregates (2025-10 → today) | ROC MND daily reports |
| `tsm wx` | 14-day max wave heights at 5 strait points + month-by-month amphibious window table (April best, October second) | Open-Meteo Marine |
| `tsm air` | Live aircraft over the strait, heuristic military/suspect classification (low confidence, verify by eye) | OpenSky (anonymous) |
| `tsm sat` | Truecolor satellite image with automatic date walk-back (≤10 days) | NASA GIBS WMTS (MODIS Aqua/Terra) |
| `tsm cable` | Submarine cable fault table (Tamsui/Matsu landings incl.) | MODA fault status page |
| `tsm poly` | Blended conflict odds: Polymarket (real money, w=1.0) + Manifold (play, w=0.4), per-source spread, snapshot cache — never invents a number | Gamma API / Manifold API |
| `tsm index` | GZEI 0-100 + component breakdown + confidence | wx + air + mnd + zones |
| `tsm zones` | Manual register of NOTAM/exercise zones (list/add/rm) | local zones.json |
| `tsm watch` | Loop one-line status every N minutes | — |
| `tsm gui` | **tkinter GUI**: nine tabs over every layer, thread-safe fetch, offline snapshot view | all |
| `tsm serve` | **Web dashboard** in your browser: schematic strait map, charts, all layers + GZEI — same engine as the PWA | all |

## Web dashboard (`tsm serve`)

`tsm serve [--port 8626] [--host 127.0.0.1] [--no-browser] [--proxy URL]` starts a local web dashboard (stdlib `http.server`, no new dependencies) and opens it in your browser:

- **One embedded page, no CDN**: schematic strait map (median line, Matsu/Kinmen, cable routes, live aircraft dots), GZEI hero with component bars, MND 30-day chart, 14-day sea-state bars, air/cable/markets/zones cards.
- Every card fails independently (unreachable sources never break the page); zh-TW / zh-CN toggle built in.
- Binds 127.0.0.1 by default; use `--host 0.0.0.0` to open it on the LAN (e.g. phone on the same Wi-Fi).
- The tkinter `gui` remains fully supported; `serve` is the better-looking default on Linux (no python3-tk needed).

## PWA (mobile, no app store)

`pwa/` is an installable Progressive Web App — same data layers, mobile-first layout, offline shell, data stays on the device:

- Hosted automatically at `https://xieguaiwu.github.io/tsm/` (workflow `pwa-pages.yml`), or self-hosted by the relay worker (below).
- Open-Meteo / Manifold / OpenSky / Polymarket are fetched by the browser directly; the two official pages (MND, MODA) have no CORS headers, so they go through a **narrow allowlisted relay worker** (`worker/`, mnd.gov.tw + moda.gov.tw + OpenSky + Polymarket only) — deploy your own in 3 commands: `npm i -g wrangler && wrangler login && wrangler deploy` (see `worker/README.md`).
- Without a worker the app degrades: GZEI falls back to the OpenSky layer (low confidence), cable card shows the last cached snapshot, MND keeps the bundled 421-day seed.
- The JS parsers in `pwa/tsm_core.js` are 1:1 ports of the Python ones and are cross-validated against the repo's own fixtures on every push (`node pwa/tests/run_tests.mjs`).

## GUI (`tsm gui`)

A zero-dependency tkinter front-end (`tsm gui [--proxy URL]`): a nine-tab Notebook over every data layer. All network/heavy work runs in background threads and updates the UI via `after()` — the window never freezes; each tab fails independently into a red status bar without killing the app.

| Tab | Contents |
|---|---|
| Overview | Big GZEI number + level + confidence; auto-loads the newest `tsm report` JSON snapshot (works offline); live GZEI compute button; optional auto-refresh loop (watch one_cycle every N min) |
| Sea State | 14-day × 5-point wave-height table + month window table |
| Air | Live counts + military/suspect detail table; "Record to history" button |
| MND | Official daily counts table (local CSV; optional online fetch) |
| Cable | Active submarine-cable fault table (falls back to cached snapshot) |
| Markets | Blended conflict odds + per-source spread |
| Sat | Truecolor image download + inline display (needs Pillow for JPEG→PNG); without it, "Open with system viewer" (xdg-open / open / startfile per platform) |
| Zones | Registered NOTAM/exercise entries + add/remove form |
| Settings | Proxy persistence (`gui_settings.json` in the data dir), data-dir display + "Open data folder" |

Linux needs `python3-tk` (Debian/Ubuntu: `sudo apt install python3-tk`); Windows/macOS official Python includes tkinter. Pillow stays optional (satellite inline display only).

## Install

All platforms: **Python 3.10+ stdlib only** (optional: Pillow for satellite stitching, pytest for tests). `--proxy http://host:port` is accepted before or after every subcommand; env `http_proxy`/`https_proxy` honored by default.

**Linux / macOS** — any of:

```sh
git clone https://github.com/xieguaiwu/tsm.git && cd tsm
pip install .            # or: pipx install ~/tsm  →  `tsm` on PATH
# or without installing:
python3 -m tsm version
# or the zero-PIF launcher (sets PYTHONPATH for you):
ln -sf "$PWD/bin/tsm" ~/.local/bin/tsm && tsm version
```

**Windows** — `py` (Python launcher) ships with python.org installs:

```bat
git clone https://github.com/xieguaiwu/tsm.git && cd tsm
py -m tsm version
pip install .            # then use `tsm` directly
```

The console reconfigure handles UTF-8 output automatically; if your terminal still shows mojibake, run `chcp 65001` once per session.

**Data directory** (all JSON/CSV registers, satellite images, report snapshots):

| Platform | Default location |
|---|---|
| Linux | `~/.local/share/tsm/` (or `$XDG_DATA_HOME/tsm`) |
| macOS | `~/Library/Application Support/tsm/` |
| Windows | `%LOCALAPPDATA%\\tsm\` |
| any (override) | `$TSM_DATA_DIR` — highest priority, e.g. `TSM_DATA_DIR=/tmp/tsmx tsm index` |

First run seeds the MND register with 421 days of official daily aggregates (packaged, no network needed); existing registers are never overwritten.

Tests: `python3 -m pytest tests/ -q` (116 tests; GUI widget smoke auto-skips on headless CI).

## GZEI formula (pre-registered, data-calibrated)

`GZEI = 100 × (0.40·air_norm + 0.15·crossed_norm + 0.20·naval_notam_norm + 0.15·sea_state_invasion_favor + 0.10·month_factor)`

- `air_norm`: MND daily sorties, 7-day mean / 25 (25 ≈ p90 of 421 official days; mean 8.8, p90 23, max 130). Falls back to OpenSky history, then live snapshot (confidence drops).
- `crossed_norm`: MND median-line crossings, 7-day mean / 15. 205 of 421 official days are zero; exercise days run 17–90 — a strait-specific step signal.
- `naval_notam_norm`: active NOTAM/exercise-zone entries / 5 (user-maintained register).
- `sea_state_invasion_favor`: fraction of next 14 forecast days with waves < 1.25 m.
- `month_factor`: literature-derived month window (northeast monsoon Oct–Mar gives 2–3 m seas; typhoon season Jun–Aug; April is the standard optimum).
- Levels: `<30 low | <50 elevated | <70 medium | <85 high | ≥85 extreme`. Every weight change must bump the version in `docs/formula.md` — code only mirrors it.

## Credits & licenses

The MND scraper/parser and the 421-day data seed are ported from [madeye/taiwan-strait-monitor](https://github.com/madeye/taiwan-strait-monitor) (MIT). The cable layer is ported from [s0914712/taiwan-grayzone-monitor](https://github.com/s0914712/taiwan-grayzone-monitor) (MIT). The prediction-market design follows [taiwan-strait-sentinel](https://github.com/hanschn/taiwan-strait-sentinel) (ideas + verified slugs; code rewritten). Full attribution: [NOTICE.md](NOTICE.md). GPL-licensed sources were **not** copied.

## Known limits

- `air` classification is heuristic (callsign/typecode tables) — false positives/negatives; OpenSky anonymous tier is rate-limited (HTTP 429 → graceful skip).
- `sat` depends on GIBS lag (1–3 days) and MODIS daily coverage (Terra has swath gaps); stitching needs Pillow.
- China MSA notices are WAF-blocked from overseas IPs → zones stay manual (`tsm zones add`).
- GZEI baselines (25 sorties / 5 zones) will be recalibrated after 30 days of live accumulation.

[**中文版**](README_zh.md)
