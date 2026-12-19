# -*- coding: utf-8 -*-
"""tsm i18n — zero-dependency Traditional Chinese (zh-TW) UI layer.

Design (Lane D task, 面向台湾民众):
- NO OpenCC / no new runtime deps. Two embedded tables do all the work:
    WORD_MAP  word/phrase-level Taiwan-usage corrections (applied FIRST,
              longest key wins) — 信息→資訊, 网络→網路, 数据→資料 ...
              Also carries a small set of English UI fragments so dynamic
              f-string status lines come out in Chinese.
    S2T       character-level simplified→traditional map, covering only the
              characters this project actually uses (plus the word-map keys).
    EXACT     whole-string UI table (tab titles, buttons, static labels,
              disclaimers) checked before anything else — gives proper
              zh-TW renderings for English source strings.
- Conversion is one-directional (s→t), so tr() is idempotent: traditional
  text passed through tr() comes back unchanged.
- Language priority: explicit set_lang() > TSM_LANG env > GUI settings
  `lang` field (gui_settings.json) > system locale probe. Probe failure is
  conservative: zh-CN (current behaviour, zero regression for existing
  users).
- Scope: UI framework strings ONLY. Raw data fetched from sources (cable
  table fields, market questions, callsigns) is never passed through tr().
- Proper nouns: traditional mode always renders 國防部 / 海峽中線 /
  解放軍 (Taiwan usage), never the PRC-style forms.
"""

import json
import locale
import os
import subprocess
import sys
import warnings

ZH_CN = "zh-CN"
ZH_TW = "zh-TW"

# ────────────────────────── word/phrase level (applied first) ──────────────────────────
# Taiwan-usage corrections + English UI fragments for dynamic f-strings.
# Keys are matched as substrings, longest first. Values must be stable under
# tr() (no key substrings, no simplified chars) — pinned by tests.
WORD_MAP = {
    # ── Taiwan terminology (simplified or cross-strait variants in) ──
    "信息": "資訊",
    "网络": "網路",
    "视频": "影片",
    "软件": "軟體",
    "智能": "智慧",
    "数据": "資料",
    "數據": "資料",
    "服务器": "伺服器",
    "默认": "預設",
    "点击": "點擊",
    "支持": "支援",
    "界面": "介面",
    "程序": "程式",
    "优化": "最佳化",
    "退出": "結束",
    "刷新": "重新整理",
    "日志": "日誌",
    "记录": "紀錄",
    "低置信": "低信心",
    "动况": "動態",
    "MND官方": "國防部官方",
    "置信": "信心",
    # ── English UI fragments (dynamic f-strings; longest first) ──
    "no report snapshot yet — press 'Compute live GZEI'":
        "尚無簡報快照——請按「計算即時 GZEI」",
    "loaded latest report snapshot": "已載入最新簡報快照",
    "loaded snapshot": "已載入快照",
    "report snapshot": "簡報快照",
    "cached snapshot": "快取快照",
    "snapshot:": "快照：",
    "snapshot": "快照",
    "computed live": "即時計算完成",
    "computing GZEI...": "正在計算 GZEI…",
    "fetching MND site (needs proxy)...": "正在抓取國防部網站（需代理）…",
    "fetching latest": "抓取最新",
    "fetching...": "取得中…",
    "fetched": "已取得",
    "auto-refresh cycle done": "自動重新整理已完成一輪",
    "auto-refresh off": "自動重新整理已關閉",
    "sea state: all points unavailable": "海況：所有點位皆無法取得",
    "recorded; history now": "已記錄；歷史現有",
    "recording...": "記錄中…",
    "register reloaded": "登記已重新載入",
    "register now holds": "登記現有",
    "register holds": "登記現有",
    "register now": "登記現有",
    "csv days)": "天資料）",
    "csv days": "天資料",
    "recorded days": "個記錄日",
    "days stored": "天已記錄",
    "no reports parsed today": "今日無可解析的報告",
    "reports": "份報告",
    "upserted": "已寫入",
    "entries": "筆",
    "no fault entries parsed": "未解析到故障條目",
    "MND 7d mean": "國防部 7 日均值",
    "MND official 7d mean": "國防部官方 7 日均值",
    "OpenSky 7d rolling mean": "OpenSky 7 日移動平均",
    "7d mean military+suspect": "7 日均值 軍機+疑似",
    "7d mean aircraft": "7 日均值 架次",
    "7d mean": "7 日均值",
    "crossed-median": "越中線",
    "crossed": "越線",
    "sorties": "架次",
    "aircraft": "架次",
    "air live": "即時空情",
    "airborne": "架在空",
    "sea today": "今日海況",
    "max wave": "最大浪高",
    "wave_max": "浪高",
    "calm days": "適航日數",
    "calm": "海象平靜",
    "prohibitive": "不宜航行",
    "rough": "風浪大",
    "cable faults active": "海纜活動故障",
    "active faults": "活動故障",
    "strait/Matsu": "海峽/馬祖",
    "market P(动武)": "市場 P(動武)",
    "blended": "混合",
    "source spread": "來源分歧",
    "live sources unreachable; showing cached snapshot":
        "即時來源無法連線；顯示快取快照",
    "(age ": "（距今 ",
    " min)": " 分鐘）",
    "level": "等級",
    "low confidence": "低信心",
    "heuristic, low confidence": "啟發式，低信心",
    "confidence: low": "信心：低",
    "confidence low": "信心 低",
    "confidence: medium": "信心：中",
    "confidence medium": "信心 中",
    "confidence": "信心",
    "medium": "中",
    "military": "軍機",
    "suspect": "疑似",
    "civil": "民航",
    "unknown": "不明",
    "total": "總計",
    "unavailable": "無法取得",
    "unreachable": "無法連線",
    "MND site unavailable": "國防部網站無法連線",
    "OpenSky unavailable": "OpenSky 無法連線",
    "MODA unreachable and no cache": "MODA 無法連線且無快取",
    "MODA unreachable": "MODA 無法連線",
    "all points failed": "所有點位失敗",
    "no MND csv and air history thin": "無國防部 CSV 且空情歷史不足",
    "fallback to live snapshot": "回退至即時快照",
    "(over ": "（統計 ",
    " of ": "，共 ",
    "naval component UNAVAIL": "艦艇元件 UNAVAIL",
    "zones file missing": "區域登記檔缺失",
    "active": "生效中",
    "history": "歷史",
    "loaded": "已載入",
    "saved": "已儲存",
    "no GIBS data within 10 days back from": "近 10 天內無 GIBS 資料，回溯自",
    "data lag: newest available": "資料延滯：最新可用",
    "GIBS download failed": "GIBS 下載失敗",
    "downloading GIBS tiles (walk-back ≤10 days)...":
        "正在下載 GIBS 圖磚（回溯 ≤10 天）…",
    "bad date": "日期錯誤",
    "(need YYYY-MM-DD)": "（需 YYYY-MM-DD）",
    "no image downloaded yet": "尚未下載影像",
    "inline display needs Pillow (PNG); use":
        "內嵌顯示需要 Pillow（PNG）；請用",
    "'Open with system viewer'.": "「以系統看圖程式開啟」。",
    "open with system viewer": "請用系統看圖程式開啟",
    "opened data dir via": "資料目錄開啟方式：",
    "opened via": "開啟方式：",
    "zone added": "區域已新增",
    "zone removed": "區域已移除",
    "zone add needs name and end date": "新增區域需要名稱與結束日期",
    "select a zone row first": "請先選取區域列",
    "zones add needs --name and --end YYYY-MM-DD":
        "zones add 需要 --name 與 --end YYYY-MM-DD",
    "unknown zones command": "未知的 zones 子命令",
    "zones register empty": "區域登記為空",
    "end_date must be YYYY-MM-DD, got": "end_date 需為 YYYY-MM-DD，收到",
    "--date must be YYYY-MM-DD, got": "--date 需為 YYYY-MM-DD，收到",
    "theme": "主題",
    "settings saved": "設定已儲存",
    "error: ": "錯誤：",
    "ready": "就緒",
    "done": "完成",
    "interrupted, exiting": "已中斷，結束",
    "language saved — restart the GUI to apply everywhere":
        "語言已儲存——重啟 GUI 後全面生效",
    "Taiwan MND PLA daily reports, fetching latest":
        "國防部共機動態日報，抓取最新",
    "current month": "當前月份",
    "score": "評分",
}

# ────────────────────────── character level (s→t) ──────────────────────────
# Only characters this project actually renders (corpus-scanned) plus the
# word-map key characters and the acceptance spot-check list. Values must
# never be keys themselves — that is what makes tr() idempotent.
S2T = {
    "产": "產", "况": "況", "动": "動", "务": "務", "区": "區",
    "发": "發", "启": "啟", "场": "場", "峡": "峽", "报": "報",
    "数": "數", "条": "條", "极": "極", "标": "標", "简": "簡",
    "缆": "纜", "马": "馬", "网": "網", "络": "絡", "视": "視",
    "频": "頻", "软": "軟", "体": "體", "据": "據", "认": "認",
    "点": "點", "击": "擊", "优": "優", "记": "記", "录": "錄",
    "军": "軍", "国": "國", "习": "習", "时": "時", "华": "華",
    "号": "號", "闸": "閘", "东": "東", "线": "線", "进": "進",
    "达": "達", "统": "統", "湾": "灣", "风": "風", "卫": "衛",
    "后": "後", "内": "內", "机": "機", "间": "間",
}

# ────────────────────────── whole-string UI table ──────────────────────────
# Checked before word/char conversion. Gives proper zh-TW for English source
# strings (tab titles, buttons, static labels) and pins key sentences.
EXACT = {
    # window / tabs
    "tsm — Taiwan Strait Monitor": "tsm——台海動態監測",
    "Overview": "總覽",
    "Sea State": "海況",
    "Air": "空情",
    "MND": "國防部",
    "Cable": "海纜",
    "Markets": "市場",
    "Sat": "衛星",
    "Zones": "區域",
    "Settings": "設定",
    # overview tab
    "Compute live GZEI": "計算即時 GZEI",
    "auto-refresh every": "自動重新整理：每",
    "min (watch one_cycle)": "分鐘執行一輪 watch",
    "(no report snapshot yet — run `tsm report` or press 'Compute live GZEI')":
        "（尚無簡報快照——請執行 `tsm report` 或按「計算即時 GZEI」）",
    "GZEI 是启发式合成指标，非情报产品。": "GZEI 是啟發式合成指標，非情報產品。",
    "启发式合成指标，非情报产品。": "啟發式合成指標，非情報產品。",
    "GZEI is a heuristic composite index, not an intelligence product.":
        "GZEI 是啟發式合成指標，非情報產品。",
    # report.py daily-brief MND line (template with .format placeholders)
    "[MND官方] 7d均值: 共機 {a} 架次 | 逾越中線 {c} | 共艦 {n} ({d} csv days)":
        "[國防部官方] 7 日均值：共機 {a} 架次 | 逾越中線 {c} | "
        "共艦 {n}（{d} 天資料）",
    # sea state tab
    "Refresh": "重新整理",
    "Open-Meteo Marine — 5 strait points, 14-day daily max wave (m)":
        "Open-Meteo Marine——海峽 5 點位，14 日每日最大浪高（公尺）",
    "[OK] Open-Meteo Marine, 5 strait points, 14-day daily max wave height":
        "[OK] Open-Meteo Marine，海峽 5 點位，14 日每日最大浪高",
    "[FAIL] no marine data available (all points unavailable)":
        "[FAIL] 無海洋資料（所有點位皆無法取得）",
    "month window (literature constants; 10 = best):":
        "月份窗口（文獻常數；10 = 最佳）：",
    # air tab
    "Record to history": "記錄至歷史",
    "OpenSky anonymous — heuristic classification (low confidence)":
        "OpenSky 匿名——啟發式分類（低信心）",
    "Classification is heuristic, low confidence — not an intelligence product.":
        "分類為啟發式判定，低信心——非情報產品。",
    "-- military/suspect detail (low confidence, verify by eye) --":
        "-- 軍機/疑似明細（低信心，請目視確認）--",
    "OpenSky anonymous, bbox 117-124E 21-26.5N":
        "OpenSky 匿名存取，範圍 117-124E 21-26.5N",
    "unknown error": "未知錯誤",
    "OpenSky unreachable — this is a network-layer failure, not a tsm "
    "bug (direct TLS is often SNI-reset; detail: ":
        "OpenSky 無法連線——這是網路層故障，非 tsm 錯誤"
        "（直連 TLS 常被 SNI 重置；詳情：",
    "Fix: set a proxy in Settings (e.g. http://127.0.0.1:7897) or switch "
    "your clash node — EU exit nodes reach OpenSky in ~0.6s.":
        "修法：在「設定」分頁設代理（如 http://127.0.0.1:7897）或換 clash 節點"
        "——歐盟出口節點約 0.6 秒可連上 OpenSky。",
    "Official MND data is unaffected — check the MND tab meanwhile.":
        "國防部官方資料不受影響——期間請看「國防部」分頁。",
    # MND tab
    "Refresh (local CSV)": "重新整理（本機 CSV）",
    "Fetch latest (online)": "線上抓取最新",
    "official ROC MND daily PLA counts (0600-0600 UTC+8 window)":
        "國防部官方每日共機動態統計（0600-0600 UTC+8）",
    "Counts are official ROC MND aggregates; 0600-0600 UTC+8 window.":
        "統計為國防部官方彙整；統計區間 0600-0600（UTC+8）。",
    "Taiwan MND PLA daily reports": "國防部共機動態日報",
    # cable tab
    "MODA 海纜障礙狀況 — falls back to cached snapshot when unreachable":
        "數位發展部 海纜障礙狀況——無法連線時回退快取快照",
    "cable          seg     status   fault_date  estimated  description":
        "海纜            段       狀態     故障日       預估修復    說明",
    # markets tab
    "Polymarket (real, w=1.0) + Manifold (play, w=0.4) — crowd beliefs, "
    "not forecasts":
        "Polymarket（真金，w=1.0）＋Manifold（玩錢，w=0.4）——群眾信念，非預測",
    "Market odds are crowd beliefs, not forecasts; play money is down-weighted.":
        "市場賠率為群眾信念，非預測；玩錢市場權重已調低。",
    "[WARN] no prediction-market data (all sources unreachable, "
    "no cached snapshot)":
        "[WARN] 無預測市場資料（所有來源皆無法連線，且無快取快照）",
    # sat tab
    "date (YYYY-MM-DD):": "日期（YYYY-MM-DD）：",
    "Download latest truecolor": "下載最新真色影像",
    "Open with system viewer": "以系統看圖程式開啟",
    "(no image loaded)": "（尚未載入影像）",
    "Pillow not installed: GIBS JPEG tiles cannot be shown inline "
    "(Tk PhotoImage reads PNG/GIF). Download, then "
    "'Open with system viewer' — or pip install Pillow.":
        "未安裝 Pillow：GIBS JPEG 圖磚無法內嵌顯示"
        "（Tk PhotoImage 僅讀 PNG/GIF）。請先下載，再「以系統看圖程式開啟」"
        "——或 pip install Pillow。",
    # zones tab
    "name:": "名稱：",
    "end (YYYY-MM-DD):": "結束日（YYYY-MM-DD）：",
    "source:": "來源：",
    "Add": "新增",
    "Remove selected": "移除所選",
    "name                          end_date    status   source":
        "名稱                          結束日       狀態     來源",
    "ACTIVE": "生效中",
    "expired": "已過期",
    # settings tab
    "HTTP proxy:": "HTTP 代理：",
    "Save": "儲存",
    "(empty = env proxy / direct; a saved value wins over env; "
    "CLI --proxy always wins)":
        "（留空 = 使用環境變數代理/直連；已儲存值優先於環境變數；"
        "CLI --proxy 永遠最優）",
    "Theme:": "主題：",
    "Apply theme": "套用主題",
    "Language:": "語言：",
    "data dir: ": "資料目錄：",
    "Open data folder": "開啟資料目錄",
    "Settings persist to gui_settings.json inside the data dir.\n"
    "TSM_DATA_DIR env overrides the data dir location (highest priority).\n"
    "Theme (light/dark) applies instantly and persists across restarts.\n"
    "Linux needs python3-tk for this GUI; Windows/macOS official Python "
    "ships tkinter.\nPillow is optional (satellite inline display only).":
        "設定會儲存到資料目錄內的 gui_settings.json。\n"
        "TSM_DATA_DIR 環境變數可覆寫資料目錄位置（最高優先）。\n"
        "主題（light/dark）即時套用並跨重啟保存。\n"
        "Linux 需安裝 python3-tk；Windows/macOS 官方 Python 內建 tkinter。\n"
        "Pillow 為選用（僅衛星影像內嵌顯示用）。",
    # tree column headers (id → label)
    "class": "分類",
    "callsign": "呼號",
    "lat": "緯度",
    "lon": "經度",
    "vel_kts": "速度(節)",
    "reason": "判定依據",
    "flag": "警示",
    "segment": "段",
    "status": "狀態",
    "fault_date": "故障日",
    "est_repair": "預估修復",
    "description": "說明",
    "end_date": "結束日",
    "source": "來源",
    "name": "名稱",
    "official": "公務船",
    "naval": "艦",
    # cli / gui run() failures
    "[FAIL] tkinter not available — Linux: install python3-tk; "
    "Windows/macOS official Python includes it.":
        "[FAIL] 無法使用 tkinter——Linux 請安裝 python3-tk；"
        "Windows/macOS 官方 Python 已內建。",
    "cannot start GUI (no display?)": "無法啟動 GUI（無顯示器？）",
}

# ────────────────────────────────── state ──────────────────────────────────

_state: dict = {"lang": None}


def normalize_lang(value) -> str | None:
    """Map a raw locale/lang string to ZH_TW / ZH_CN, or None if not zh.
    Pure function. zh_TW/zh_HK/zh_MO/zh-Hant → zh-TW; zh_CN/zh_SG/zh → zh-CN;
    non-zh (en, C, ...) → None (caller decides the conservative fallback)."""
    if not isinstance(value, str):
        return None
    v = value.strip().lower().replace("_", "-")
    if not v or not v.startswith("zh"):
        return None
    if "hant" in v or any(k in v.replace("zh-", "").replace("zh", "")
                          for k in ("tw", "hk", "mo")):
        return ZH_TW
    if v.startswith("zh"):
        return ZH_CN
    return None


_UNSET = object()   # sentinel: "parameter not provided" (None is a valid value)


def resolve_lang(explicit=None, env=_UNSET, settings_lang=None,
                 locale_str=None) -> str:
    """Language priority: explicit > env (TSM_LANG) > GUI settings lang >
    locale probe. Probe failure → conservative zh-CN. Pure given locale_str;
    otherwise probes the system. env=_UNSET reads os.environ['TSM_LANG']."""
    if env is _UNSET:
        env = os.environ.get("TSM_LANG")
    for cand in (explicit, env, settings_lang):
        n = normalize_lang(cand)
        if n:
            return n
    probe = locale_str if locale_str is not None else detect_locale()
    return normalize_lang(probe) or ZH_CN


def detect_locale() -> str:
    """Best-effort system locale probe (patchable in tests)."""
    return _detect_locale_system()


def _detect_locale_system() -> str:
    """System locale string, or "" when nothing usable is found.
    Order: POSIX env → Windows registry (ctypes) → macOS defaults →
    Python locale module."""
    for key in ("LC_ALL", "LC_CTYPE", "LANG"):
        v = os.environ.get(key)
        if v and v not in ("C", "POSIX"):
            return v
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
                return buf.value
        except Exception:
            pass
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLocale"],
                                 capture_output=True, text=True, timeout=2)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip()
        except Exception:
            pass
    try:
        name = locale.getlocale()[0]
        if name:
            return name
    except Exception:
        pass
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            name = locale.getdefaultlocale()[0]  # deprecated but broadest
        if name:
            return name
    except Exception:
        pass
    return ""


def _settings_lang() -> str | None:
    """`lang` field from gui_settings.json (lazy import avoids a cycle)."""
    try:
        from tsm import gui  # noqa: circular-safe: only at call time
        lang = gui.load_settings().get("lang")
        return lang if isinstance(lang, str) else None
    except Exception:
        return None


def set_lang(lang) -> str | None:
    """Explicit override. None clears it (back to auto resolution)."""
    if lang is None:
        _state["lang"] = None
        return current()
    _state["lang"] = normalize_lang(lang) or ZH_CN
    return _state["lang"]


def current() -> str:
    """Active language, resolving lazily (env > settings > locale) once."""
    if _state["lang"] is None:
        _state["lang"] = resolve_lang(env=os.environ.get("TSM_LANG"),
                                      settings_lang=_settings_lang())
    return _state["lang"]


_WORD_KEYS: list[str] | None = None


def _word_keys() -> list[str]:
    global _WORD_KEYS
    if _WORD_KEYS is None:
        _WORD_KEYS = sorted(WORD_MAP, key=len, reverse=True)
    return _WORD_KEYS


def tr(s):
    """Translate a UI string to the current language. zh-CN → identity.
    Idempotent by construction (one-directional s→t tables)."""
    if not isinstance(s, str) or current() != ZH_TW:
        return s
    if s in EXACT:
        return EXACT[s]
    out = s
    for k in _word_keys():
        if k in out:
            out = out.replace(k, WORD_MAP[k])
    return "".join(S2T.get(ch, ch) for ch in out)
