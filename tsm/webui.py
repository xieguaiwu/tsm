# -*- coding: utf-8 -*-
"""tsm serve — local web dashboard (stdlib only, zero new deps).

Design rules (Phase 2 task, mirrors gui.py):
- ThreadingHTTPServer on 127.0.0.1 by default (--host to expose to LAN).
- ``/`` serves ONE embedded single-page dashboard: no CDN, no external
  assets, works offline except where a layer itself needs the network.
- ``/api/<layer>`` wraps the existing module functions — no business logic
  duplicated here (same rule as gui.py).
- DEGRADE, DON'T DIE: every layer returns JSON; SourceUnavailable and any
  other exception land in ``{"error": ...}`` with HTTP 200 so the frontend
  card can render an unreachable state without killing the page.
- Language: the page embeds zh-TW / zh-CN labels and picks per
  ``navigator.language``; server responses are language-neutral data.

Known limits: /api/sat downloads GIBS tiles on demand (slow, cached on disk
by date); /api/air depends on the OpenSky anonymous tier (rate-limited).
"""

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from tsm import __version__, i18n
from tsm.i18n import tr

DEFAULT_PORT = 8626


# ────────────────────────────── data plumbing ──────────────────────────────

def resolve_proxy(cli_proxy: str | None = None) -> str | None:
    """Priority: CLI --proxy > env (https/http/all) > saved GUI settings."""
    from tsm import gui
    try:
        return gui.resolve_proxy(cli_proxy, gui.load_settings().get("proxy"))
    except Exception:
        return cli_proxy


def _json_error(e: Exception) -> dict:
    return {"error": tr("unreachable") + f" ({e})"}


def layer_mnd() -> dict:
    from tsm import mnd
    rows = sorted(mnd.load_csv().values(), key=lambda d: d["date"])
    recent = rows[-60:]
    return {
        "rolling": mnd.rolling(window=7),
        "days_total": len(rows),
        "recent": recent,
    }


def layer_air(proxy=None) -> dict:
    from tsm import air
    states = air.parse_states(air.fetch_states(proxy=proxy))
    detail = []
    for st in states:
        cls, reason = air.classify(st)
        detail.append({
            "callsign": st.get("callsign") or "",
            "class": cls, "reason": reason,
            "lat": st.get("lat"), "lon": st.get("lon"),
            "alt": st.get("baro_alt"), "vel": st.get("velocity"),
        })
    return {"summary": air.summarize(states), "detail": detail}


def layer_wx(proxy=None) -> dict:
    from tsm import geo, wx
    fetched = wx.fetch_marine(geo.GRID_POINTS, proxy=proxy)
    days = None
    for d in fetched:
        if not d.get("unavail"):
            days = d["daily"]["wave_height_max"]
            break
    return {
        "points_ok": sum(1 for d in fetched if not d.get("unavail")),
        "points_total": len(fetched),
        "wave_14d": days,                       # 14 values or None
        "month_window": geo.MONTH_WINDOW_SCORES,
    }


def layer_cable(proxy=None) -> dict:
    from tsm import cable
    from tsm.sources import SourceUnavailable, http_get
    try:
        html = http_get(cable.MODA_URL, proxy=proxy).decode("utf-8", "replace")
        faults = cable.parse_faults(html)
        cable.save_status(faults)
        return {"faults": faults, "cached": False}
    except SourceUnavailable as e:
        cached = cable.load_status()
        if cached:
            return {"faults": cached.get("faults") or [], "cached": True,
                    "note": f"MODA {e}"}
        raise


def layer_poly(proxy=None) -> dict:
    from tsm import poly
    snap = poly.gather(proxy=proxy)
    return {"prob": snap.get("prob"), "source": snap.get("source"),
            "sources": snap.get("sources") or []}


def layer_index(proxy=None) -> dict:
    from tsm import index_ as idx
    components, notes = idx.gather(proxy=proxy)
    out = idx.compute(components)
    return {"result": out, "notes": notes}


def layer_report(proxy=None, save: bool = False) -> dict:
    from tsm import report
    brief = report.gather(proxy=proxy)
    if save:
        from datetime import date
        import time as _t
        from tsm import paths
        d = paths.reports_dir()
        d.mkdir(parents=True, exist_ok=True)
        dest = d / f"{date.today().isoformat()}.json"
        brief["saved_at"] = _t.time()
        tmp = dest.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(brief, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(dest)
    return brief


def layer_snapshot() -> dict | None:
    from tsm import paths
    d = paths.reports_dir()
    files = sorted(d.glob("*.json"))
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def layer_zones() -> dict:
    from tsm import zones
    return {"zones": zones.load_all(), "active": zones.active_count()}


def layer_sat(date_str: str | None = None, proxy=None) -> dict:
    from datetime import date as _date
    from tsm import geo, sat
    date_str = date_str or _date.today().isoformat()
    try:
        _date.fromisoformat(date_str)
    except ValueError:
        raise ValueError(f"bad date {date_str} (need YYYY-MM-DD)")
    path, used = sat.save_image(geo.STRAIT_BBOX, date_str, proxy=proxy)
    if not path or not path.exists():
        raise RuntimeError("no GIBS data within 10 days")
    return {"file": str(path), "date": used, "bytes": path.stat().st_size}


# ────────────────────────────── HTTP handler ──────────────────────────────

class TsmHandler(BaseHTTPRequestHandler):
    """One-shot JSON API over the existing layers. Server-held proxy value."""

    server_proxy: str | None = None
    protocol_version = "HTTP/1.1"

    # silence per-request logging (dashboard polls; noise only)
    def log_message(self, *a, **kw):  # noqa: N802
        pass

    def _send(self, body: bytes, ctype: str, code: int = 200) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code: int = 200) -> None:
        self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", code)

    def do_GET(self):  # noqa: N802
        try:
            u = urlparse(self.path)
            q = parse_qs(u.query)
            p = u.path
            if p in ("/", "/index.html"):
                self._send(_PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif p == "/api/mnd":
                self._json(layer_mnd())
            elif p == "/api/air":
                self._json(_wrap(self.server_proxy, layer_air))
            elif p == "/api/wx":
                self._json(_wrap(self.server_proxy, layer_wx))
            elif p == "/api/cable":
                self._json(_wrap(self.server_proxy, layer_cable))
            elif p == "/api/poly":
                self._json(_wrap(self.server_proxy, layer_poly))
            elif p == "/api/index":
                self._json(_wrap(self.server_proxy, layer_index))
            elif p == "/api/report":
                save = q.get("save", ["0"])[0] == "1"
                self._json(_wrap(self.server_proxy, layer_report, save=save))
            elif p == "/api/snapshot":
                self._json(layer_snapshot())
            elif p == "/api/zones":
                self._json(layer_zones())
            elif p == "/api/sat":
                date_str = q.get("date", [None])[0]
                self._json(_wrap(self.server_proxy, layer_sat, date_str=date_str))
            elif p == "/api/satimg":
                self._send_satimg(q)
            else:
                self._json({"error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:   # last-resort: never kill the server thread
            self._json({"error": str(e)}, 500)

    def _send_satimg(self, q) -> None:
        """Serve the newest satellite image in the data dir (image bytes)."""
        from tsm import paths
        d = paths.sat_dir()
        files = sorted(d.glob("*.png")) + sorted(d.glob("*.jpeg"))
        if not files:
            self._json({"error": "no image downloaded yet"}, 404)
            return
        body = files[-1].read_bytes()
        self._send(body, "image/jpeg" if files[-1].suffix == ".jpeg"
                   else "image/png")

    def do_POST(self):  # noqa: N802
        try:
            if urlparse(self.path).path != "/api/zones":
                self._json({"error": "not found"}, 404)
                return
            n = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(n) or b"{}")
            from tsm import zones
            action = payload.get("action", "add")
            if action == "add":
                zones.add(payload.get("name", ""),
                          payload.get("end_date", ""),
                          payload.get("source", ""))
            elif action == "remove":
                zones.remove(payload.get("name", ""))
            else:
                self._json({"error": f"unknown action {action}"}, 400)
                return
            self._json(layer_zones())
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._json({"error": str(e)}, 400)


def _wrap(proxy, fn, *a, **kw):
    """Run a layer, converting every failure into {'error': ...} (HTTP 200)."""
    try:
        return fn(*a, proxy=proxy, **kw) if "proxy" in fn.__code__.co_varnames \
            else fn(*a, **kw)
    except Exception as e:
        return _json_error(e)


# ────────────────────────────── run() ──────────────────────────────

def run(args) -> int:
    TsmHandler.server_proxy = resolve_proxy(args.proxy)
    httpd = ThreadingHTTPServer((args.host, args.port), TsmHandler)
    url = f"http://{args.host}:{args.port}/"
    print(tr(f"[OK] tsm {__version__} web dashboard -> {url}"))
    print(tr("[i] Ctrl+C to stop; data dir: ") + _data_dir_str())
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n" + tr("interrupted, exiting"))
    finally:
        httpd.server_close()
    return 0


def _data_dir_str() -> str:
    from tsm import paths
    return str(paths.data_dir())


# ───────────────────────── embedded single-page dashboard ──────────────────────────────
# No external assets: works offline (only the data layers themselves need
# the network). zh-TW/zh-CN labels embedded; lang auto-detected per browser.

_PAGE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>tsm — Taiwan Strait Monitor</title>
<style>
:root{--bg:#0d1117;--card:#161b22;--edge:#30363d;--fg:#e6edf3;--dim:#8b949e;
--acc:#58a6ff;--red:#f85149;--org:#d29922;--grn:#3fb950;--mag:#bc8cff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font:14px/1.45 system-ui,-apple-system,"Noto Sans TC",sans-serif}
header{display:flex;flex-wrap:wrap;align-items:center;gap:10px;
padding:10px 16px;background:var(--card);border-bottom:1px solid var(--edge);
position:sticky;top:0;z-index:5}
header h1{font-size:16px;margin:0 auto 0 0}
button{background:var(--edge);color:var(--fg);border:1px solid var(--edge);
border-radius:6px;padding:5px 12px;cursor:pointer;font-size:13px}
button:hover{border-color:var(--acc)}
button:disabled{opacity:.45;cursor:wait}
main{max-width:1100px;margin:0 auto;padding:14px;display:grid;gap:14px}
.card{background:var(--card);border:1px solid var(--edge);border-radius:10px;
padding:12px 14px;min-width:0}
.card h2{font-size:13px;margin:0 0 8px;color:var(--dim);font-weight:600;
letter-spacing:.4px}
.hero{display:flex;flex-wrap:wrap;gap:18px;align-items:center}
#gzei{font-size:56px;font-weight:700;line-height:1}
.pill{border-radius:20px;padding:3px 12px;font-size:13px;font-weight:600}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{text-align:left;padding:3px 8px;border-bottom:1px solid var(--edge)}
th{color:var(--dim);font-weight:600}
.stats{display:flex;gap:22px;flex-wrap:wrap}
.stat .n{font-size:26px;font-weight:700}
.stat .l{font-size:11px;color:var(--dim)}
.muted{color:var(--dim);font-size:12px}
.err{color:var(--red);font-size:12.5px}
.ok{color:var(--grn)}
form{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
input{background:var(--bg);color:var(--fg);border:1px solid var(--edge);
border-radius:6px;padding:5px 8px;font-size:13px}
footer{color:var(--dim);font-size:11.5px;padding:6px 2px}
svg .coast{fill:#1c2a3a;stroke:#3d6a8f;stroke-width:1.2}
svg .mid{stroke:var(--red);stroke-width:1.4;stroke-dasharray:6 5;fill:none}
svg .cable{stroke:var(--mag);stroke-width:1.3;fill:none;stroke-dasharray:2 3}
svg .cable.bad{stroke:var(--red);stroke-width:2}
svg text{fill:var(--dim);font-size:10px}
.note{font-size:11.5px;color:var(--org)}
.spin{display:inline-block;width:14px;height:14px;border:2px solid var(--edge);
border-top-color:var(--acc);border-radius:50%;animation:s 1s linear infinite}
@keyframes s{to{transform:rotate(360deg)}}
.lvl-low{background:#123d29;color:var(--grn)} .lvl-elev{background:#3d2e12;color:var(--org)}
.lvl-med{background:#3d2500;color:#e3a008} .lvl-high{background:#43141a;color:var(--red)}
.lvl-ext{background:#5c0f14;color:#fff}
.gauge{height:8px;background:var(--edge);border-radius:4px;overflow:hidden;margin-top:6px}
.gauge>i{display:block;height:100%;background:var(--acc)}
</style>
</head>
<body>
<header>
<h1>🛡 <span data-k="title">台海動態監測</span> <span class="muted">tsm v__VER__</span></h1>
<span class="muted" id="upd"></span>
<button id="langBtn">繁 / 简</button>
<button id="refreshBtn" data-k="refresh">更新</button>
<label class="muted" style="display:flex;align-items:center;gap:4px">
<input type="checkbox" id="autoChk" style="width:auto"> <span data-k="auto">自動更新</span>
<select id="autoMin"><option>15</option><option selected>30</option><option>60</option></select>
<span data-k="min">分</span></label>
</header>
<main>
<div class="card hero">
<div><div class="stat"><div class="l" data-k="gzei">灰色地帶升級指數</div>
<div id="gzei">--</div><div id="gzeiLvl" class="pill lvl-low">--</div>
<div class="muted" id="gzeiConf"></div></div></div>
<div style="flex:1;min-width:260px" id="gzeiParts"></div>
</div>
<div class="card">
<h2 data-k="map">台海示意圖（軍機即時位置／中線／海纜示意路由）</h2>
<div id="map" style="max-width:760px"></div>
<div class="muted" data-k="mapNote">示意圖，非測繪產品；軍機分類為啟發式、低信心。</div>
</div>
<div class="grid2">
<div class="card"><h2 data-k="mnd">國防部官方統計</h2><div id="mnd"></div></div>
<div class="card"><h2 data-k="sea">海況</h2><div id="sea"></div></div>
<div class="card"><h2 data-k="air">空情即時</h2><div id="air"></div></div>
<div class="card"><h2 data-k="cable">海纜</h2><div id="cable"></div></div>
<div class="card"><h2 data-k="mk">市場 P(動武)</h2><div id="mk"></div></div>
<div class="card"><h2 data-k="zones">區域登記</h2><div id="zones"></div></div>
<div class="card"><h2 data-k="sat">衛星真色影像</h2>
<button id="satBtn" data-k="satDl">下載最新</button> <span class="muted" id="satMsg"></span>
<div id="satBox" style="margin-top:8px"></div></div>
</div>
<footer>GZEI 是啟發式合成指標，非情報產品。資料來源：國防部每日即時軍事動態、Open-Meteo Marine、OpenSky、數位發展部、Polymarket/Manifold、NASA GIBS。本頁為 tsm 本機 Web 儀表板，資料僅存於本機。</footer>
</main>
<script>
"use strict";
var LANG="cn";
if(/^(zh(-|_)?(TW|HK|MO)|.*Hant)/i.test(navigator.language)) LANG="tw";
var S={
tw:{title:"台海動態監測",refresh:"更新",auto:"自動更新",min:"分",gzei:"灰色地帶升級指數 GZEI",
map:"台海示意圖（軍機即時位置／中線／海纜示意路由）",mapNote:"示意圖，非測繪產品；軍機分類為啟發式、低信心。",
mnd:"國防部官方統計",sea:"海況",air:"空情即時",cable:"海纜",mk:"市場 P(動武)",zones:"區域登記",
sat:"衛星真色影像",satDl:"下載最新",sorties:"共機(7日均值)",crossed:"越中線",naval:"共艦",
days:"天資料",wave:"最大浪高 m",calm:"適航日(<1.25m)",month:"月份窗口",inAir:"架在空",
mil:"軍機",sus:"疑似",civ:"民航",unk:"不明",active:"活動故障",cached:"快取",prob:"混合機率",
mid:"海峽中線",
add:"新增",rm:"移除",name:"名稱",end:"結束日",src:"來源",unreach:"無法連線",lastSnap:"最後快照",
military:"軍機",suspect:"疑似",civil:"民航",unknown:"不明",callsign:"呼號",class:"分類",
reason:"判定依據",conf:"信心",loading:"取得中…",downloaded:"已下載",noSnap:"尚無快照"},
cn:{title:"台海动况监测",refresh:"刷新",auto:"自动刷新",min:"分",gzei:"灰色地带升级指数 GZEI",
mid:"海峡中线",
map:"台海示意图（军机即时位置／中线／海缆示意路由）",mapNote:"示意图，非测绘产品；军机分类为启发式、低置信。",
mnd:"国防部官方统计",sea:"海况",air:"空情即时",cable:"海缆",mk:"市场 P(动武)",zones:"区域登记",
sat:"卫星真色影像",satDl:"下载最新",sorties:"共机(7日均值)",crossed:"越中线",naval:"共舰",
days:"天数据",wave:"最大浪高 m",calm:"适航日(<1.25m)",month:"月份窗口",inAir:"架在空",
mil:"军机",sus:"疑似",civ:"民航",unk:"不明",active:"活动故障",cached:"缓存",prob:"混合概率",
add:"添加",rm:"移除",name:"名称",end:"结束日",src:"来源",unreach:"无法连接",lastSnap:"最后快照",
military:"军机",suspect:"疑似",civil:"民航",unknown:"不明",callsign:"呼号",class:"分类",
reason:"判定依据",conf:"置信",loading:"获取中…",downloaded:"已下载",noSnap:"暂无快照"}};
function t(k){return S[LANG][k]||k}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){
return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function fJ(path,opt){return fetch(path,opt).then(function(r){return r.json()})
.then(function(d){if(d&&d.error&&!d._soft)throw new Error(d.error);return d})}
function fmt(n,d){return (n==null||isNaN(n))?"--":Number(n).toFixed(d==null?1:d)}
var CLS_COLOR={military:"#f85149",suspect:"#d29922",civil:"#8b949e",unknown:"#30363d"};
var LVL_CLS={low:"lvl-low",elevated:"lvl-elev",medium:"lvl-med",high:"lvl-high",extreme:"lvl-ext"};

/* ── schematic strait map ── */
var W=700,H=460;
function px(lon,lat){return [ (lon-117)/(124-117)*W, (26.5-lat)/(26.5-21)*H ]}
function poly(pts){return pts.map(function(p){var q=px(p[0],p[1]);
return q[0].toFixed(1)+","+q[1].toFixed(1)}).join(" ")}
var MAINLAND=[[119.6,26.5],[119.6,25.9],[119.75,25.2],[119.0,24.6],[118.1,24.5],[117.6,23.8],[117.3,23.2],[117.3,21.0]];
var TAIWAN=[[121.55,26.5],[121.5,25.3],[121.0,25.0],[120.55,24.4],[120.2,23.5],[120.4,22.7],[120.7,21.9],[120.9,21.0]];
var CABLES=[
 {n:"臺馬(示意)",pts:[[121.45,25.18],[120.6,25.8],[119.95,26.16]],key:"taima"},
 {n:"淡水-福州(示意)",pts:[[121.45,25.18],[120.4,25.4],[119.68,25.95]],key:"fuzhou"}];
function drawMap(air){var s='<svg viewBox="0 0 '+W+" "+H+'" style="width:100%;height:auto">';
s+='<rect width="'+W+'" height="'+H+'" fill="#0a0f14" rx="8"/>';
s+='<polygon class="coast" points="'+poly(MAINLAND)+" "+px(117,26.5)[0].toFixed(1)+","+px(117,26.5)[1].toFixed(1)+" "+px(117,21)[0].toFixed(1)+","+px(117,21)[1].toFixed(1)+'"/>';
s+='<polygon class="coast" points="'+poly(TAIWAN)+" "+px(124,21)[0].toFixed(1)+","+px(124,21)[1].toFixed(1)+" "+px(124,26.5)[0].toFixed(1)+","+px(124,26.5)[1].toFixed(1)+'"/>';
var m1=px(121.5,26.5),m2=px(118,23);
s+='<line class="mid" x1="'+m1[0].toFixed(1)+'" y1="'+m1[1].toFixed(1)+'" x2="'+m2[0].toFixed(1)+'" y2="'+m2[1].toFixed(1)+'"/>';
var p=px(119.95,26.16);s+='<text x="'+(p[0]-8)+'" y="'+(p[1]-8)+'">馬祖</text>';
p=px(118.33,24.43);s+='<circle cx="'+p[0]+'" cy="'+p[1]+'" r="3" fill="#30363d"/><text x="'+(p[0]+5)+'" y="'+(p[1]+4)+'">金門</text>';
CABLES.forEach(function(c){s+='<polyline class="cable" points="'+poly(c.pts)+'"/>'});
var lab=px(119.2,24.9);s+='<text x="'+lab[0]+'" y="'+lab[1]+'" transform="rotate(-62 '+lab[0]+" "+lab[1]+')" style="fill:#f85149">'+t("mid")+"</text>";
if(air&&air.detail){air.detail.forEach(function(a){
if(a.lat==null||a.lon==null)return;var q=px(a.lon,a.lat);
if(a.lon<117||a.lon>124||a.lat<21||a.lat>26.5)return;
s+='<circle cx="'+q[0].toFixed(1)+'" cy="'+q[1].toFixed(1)+'" r="4" fill="'+(CLS_COLOR[a["class"]]||"#30363d")+'" stroke="#0a0f14" stroke-width="1"><title>'+
esc(a.callsign||a.icao||"?")+" "+esc(a["class"])+"</title></circle>"})}
var c=px(121.45,25.18);s+='<text x="'+(c[0]+6)+'" y="'+c[1]+'">淡水</text>';
var g=px(119.6,25.9);s+='<text x="'+(g[0]-34)+'" y="'+g[1]+'">福州</text>';
s+="</svg>";document.getElementById("map").innerHTML=s}

/* ── cards ── */
function renderMnd(d){var e=document.getElementById("mnd");
if(!d||d.error){e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>";return}
var r=d.rolling||{};
var h='<div class="stats"><div class="stat"><div class="n">'+fmt(r.aircraft)+'</div><div class="l">'+
t("sorties")+'</div></div><div class="stat"><div class="n">'+fmt(r.crossed_median)+
'</div><div class="l">'+t("crossed")+'</div></div><div class="stat"><div class="n">'+
fmt(r.naval,1)+'</div><div class="l">'+t("naval")+'</div></div><div class="stat"><div class="n">'+
d.days_total+'</div><div class="l">'+t("days")+'</div></div></div>';
var rc=d.recent||[],tail=rc.slice(-30);
if(tail.length>1){var maxV=30;var cw=(560/Math.max(tail.length,10));var bars="";
tail.forEach(function(row,i){var v=row.aircraft_total||0;var bh=(v/maxV)*70;
bars+='<rect x="'+(i*cw)+'" y="'+(70-bh)+'" width="'+(cw-1.5)+'" height="'+bh+
'" fill="#58a6ff"><title>'+esc(row.date)+" "+v+'</title></rect>'});
h+='<svg viewBox="0 0 560 72" style="width:100%;margin-top:8px">'+bars+'</svg>'}
e.innerHTML=h}

function renderSea(d){var e=document.getElementById("sea");
if(!d||d.error){e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>";return}
var w=d.wave_14d,h='<div class="muted">'+t("wave")+"（"+d.points_ok+"/"+d.points_total+'）</div>';
if(w&&w.length){var maxV=Math.max.apply(null,w.concat([2]));
h+='<svg viewBox="0 0 560 90" style="width:100%">';
w.forEach(function(v,i){var bh=Math.max(2,(v/maxV)*62);
h+='<rect x="'+(i*40)+'" y="'+(62-bh)+'" width="30" height="'+bh+'" fill="'+
(v<1.25?'#3fb950':v<2.5?'#d29922':'#f85149')+'"><title>D+'+i+" "+fmt(v,2)+'m</title></rect>';
h+='<text x="'+(i*40)+'" y="78" font-size="9">'+i+"</text>"});
h+="</svg>";var calm=w.filter(function(v){return v!=null&&v<1.25}).length;
h+='<div class="muted">'+t("calm")+"： "+calm+"/14</div>"}
else h+='<div class="muted">'+t("unreach")+"</div>";
h+='<div class="muted" style="margin-top:8px">'+t("month")+"</div>";
h+='<svg viewBox="0 0 560 60" style="width:100%">';
Object.keys(d.month_window).forEach(function(m,i){var v=d.month_window[m];
h+='<rect x="'+(i*40)+'" y="'+(40-(v/10)*34)+'" width="30" height="'+((v/10)*34)+
'" fill="#58a6ff" opacity="'+(v>=7?"1":".45")+'"><title>'+m+"月 "+v+"</title></rect>";
h+='<text x="'+(i*40)+'" y="56" font-size="9">'+m+"</text>"});
h+="</svg>";e.innerHTML=h}

function renderAir(d){var e=document.getElementById("air");
if(!d||d.error){e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>";return drawMap(null)}
var s=d.summary||{};drawMap(d);
var h='<div class="stats"><div class="stat"><div class="n">'+s.total+'</div><div class="l">'+
t("inAir")+'</div></div><div class="stat"><div class="n" style="color:#f85149">'+s.military+
'</div><div class="l">'+t("mil")+'</div></div><div class="stat"><div class="n" style="color:#d29922">'+
s.suspect+'</div><div class="l">'+t("sus")+'</div></div><div class="stat"><div class="n">'+
s.civil+'</div><div class="l">'+t("civ")+'</div></div></div>';
var rows=(d.detail||[]).filter(function(a){return a["class"]=="military"||a["class"]=="suspect"});
if(rows.length){h+='<table style="margin-top:8px"><tr><th>'+t("callsign")+"</th><th>"+t("class")+
"</th><th>"+t("reason")+"</th></tr>";
rows.slice(0,12).forEach(function(a){h+='<tr><td>'+esc(a.callsign||"—")+"</td><td style=\"color:"+
CLS_COLOR[a["class"]]+'">'+t(a["class"])+"</td><td class=\"muted\">"+esc(a.reason||"")+"</td></tr>"});
h+="</table>"}e.innerHTML=h}

function renderCable(d){var e=document.getElementById("cable");
if(!d||d.error){e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>";return}
var fl=d.faults||[],act=fl.filter(function(f){return f.status=="fault"});
var h='<div class="stat"><div class="n">'+act.length+'</div><div class="l">'+t("active")+
"</div></div>"+(d.cached?' <span class="pill lvl-elev">'+t("cached")+"</span>":"");
if(fl.length){h+='<table style="margin-top:8px"><tr><th>'+t("name")+"</th><th>seg</th><th>"+
t("end")+"</th></tr>";act.slice(0,8).forEach(function(f){h+="<tr><td>"+esc(f.name_zh||"?")+
"</td><td>"+esc(f.segment||"")+"</td><td>"+esc(f.fault_date||"")+"</td></tr>"});h+="</table>"}
else h+='<div class="muted ok">— 0 —</div>';
e.innerHTML=h;var keys=act.some(function(f){return /臺馬|台馬|TSM|TDM|海峽|TSE/.test((f.name_zh||"")+(f.description_zh||""))});
CABLES.forEach(function(c){c.bad=keys&&(c.key=="taima")});
drawMap(lastAir)}

function renderMk(d){var e=document.getElementById("mk");
if(!d||d.error||d.prob==null){e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>";return}
var h='<div class="stat"><div class="n">'+(d.prob*100).toFixed(1)+'%</div><div class="l">'+
t("prob")+" ["+esc(d.source||"")+']</div></div><div class="gauge"><i style="width:'+
Math.min(100,d.prob*100)+'%"></i></div>';
(d.sources||[]).forEach(function(s){h+='<div class="muted" style="margin-top:6px">'+esc(s.source||s.name||"")+
": "+(s.prob!=null?(s.prob*100).toFixed(1)+"%":"—")+"</div>"});
e.innerHTML=h}

function renderIndex(d){var e=document.getElementById("gzeiParts");
if(d&&!d.error){var r=d.result||{};document.getElementById("gzei").textContent=
r.gzei!=null?r.gzei.toFixed(0):"--";
var lv=document.getElementById("gzeiLvl");lv.textContent=(r.level||"--");
lv.className="pill "+(LVL_CLS[r.level]||"lvl-low");
document.getElementById("gzeiConf").textContent=t("conf")+": "+(r.confidence||"--");
var parts=r.parts||{};var rows="";
Object.keys(parts).forEach(function(k){var v=parts[k];if(!v||v.value==null)return;
var pct=Math.min(100,v.value*100);
rows+='<div style="display:flex;align-items:center;gap:8px;margin:3px 0">'+
'<span class="muted" style="width:130px">'+esc(k)+(v.status&&v.status!="OK"?' <span class="note">'+v.status+"</span>":"")+
'</span><div class="gauge" style="flex:1"><i style="width:'+pct+'%"></i></div>'+
'<span class="muted" style="width:56px">×'+fmt(v.weight,2)+"</span></div>"});
e.innerHTML=rows+(d.notes&&d.notes.length?'<div class="note">'+d.notes.map(esc).join("<br>")+"</div>":"")}
else{e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>"}}

function renderZones(d){var e=document.getElementById("zones");
if(!d||d.error){e.innerHTML='<span class="err">'+esc(d&&d.error||t("unreach"))+"</span>";return}
var h='<div class="muted">'+t("active")+": "+d.active+"</div>";
(d.zones||[]).forEach(function(z){h+='<div style="display:flex;gap:8px;align-items:center;margin:5px 0">'+
"<b>"+esc(z.name)+"</b><span class=\"muted\">"+esc(z.end_date)+" "+esc(z.source||"")+
'</span><button style="padding:2px 8px;font-size:11px" onclick="rmZone(\''+
esc(z.name)+"')\">"+t("rm")+"</button></div>"});
h+='<form onsubmit="return addZone(event)"><input id="zn" placeholder="'+t("name")+
'" size="12" required><input id="ze" placeholder="YYYY-MM-DD" size="10" required>'+
'<input id="zs" placeholder="'+t("src")+'" size="10"><button>'+t("add")+"</button></form>";
e.innerHTML=h}
function addZone(ev){ev.preventDefault();
fJ("/api/zones",{method:"POST",headers:{"Content-Type":"application/json"},
body:JSON.stringify({action:"add",name:zn.value,end_date:ze.value,source:zs.value})})
.then(renderZones).catch(function(e){alert(e)});return false}
function rmZone(n){fJ("/api/zones",{method:"POST",headers:{"Content-Type":"application/json"},
body:JSON.stringify({action:"remove",name:n})}).then(renderZones).catch(function(e){alert(e)})}

function setLoading(id){document.getElementById(id).innerHTML='<span class="spin"></span> '+t("loading")}
function fetchCard(path,fn,id){setLoading(id);
fJ(path).then(fn).catch(function(err){fn({_soft:true,error:String(err.message||err)})})}

var lastAir=null;
function refreshAll(){var btn=document.getElementById("refreshBtn");btn.disabled=true;
document.getElementById("upd").textContent=new Date().toLocaleTimeString();
fetchCard("/api/index",renderIndex,"gzeiParts");
fetchCard("/api/mnd",renderMnd,"mnd");
fetchCard("/api/wx",renderSea,"sea");
fetchCard("/api/air",renderAir,"air");
fetchCard("/api/cable",renderCable,"cable");
fetchCard("/api/poly",renderMk,"mk");
fetchCard("/api/zones",renderZones,"zones");
setTimeout(function(){btn.disabled=false},2500)}
var autoTimer=null;
function setAuto(){var on=document.getElementById("autoChk").checked;
var m=parseInt(document.getElementById("autoMin").value,10);
if(autoTimer){clearInterval(autoTimer);autoTimer=null}
if(on){autoTimer=setInterval(refreshAll,m*60000)}}

document.getElementById("langBtn").onclick=function(){
LANG=LANG=="tw"?"cn":"tw";document.querySelectorAll("[data-k]").forEach(function(el){
el.textContent=t(el.dataset.k)});refreshAll()};
document.getElementById("refreshBtn").onclick=refreshAll;
document.getElementById("autoChk").onchange=setAuto;
document.getElementById("autoMin").onchange=setAuto;
document.getElementById("satBtn").onclick=function(){
var b=this;b.disabled=true;document.getElementById("satMsg").innerHTML='<span class="spin"></span>';
fJ("/api/sat").then(function(d){document.getElementById("satMsg").textContent=
t("downloaded")+" "+fmt((d.bytes||0)/1e6,1)+"MB";b.disabled=false;
var box=document.getElementById("satBox");box.innerHTML="";
if(window.pillow_ok!==false){var img=new Image();img.src="/api/satimg?ts="+Date.now();
img.style.maxWidth="100%";img.onerror=function(){box.innerHTML='<span class="muted">'+
esc(d.file||"")+"</span>"};box.appendChild(img)}})
.catch(function(e){document.getElementById("satMsg").textContent=e.message||e;b.disabled=false})};
refreshAll();setAuto();
</script>
</body></html>"""

# resolve the version placeholder once at import (frozen-safe: plain replace)
_PAGE = _PAGE.replace("__VER__", __version__)
