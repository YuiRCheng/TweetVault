# -*- coding: utf-8 -*-
"""Shared path resolution: keeps everything portable and out of source control."""
import os
import shutil
import sys


def _app_base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _data_root():
    env = os.environ.get("TWEETVAULT_DATA")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    marker = os.path.join(BASE, "data_root.txt")
    if os.path.exists(marker):
        try:
            with open(marker, encoding="utf-8-sig") as f:
                v = f.read().strip()
            if v:
                return os.path.abspath(os.path.expanduser(v))
        except OSError:
            pass
    return os.path.join(BASE, "data")


BASE = os.environ.get("TWEETVAULT_HOME") or _app_base()

ROOT = _data_root()
OUT = os.path.join(ROOT, "downloads")
LIKE_DIR = "likes"
FOLLOW_DIR = "follows"
DB_PATH = os.path.join(ROOT, "tweetvault.db")
FOLLOWING_TXT = os.path.join(ROOT, "following.txt")
COOKIES = os.path.join(BASE, "cookies.txt")
ARCHIVE = os.path.join(BASE, "archive.sqlite3")
PROFILE = os.path.join(BASE, "browser-profile")
LOGDIR = os.path.join(BASE, "logs")
LOG = os.path.join(LOGDIR, "run.log")
BROWSER_LOG = os.path.join(LOGDIR, "browser.log")
STATUS_FILE = os.path.join(BASE, "status.json")
SETTINGS_FILE = os.path.join(BASE, "settings.json")
CFG_FILE = os.path.join(BASE, "gui-config.json")
CONFIG_LIKES = os.path.join(BASE, "config.json")
CONFIG_FOLLOW = os.path.join(BASE, "config_follow.json")
AVATAR_DIR = os.path.join(BASE, "avatars")
THUMB_DIR = os.path.join(BASE, "thumbs")


def resource_dir():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return base
    return os.path.dirname(os.path.abspath(__file__))


def find_ffmpeg():
    env = os.environ.get("FFMPEG")
    if env:
        return env
    for cand in (os.path.join(BASE, "ffmpeg", "bin", "ffmpeg.exe"),
                 os.path.join(BASE, "ffmpeg.exe")):
        if os.path.exists(cand):
            return cand
    return shutil.which("ffmpeg") or "ffmpeg"


def ensure_gallery_configs():
    """Create config.json / config_follow.json from the .example templates on first run."""
    tokens = {
        "@COOKIES@": COOKIES.replace("\\", "/"),
        "@ARCHIVE@": ARCHIVE.replace("\\", "/"),
        "@OUTPUT@": OUT.replace("\\", "/"),
    }
    for name, tpl, sub in (("config.json", "config.example.json", LIKE_DIR),
                           ("config_follow.json", "config_follow.example.json", FOLLOW_DIR)):
        dst = os.path.join(BASE, name)
        if os.path.exists(dst):
            continue
        src = os.path.join(resource_dir(), tpl)
        if not os.path.exists(src):
            src = os.path.join(BASE, tpl)
        if not os.path.exists(src):
            continue
        with open(src, encoding="utf-8") as f:
            text = f.read()
        text = text.replace("@DIR@", sub)
        for k, v in tokens.items():
            text = text.replace(k, v)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
