# -*- coding: utf-8 -*-
"""Tests for tsm.i18n — zero-dependency zh-TW conversion layer."""

import ast
import os
import sys
from pathlib import Path

import pytest

from tsm import i18n
from tsm.i18n import EXACT, S2T, WORD_MAP, normalize_lang, resolve_lang, tr


# ─────────────────────────── language resolution ───────────────────────────

def test_normalize_lang_variants():
    assert normalize_lang("zh_TW") == "zh-TW"
    assert normalize_lang("zh-TW") == "zh-TW"
    assert normalize_lang("zh_TW.UTF-8") == "zh-TW"
    assert normalize_lang("zh-HK") == "zh-TW"
    assert normalize_lang("zh_MO") == "zh-TW"
    assert normalize_lang("zh-Hant") == "zh-TW"
    assert normalize_lang("zh-Hant-TW") == "zh-TW"
    assert normalize_lang("zh_CN") == "zh-CN"
    assert normalize_lang("zh-SG") == "zh-CN"
    assert normalize_lang("zh") == "zh-CN"
    assert normalize_lang("zh-Hans") == "zh-CN"


def test_normalize_lang_non_chinese_is_none():
    assert normalize_lang("en_US.UTF-8") is None
    assert normalize_lang("C") is None
    assert normalize_lang("POSIX") is None
    assert normalize_lang("") is None
    assert normalize_lang(None) is None
    assert normalize_lang(123) is None


def test_resolve_priority_explicit_beats_everything():
    assert resolve_lang(explicit="zh-TW", env="zh-CN",
                        settings_lang="zh-CN", locale_str="zh_CN") == "zh-TW"
    assert resolve_lang(explicit="zh-CN", env="zh-TW",
                        settings_lang="zh-TW", locale_str="zh_TW") == "zh-CN"


def test_resolve_env_beats_settings_and_locale():
    assert resolve_lang(env="zh-TW", settings_lang="zh-CN",
                        locale_str="zh_CN") == "zh-TW"
    assert resolve_lang(env="zh-CN", settings_lang="zh-TW",
                        locale_str="zh_TW") == "zh-CN"


def test_resolve_settings_beats_locale():
    assert resolve_lang(settings_lang="zh-TW", locale_str="zh_CN") == "zh-TW"
    assert resolve_lang(settings_lang="zh-CN", locale_str="zh_TW") == "zh-CN"


def test_resolve_locale_probe_and_conservative_fallback():
    assert resolve_lang(locale_str="zh_TW.UTF-8") == "zh-TW"
    assert resolve_lang(locale_str="zh_CN") == "zh-CN"
    assert resolve_lang(locale_str="en_US.UTF-8") == "zh-CN"   # conservative
    assert resolve_lang(locale_str="") == "zh-CN"
    assert resolve_lang(locale_str=None) == "zh-CN"  # probe failure → zh-CN


def test_tsm_lang_env_override(monkeypatch):
    monkeypatch.setenv("TSM_LANG", "zh-TW")
    i18n.set_lang(None)  # clear explicit → env wins
    assert i18n.current() == "zh-TW"
    assert tr("数据") == "資料"
    monkeypatch.setenv("TSM_LANG", "zh-CN")
    i18n.set_lang(None)
    assert i18n.current() == "zh-CN"
    assert tr("数据") == "数据"


def test_settings_lang_field_used_when_no_env(monkeypatch, tmp_path):
    monkeypatch.delenv("TSM_LANG", raising=False)
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path))
    from tsm import gui
    gui.save_settings({"lang": "zh-TW"}, path=tmp_path / "gui_settings.json")
    i18n.set_lang(None)
    assert i18n.current() == "zh-TW"
    i18n.set_lang("zh-CN")


def test_set_lang_normalizes_and_conservative():
    assert i18n.set_lang("zh_TW") == "zh-TW"
    assert i18n.current() == "zh-TW"
    assert i18n.set_lang("garbage") == "zh-CN"
    i18n.set_lang("zh-CN")


# ─────────────────────────── system locale probe ───────────────────────────

def test_detect_locale_reads_posix_env(monkeypatch):
    for k in ("LC_ALL", "LC_CTYPE", "LANG"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LANG", "zh_TW.UTF-8")
    assert i18n._detect_locale_system() == "zh_TW.UTF-8"
    monkeypatch.delenv("LANG")
    monkeypatch.setenv("LC_ALL", "zh_CN.utf8")
    assert i18n._detect_locale_system() == "zh_CN.utf8"


def test_detect_locale_ignores_c_posix(monkeypatch):
    # pin platform so win32-registry / darwin-defaults branches don't fire
    monkeypatch.setattr(i18n.sys, "platform", "linux")
    for k in ("LC_ALL", "LC_CTYPE", "LANG"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LANG", "C")
    monkeypatch.setattr(i18n.locale, "getlocale", lambda: (None, None))
    monkeypatch.setattr(i18n.locale, "getdefaultlocale", lambda: (None, None))
    assert i18n._detect_locale_system() == ""


def test_detect_locale_falls_back_to_locale_module(monkeypatch):
    monkeypatch.setattr(i18n.sys, "platform", "linux")
    for k in ("LC_ALL", "LC_CTYPE", "LANG"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(i18n.locale, "getlocale",
                        lambda: ("zh_TW", "UTF-8"))
    assert i18n._detect_locale_system() == "zh_TW"


# ─────────────────────────── word level beats char level ───────────────────────────

@pytest.mark.parametrize("src,want", [
    ("信息", "資訊"),          # char-level would give 資訊 too, but via word
    ("网络", "網路"),          # char-level would give 網絡 — Taiwan says 網路
    ("视频", "影片"),          # char-level would give 視頻
    ("软件", "軟體"),
    ("智能", "智慧"),          # char-level would give 智能
    ("数据", "資料"),          # char-level would give 數據
    ("數據", "資料"),
    ("服务器", "伺服器"),      # char-level would give 服務器
    ("默认", "預設"),          # char-level would give 默認
    ("点击", "點擊"),
    ("支持", "支援"),          # char-level would give 支持
    ("界面", "介面"),          # char-level would give 界面
    ("程序", "程式"),          # char-level would give 程序
    ("优化", "最佳化"),        # char-level would give 優化
    ("退出", "結束"),
    ("刷新", "重新整理"),      # char-level would give 刷新
    ("日志", "日誌"),
    ("记录", "紀錄"),          # char-level would give 記錄; Taiwan noun = 紀錄
    ("低置信", "低信心"),
])
def test_word_level_corrections(src, want):
    i18n.set_lang("zh-TW")
    assert tr(src) == want


def test_word_level_beats_char_level_in_sentence():
    i18n.set_lang("zh-TW")
    assert tr("网络数据") == "網路資料"      # not 網絡數據
    assert tr("服务器记录") == "伺服器紀錄"  # not 服務器記錄


# ─────────────────────────── character level / spot checks ───────────────────────────

@pytest.mark.parametrize("src,want", [
    ("启发式", "啟發式"),
    ("极", "極"),
    ("风", "風"),
    ("湾", "灣"),
    ("军", "軍"),
    ("机", "機"),
    ("缆", "纜"),
    ("马祖", "馬祖"),
    ("国防部", "國防部"),
    ("海峡中线", "海峽中線"),
    ("解放军", "解放軍"),
    ("演习", "演習"),
    ("灰区指数", "灰區指數"),
    ("简报", "簡報"),
    ("卫星", "衛星"),
    ("东海", "東海"),
    ("时间", "時間"),
])
def test_char_level_spot_checks(src, want):
    i18n.set_lang("zh-TW")
    assert tr(src) == want


def test_proper_nouns_never_prc_style():
    i18n.set_lang("zh-TW")
    assert "國防部" in tr("国防部官方日报")
    assert "海峽中線" in tr("逾越海峡中线")
    assert "解放軍" in tr("解放军演习")


# ─────────────────────────── idempotency ───────────────────────────

def test_tr_is_idempotent_on_traditional_text():
    i18n.set_lang("zh-TW")
    samples = [
        "啟發式合成指標，非情報產品。",
        "國防部官方每日共機動態統計",
        "數位發展部 海纜障礙狀況",
        "台海動態監測",
        "網路資料伺服器",
        "臺馬二號海纜",
        "GZEI 是啟發式合成指標，非情報產品。",
    ]
    for s in samples:
        assert tr(s) == s, s
        assert tr(tr(s)) == tr(s), s


def test_tr_idempotent_double_application():
    i18n.set_lang("zh-TW")
    for s in ("网络数据记录", "GZEI 是启发式合成指标，非情报产品。",
              "极高风险", "马祖海缆"):
        once = tr(s)
        assert tr(once) == once


def test_tr_identity_under_zh_cn():
    i18n.set_lang("zh-CN")
    assert tr("网络数据") == "网络数据"
    assert tr("极高") == "极高"
    assert tr("Overview") == "Overview"


def test_tr_non_string_passthrough():
    i18n.set_lang("zh-TW")
    assert tr(None) is None
    assert tr(42) == 42


# ─────────────────────────── table safety (idempotency by construction) ───────────────────────────

def test_s2t_values_are_never_keys():
    for k, v in S2T.items():
        assert v not in S2T, f"S2T['{k}'] → '{v}' is itself a key"


def test_word_map_values_stable_under_tr():
    i18n.set_lang("zh-TW")
    for k, v in WORD_MAP.items():
        assert tr(v) == v, f"WORD_MAP['{k}'] → '{v}' is not tr-stable"


def test_exact_values_stable_under_tr():
    i18n.set_lang("zh-TW")
    for k, v in EXACT.items():
        assert tr(v) == v, f"EXACT value not stable: {v!r}"


def test_exact_values_are_traditional():
    """EXACT values must not contain characters that S2T would convert."""
    for v in EXACT.values():
        bad = [ch for ch in v if ch in S2T]
        assert not bad, f"EXACT value {v!r} contains simplified {bad}"


# ─────────────────────────── corpus completeness ───────────────────────────

def _corpus_strings():
    """Every string constant in the tsm package (docstrings included)."""
    out = []
    pkg = Path(__file__).resolve().parent.parent / "tsm"
    for p in sorted(pkg.glob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                out.append(node.value)
    return out


def test_corpus_strings_convert_without_error():
    i18n.set_lang("zh-TW")
    for s in _corpus_strings():
        out = tr(s)
        assert isinstance(out, str)


def test_corpus_chinese_chars_are_convertible_or_traditional():
    """Every CJK char in the corpus must either be in S2T or already be a
    valid traditional char (i.e. not left as a known simplified-only form).
    We pin the known simplified forms that must be mapped."""
    i18n.set_lang("zh-TW")
    known_simplified = set("产况动务区发启场峡报数条极标简缆马网络视频软体据认点击优记录军国习时华号闸东线进达统湾风卫")
    for s in _corpus_strings():
        for ch in s:
            if "\u3400" <= ch <= "\u9fff":
                assert ch in S2T or ch not in known_simplified, \
                    f"unmapped simplified char {ch!r} in {s[:40]!r}"


def test_acceptance_spot_check_table():
    """The spot-check table required by the task brief."""
    i18n.set_lang("zh-TW")
    assert tr("启发式") == "啟發式"
    assert tr("极") == "極"
    assert tr("风") == "風"
    assert tr("湾") == "灣"
    assert tr("记录") == "紀錄"
    assert tr("数据") == "資料"
    assert tr("军") == "軍"
    assert tr("机") == "機"
    assert tr("缆") == "纜"
    assert tr("马祖") == "馬祖"


# ─────────────────────────── GZEI level names ───────────────────────────

def test_gzei_levels_translate():
    i18n.set_lang("zh-TW")
    from tsm import index_ as idx
    assert tr(idx.level_of(90.0)) == "極高"
    assert tr(idx.level_of(10.0)) == "低"
    assert tr(idx.level_of(60.0)) == "中"
    i18n.set_lang("zh-CN")
    assert tr(idx.level_of(90.0)) == "极高"


def test_index_render_translates_level_and_disclaimer():
    i18n.set_lang("zh-TW")
    from tsm import index_ as idx
    out = idx.compute({"air_norm": 1.0, "crossed_norm": 1.0,
                       "naval_notam_norm": 1.0, "sea_state_invasion_favor": 1.0,
                       "month_factor": 1.0, "zones_present": True})
    text = idx.render(out, [])
    assert "極高" in text
    assert "啟發式合成指標，非情報產品" in text
    i18n.set_lang("zh-CN")


# ─────────────────────────── GUI integration points ───────────────────────────

def test_gui_settings_lang_persisted_by_dropdown(tmp_path, monkeypatch):
    """Language dropdown mechanism: settings lang field round-trips."""
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path))
    from tsm import gui
    gui.save_settings({"lang": "zh-TW"}, path=tmp_path / "gui_settings.json")
    assert gui.load_settings()["lang"] == "zh-TW"


def test_air_error_message_translated():
    i18n.set_lang("zh-TW")
    from tsm import gui
    msg = gui.air_error_message(RuntimeError("boom"))
    assert "網路層故障" in msg
    assert "7897" in msg
    assert "國防部" in msg
    i18n.set_lang("zh-CN")


def test_overview_lines_translated():
    i18n.set_lang("zh-TW")
    from tsm import gui
    lines = gui.overview_lines(None)
    assert any("尚無簡報快照" in l for l in lines)
    i18n.set_lang("zh-CN")
    lines = gui.overview_lines(None)
    assert any("no report snapshot" in l for l in lines)


# ─────────────────────────── widget smoke (display-gated) ───────────────────────────

def _make_root():
    if not getattr(__import__("tsm.gui", fromlist=["TK_OK"]), "TK_OK", False):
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


def test_gui_language_dropdown_persists(tk_root, tmp_path, monkeypatch):
    monkeypatch.setenv("TSM_DATA_DIR", str(tmp_path))
    from tsm import gui
    g = gui.TsmGui(tk_root, proxy=None)
    g.var_lang.set("zh-TW")
    g.on_lang_change()
    assert gui.load_settings()["lang"] == "zh-TW"
    assert "語言已儲存" in g.status.cget("text")
    g.var_lang.set("zh-CN")
    g.on_lang_change()
    assert gui.load_settings()["lang"] == "zh-CN"
