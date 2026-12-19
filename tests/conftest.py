# -*- coding: utf-8 -*-
"""Shared pytest fixtures for the tsm suite.

The i18n layer must never make existing tests locale-dependent: every test
runs with the language pinned to zh-CN (tr() = identity), regardless of the
developer's TSM_LANG env or system locale. tests/test_i18n.py overrides this
deliberately inside individual tests; the autouse teardown re-pins zh-CN.
"""

import pytest

from tsm import i18n


@pytest.fixture(autouse=True)
def _pin_zh_cn(monkeypatch):
    monkeypatch.delenv("TSM_LANG", raising=False)
    monkeypatch.setattr(i18n, "detect_locale", lambda: "zh-CN")
    i18n.set_lang("zh-CN")
    yield
    i18n.set_lang("zh-CN")
