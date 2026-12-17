# -*- coding: utf-8 -*-
"""Tiny bilingual helper: t(zh, en) picks the active UI language."""
import json
import locale
import os

from paths import CFG_FILE


def detect_lang():
    env = (os.environ.get("TWEETVAULT_LANG") or "").strip().lower()
    if env in ("zh", "cn", "zh-cn"):
        return "zh"
    if env.startswith("en"):
        return "en"
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            v = str(json.load(f).get("lang") or "").strip().lower()
        if v in ("zh", "en"):
            return v
    except Exception:
        pass
    try:
        loc = locale.getlocale()[0] or ""
    except Exception:
        loc = ""
    return "zh" if loc.lower().startswith(("zh", "chinese")) else "en"


LANG = detect_lang()


def set_lang(lang):
    global LANG
    LANG = "zh" if str(lang).lower().startswith(("zh", "cn")) else "en"
    return LANG


def t(zh, en):
    return zh if LANG == "zh" else en
