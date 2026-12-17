#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TweetVault - X (Twitter) video downloader & local library (GUI).

Bilingual EN/ZH, auto/light/dark themes, DPI aware, vector icons.
Lists are virtualized with ttk.Treeview; avatars and thumbnails load asynchronously.
"""
import ctypes
import io
import json
import os
import pathlib
import queue
import sqlite3
import subprocess
import sys
import threading
import datetime
import urllib.request
import webbrowser
import tkinter as tk
import tkinter.font as tkfont
from tkinter import scrolledtext, messagebox, ttk

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

try:
    from PIL import Image, ImageDraw, ImageTk, ImageOps
except Exception:
    Image = None
    ImageDraw = None
    ImageTk = None
    ImageOps = None

import i18n
from i18n import set_lang, t as tr
from paths import (AVATAR_DIR, BASE, CFG_FILE, DB_PATH as DB, LOG, OUT, ROOT,
                   SETTINGS_FILE, THUMB_DIR, find_ffmpeg, resource_dir)

APP_NAME = "TweetVault"
RUN = os.path.join(BASE, "run.py")
BROWSER_LOGIN = os.path.join(BASE, "browser_cookies.py")


def media_labels():
    return {
        "all": tr("全部（视频+图片）", "All (video + images)"),
        "video": tr("仅视频", "Videos only"),
        "image": tr("仅图片", "Images only"),
    }


def media_label(mode):
    return media_labels().get(mode, media_labels()["all"])


def load_media_mode():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            m = str(json.load(f).get("media") or "all").lower()
        if m in ("all", "video", "image"):
            return m
    except Exception:
        pass
    return "all"


def save_media_mode(mode):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump({"media": mode}, f, ensure_ascii=False)
    except Exception:
        pass
FFMPEG = find_ffmpeg()
PYTHON = sys.executable

FONT = "Microsoft YaHei UI"
MONO = "Consolas"
SMOKE_MODE = "--smoke-test" in sys.argv or "--smoke-task" in sys.argv

IS_DARK = False
BG = "#f5f7fa"
CARD = "#ffffff"
BG_SUBTLE = "#f8fafc"
BG_HOVER = "#f1f5f9"
BG_SELECTED = "#eef2ff"
LINE = "#e2e8f0"
LINE_STRONG = "#cbd5e1"
T1 = "#0f172a"
T2 = "#475569"
T3 = "#94a3b8"
ACCENT = "#4f46e5"
ACCENT_DK = "#4338ca"
ACCENT_SOFT = "#eef2ff"
ACCENT_LIGHT = "#4f46e5"
SUCCESS_BG = "#dcfce7"
SUCCESS_FG = "#15803d"
DANGER = "#b91c1c"
DANGER_SOFT = "#fee2e2"
HEART = "#e11d48"
PURPLE = "#7c3aed"
ORANGE = "#d97706"
GREEN = "#16a34a"


ICON_DIR = os.path.join(resource_dir(), "icons")


def detect_system_dark():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(val) == 0
    except Exception:
        return False


def set_theme(dark):
    global IS_DARK, BG, CARD, BG_SUBTLE, BG_HOVER, BG_SELECTED, LINE, LINE_STRONG
    global T1, T2, T3, ACCENT, ACCENT_DK, ACCENT_SOFT, ACCENT_LIGHT
    global SUCCESS_BG, SUCCESS_FG, DANGER, DANGER_SOFT, HEART, PURPLE, ORANGE, GREEN
    IS_DARK = bool(dark)
    if IS_DARK:
        BG, CARD, BG_SUBTLE, BG_HOVER, BG_SELECTED = "#0f172a", "#1e293b", "#263347", "#334155", "#312e81"
        LINE, LINE_STRONG = "#334155", "#475569"
        T1, T2, T3 = "#f8fafc", "#cbd5e1", "#94a3b8"
        ACCENT, ACCENT_DK, ACCENT_SOFT, ACCENT_LIGHT = "#6366f1", "#4f46e5", "#312e81", "#a5b4fc"
        SUCCESS_BG, SUCCESS_FG, DANGER, DANGER_SOFT = "#14532d", "#86efac", "#fca5a5", "#7f1d1d"
        HEART, PURPLE, ORANGE, GREEN = "#fb7185", "#a78bfa", "#fbbf24", "#86efac"
    else:
        BG, CARD, BG_SUBTLE, BG_HOVER, BG_SELECTED = "#f5f7fa", "#ffffff", "#f8fafc", "#f1f5f9", "#eef2ff"
        LINE, LINE_STRONG = "#e2e8f0", "#cbd5e1"
        T1, T2, T3 = "#0f172a", "#475569", "#94a3b8"
        ACCENT, ACCENT_DK, ACCENT_SOFT, ACCENT_LIGHT = "#4f46e5", "#4338ca", "#eef2ff", "#4f46e5"
        SUCCESS_BG, SUCCESS_FG, DANGER, DANGER_SOFT = "#dcfce7", "#15803d", "#b91c1c", "#fee2e2"
        HEART, PURPLE, ORANGE, GREEN = "#e11d48", "#7c3aed", "#d97706", "#16a34a"


def apply_window_frame(win):
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        pref = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        dark = ctypes.c_int(1 if IS_DARK else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass


def load_cfg():
    try:
        with open(CFG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def save_cfg(cfg):
    try:
        with open(CFG_FILE, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=1)
    except Exception:
        pass


def fmt_num(n):
    try:
        n = int(n)
    except Exception:
        return "—"
    if i18n.LANG == "zh":
        if n >= 100000000:
            return f"{n / 100000000:.1f}亿"
        if n >= 10000:
            return f"{n / 10000:.1f}万"
        return str(n)
    if n >= 1000000000:
        return f"{n / 1000000000:.1f}B"
    if n >= 1000000:
        return f"{n / 1000000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.1f}K"
    return str(n)


def short_time(s):
    if not s:
        return "—"
    s = str(s)
    return s[5:16] if len(s) >= 16 else s


def read_stats(walk=True):
    try:
        con = sqlite3.connect(DB, timeout=5)
        like_n = con.execute("SELECT COUNT(*) FROM videos WHERE kind='like'").fetchone()[0]
        follow_n = con.execute("SELECT COUNT(*) FROM videos WHERE kind='follow'").fetchone()[0]
        latest = con.execute("SELECT MAX(tweet_date) FROM videos").fetchone()[0] or "—"
        f_total = con.execute("SELECT COUNT(*) FROM following").fetchone()[0]
        f_enabled = con.execute("SELECT COUNT(*) FROM following WHERE enabled=1").fetchone()[0]
        f_checked = con.execute(
            "SELECT COUNT(*) FROM following WHERE enabled=1 AND last_checked IS NOT NULL").fetchone()[0]
        f_pending = con.execute(
            "SELECT COUNT(*) FROM following WHERE enabled=1 AND last_checked IS NULL").fetchone()[0]
        con.close()
        size = 0.0
        if walk and os.path.isdir(OUT):
            total = 0
            for r, _d, fs in os.walk(OUT):
                for f in fs:
                    if f.lower().endswith(".mp4"):
                        try:
                            total += os.path.getsize(os.path.join(r, f))
                        except OSError:
                            pass
            size = total / 1024 ** 3
        return {
            "total": like_n + follow_n, "like": like_n, "follow": follow_n,
            "latest": latest, "f_total": f_total, "f_enabled": f_enabled,
            "f_checked": f_checked, "f_pending": f_pending, "size_gb": size,
        }
    except Exception:
        return None


def load_following():
    try:
        con = sqlite3.connect(DB, timeout=5)
        rows = con.execute(
            "SELECT handle, user_id, name, followers, media_count, last_checked, enabled, avatar_url, description "
            "FROM following ORDER BY enabled DESC, handle COLLATE NOCASE").fetchall()
        con.close()
        return [{
            "handle": r[0], "user_id": r[1] or "", "name": r[2] or r[0],
            "followers": r[3], "media_count": r[4], "last_checked": r[5],
            "enabled": 1 if r[6] is None else int(r[6]),
            "avatar_url": r[7] or "", "description": r[8] or "",
        } for r in rows]
    except Exception:
        return []


def load_liked_authors():
    try:
        con = sqlite3.connect(DB, timeout=5)
        rows = con.execute("""
            SELECT author_handle, MAX(author_name), MAX(author_id), MAX(author_avatar),
                   COUNT(*), MAX(tweet_date)
            FROM videos WHERE kind='like' GROUP BY author_handle
            ORDER BY COUNT(*) DESC, author_handle COLLATE NOCASE
        """).fetchall()
        con.close()
        return [{
            "handle": r[0] or "", "name": r[1] or r[0] or "", "user_id": r[2] or "",
            "avatar_url": r[3] or "", "count": r[4], "latest": r[5] or "",
        } for r in rows]
    except Exception:
        return []


def load_videos(kind, handle):
    try:
        con = sqlite3.connect(DB, timeout=5)
        rows = con.execute("""
            SELECT tweet_id, media_num, tweet_text, tweet_date, video_path, tweet_url
            FROM videos WHERE kind=? AND author_handle=? ORDER BY tweet_date DESC
        """, (kind, handle)).fetchall()
        con.close()
        return rows
    except Exception:
        return []


def follow_video_counts():
    try:
        con = sqlite3.connect(DB, timeout=5)
        rows = con.execute(
            "SELECT author_handle, COUNT(*) FROM videos WHERE kind='follow' GROUP BY author_handle"
        ).fetchall()
        con.close()
        return {r[0]: r[1] for r in rows}
    except Exception:
        return {}


def load_liked_videos():
    try:
        con = sqlite3.connect(DB, timeout=5)
        rows = con.execute("""
            SELECT tweet_id, media_num, author_handle, author_name, tweet_text,
                   tweet_date, video_path, tweet_url
            FROM videos WHERE kind='like' ORDER BY tweet_date DESC
        """).fetchall()
        con.close()
        return rows
    except Exception:
        return []


def load_all_videos():
    try:
        con = sqlite3.connect(DB, timeout=5)
        rows = con.execute("""
            SELECT tweet_id, media_num, kind, author_handle, author_name,
                   tweet_text, tweet_date, video_path
            FROM videos ORDER BY tweet_date DESC
        """).fetchall()
        con.close()
        return rows
    except Exception:
        return []


def set_follow_enabled(handle, enabled):
    try:
        con = sqlite3.connect(DB, timeout=5)
        con.execute("UPDATE following SET enabled=? WHERE handle=?", (1 if enabled else 0, handle))
        con.commit()
        con.close()
        return True
    except Exception:
        return False


# ---------------- 矢量小组件 ----------------
def draw_pill_rect(canvas, x1, y1, x2, y2, fill, outline=None):
    h = y2 - y1
    r = h / 2.0
    out = outline if outline else fill
    canvas.create_oval(x1, y1, x1 + h, y2, fill=fill, outline=out)
    canvas.create_oval(x2 - h, y1, x2, y2, fill=fill, outline=out)
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=fill)


class Pill(tk.Canvas):
    def __init__(self, master, text="", fill=None, fg=None, bg=None, scale=1.0):
        self.scale = scale
        self.h = int(round(26 * scale))
        super().__init__(master, bg=bg or CARD, highlightthickness=0, bd=0, height=self.h)
        self.text = text
        self.fill = fill or ACCENT_SOFT
        self.fg = fg or (T1 if IS_DARK else ACCENT_DK)
        self._font = tkfont.Font(family=FONT, size=9, weight="bold")
        self.set(text, self.fill, self.fg)

    def set(self, text, fill=None, fg=None):
        if fill is not None:
            self.fill = fill
        if fg is not None:
            self.fg = fg
        self.text = text
        self.delete("all")
        if not text:
            self.configure(width=1, height=self.h)
            return
        w = self._font.measure(text) + int(round(24 * self.scale))
        self.configure(width=w, height=self.h)
        draw_pill_rect(self, 0, 0, w, self.h, fill=self.fill)
        self.create_text(w / 2, self.h / 2, text=text, fill=self.fg, font=self._font)


class VectorGlyph(tk.Canvas):
    def __init__(self, master, kind, size=28, scale=1.0, bg=None, fg=None,
                 badge=False, badge_bg=None):
        self.px = int(round(size * scale))
        super().__init__(master, width=self.px, height=self.px, bg=bg or CARD,
                         highlightthickness=0, bd=0)
        self.kind = kind
        self.fg = fg or ACCENT
        self.badge = badge
        self.badge_bg = badge_bg or ACCENT_SOFT
        self._draw()

    def _draw(self):
        self.delete("all")
        s = self.px
        if self.badge:
            self.create_oval(1, 1, s - 1, s - 1, fill=self.badge_bg, outline="")
        if self.kind == "app":
            r = s * 0.22
            self.create_rectangle(r, 0, s - r, s, fill=self.fg, outline="")
            self.create_rectangle(0, r, s, s - r, fill=self.fg, outline="")
            self.create_oval(0, 0, r * 2, r * 2, fill=self.fg, outline="")
            self.create_oval(s - r * 2, 0, s, r * 2, fill=self.fg, outline="")
            self.create_oval(0, s - r * 2, r * 2, s, fill=self.fg, outline="")
            self.create_oval(s - r * 2, s - r * 2, s, s, fill=self.fg, outline="")
            lw = max(2, s * 0.07)
            self.create_rectangle(s * 0.26, s * 0.33, s * 0.74, s * 0.67, outline="white", width=lw)
            self.create_polygon(s * 0.43, s * 0.41, s * 0.43, s * 0.59, s * 0.60, s * 0.50,
                                fill="white", outline="white")
            return
        fg = self.fg
        p = s * 0.26 if self.badge else s * 0.10
        q = s - p
        cw = q - p
        lw = max(2, s * 0.10)
        X = lambda v: p + cw * v
        Y = lambda v: p + cw * v
        bgc = self.badge_bg if self.badge else CARD
        if self.kind == "heart":
            self.create_oval(X(0.02), Y(0.06), X(0.52), Y(0.56), fill=fg, outline=fg)
            self.create_oval(X(0.48), Y(0.06), X(0.98), Y(0.56), fill=fg, outline=fg)
            self.create_polygon(X(0.05), Y(0.42), X(0.95), Y(0.42), X(0.50), Y(0.96), fill=fg, outline=fg)
        elif self.kind == "users":
            self.create_oval(X(0.10), Y(0.06), X(0.42), Y(0.38), fill=fg, outline=fg)
            self.create_oval(X(0.58), Y(0.10), X(0.86), Y(0.38), fill=fg, outline=fg)
            self.create_arc(X(-0.04), Y(0.38), X(0.52), Y(1.04), start=0, extent=180,
                            style="chord", fill=fg, outline=fg)
            self.create_arc(X(0.46), Y(0.42), X(1.04), Y(1.08), start=0, extent=180,
                            style="chord", fill=fg, outline=fg)
        elif self.kind == "film":
            self.create_rectangle(X(0.0), Y(0.12), X(1.0), Y(0.88), fill=fg, outline=fg)
            self.create_polygon(X(0.36), Y(0.30), X(0.36), Y(0.70), X(0.72), Y(0.50), fill=bgc, outline="")
        elif self.kind == "check":
            self.create_oval(X(0.02), Y(0.02), X(0.98), Y(0.98), outline=fg, width=lw)
            self.create_line(X(0.24), Y(0.52), X(0.44), Y(0.72), X(0.78), Y(0.30),
                             fill=fg, width=lw, capstyle="round", joinstyle="round")
        elif self.kind == "clock":
            self.create_oval(X(0.02), Y(0.02), X(0.98), Y(0.98), outline=fg, width=lw)
            self.create_line(X(0.50), Y(0.20), X(0.50), Y(0.52), X(0.74), Y(0.66),
                             fill=fg, width=lw, capstyle="round", joinstyle="round")
        elif self.kind == "bolt":
            self.create_polygon(X(0.58), Y(0.0), X(0.10), Y(0.56), X(0.42), Y(0.56),
                                X(0.34), Y(1.0), X(0.86), Y(0.40), X(0.52), Y(0.40), fill=fg, outline=fg)
        elif self.kind == "globe":
            self.create_oval(X(0.02), Y(0.02), X(0.98), Y(0.98), outline=fg, width=lw)
            self.create_line(X(0.02), Y(0.5), X(0.98), Y(0.5), fill=fg, width=lw)
            self.create_oval(X(0.30), Y(0.02), X(0.70), Y(0.98), outline=fg, width=lw)
        elif self.kind == "list":
            for v in (0.14, 0.50, 0.86):
                self.create_line(X(0.06), Y(v), X(0.94), Y(v), fill=fg, width=lw, capstyle="round")
        elif self.kind == "rewind":
            self.create_polygon(X(0.50), Y(0.16), X(0.50), Y(0.84), X(0.04), Y(0.5), fill=fg, outline=fg)
            self.create_polygon(X(0.96), Y(0.16), X(0.96), Y(0.84), X(0.50), Y(0.5), fill=fg, outline=fg)
        elif self.kind == "key":
            self.create_oval(X(0.0), Y(0.26), X(0.46), Y(0.72), outline=fg, width=lw)
            self.create_line(X(0.40), Y(0.50), X(0.96), Y(0.50), fill=fg, width=lw)
            self.create_line(X(0.72), Y(0.50), X(0.72), Y(0.74), fill=fg, width=lw)
            self.create_line(X(0.90), Y(0.50), X(0.90), Y(0.68), fill=fg, width=lw)
        elif self.kind == "folder":
            self.create_polygon(X(0.02), Y(0.16), X(0.38), Y(0.16), X(0.52), Y(0.32),
                                X(0.98), Y(0.32), X(0.98), Y(0.88), X(0.02), Y(0.88), fill=fg, outline=fg)
        elif self.kind == "db":
            self.create_oval(X(0.10), Y(0.02), X(0.90), Y(0.30), fill=fg, outline=fg)
            self.create_rectangle(X(0.10), Y(0.16), X(0.90), Y(0.84), fill=fg, outline=fg)
            self.create_oval(X(0.10), Y(0.68), X(0.90), Y(0.98), fill=fg, outline=fg)
            self.create_arc(X(0.20), Y(0.32), X(0.80), Y(0.62), start=0, extent=180,
                            style="arc", outline=bgc, width=max(2, lw * 0.6))
        elif self.kind == "refresh":
            self.create_arc(X(0.06), Y(0.06), X(0.94), Y(0.94), start=40, extent=280, style="arc",
                            outline=fg, width=lw)
            self.create_polygon(X(0.62), Y(-0.04), X(1.0), Y(0.34), X(0.56), Y(0.46), fill=fg, outline=fg)


class FlatButton(tk.Button):
    def __init__(self, master, text, command, primary=False, scale=1.0, small=False):
        self._primary = primary
        if primary:
            kw = dict(bg=ACCENT, fg="white", activebackground=ACCENT_DK,
                      activeforeground="white", bd=0,
                      padx=int(round((15 if not small else 10) * scale)),
                      pady=int(round((8 if not small else 5) * scale)))
        else:
            kw = dict(bg=CARD, fg=T1, activebackground=BG_HOVER, activeforeground=T1,
                      bd=0, padx=int(round((12 if not small else 8) * scale)),
                      pady=int(round((6 if not small else 3) * scale)),
                      highlightbackground=LINE_STRONG, highlightthickness=1)
        super().__init__(master, text=text, font=(FONT, 9 if not small else 8),
                         cursor="hand2", command=command, relief="flat", **kw)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)

    def _enter(self, _):
        if str(self["state"]) == "disabled":
            return
        self.configure(bg=ACCENT_DK if self._primary else BG_HOVER)

    def _leave(self, _):
        if str(self["state"]) == "disabled":
            return
        self.configure(bg=ACCENT if self._primary else CARD)

    def set_disabled(self, disabled):
        if disabled:
            self.configure(state="disabled",
                           bg=BG_HOVER if not self._primary else ACCENT_SOFT,
                           fg=T3 if not self._primary else T2, cursor="arrow")
        else:
            self.configure(state="normal", bg=ACCENT if self._primary else CARD,
                           fg="white" if self._primary else T1, cursor="hand2")


class ProgressBar(tk.Canvas):
    def __init__(self, master, scale=1.0, bg=CARD, height=12):
        self._h = int(round(height * scale))
        super().__init__(master, height=self._h, bg=bg, highlightthickness=0, bd=0)
        self._value = 0.0
        self._indet = False
        self._phase = 0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, value, indeterminate=False):
        self._value = max(0.0, min(1.0, float(value or 0)))
        self._indet = bool(indeterminate)
        self._draw()

    def animate(self, phase):
        self._phase = phase
        if self._indet:
            self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w <= 4:
            w = 300
        h = self._h
        draw_pill_rect(self, 0, 0, w, h, fill=BG_HOVER if not IS_DARK else LINE)
        if self._indet:
            seg = w * 0.28
            span = w + seg
            off = (self._phase % 100) / 100.0 * span - seg
            x1 = max(0, off)
            x2 = min(w, off + seg)
            if x2 - x1 > 4:
                self.create_rectangle(x1 + 1, 2, max(x1 + 3, x2 - 1), h - 2,
                                      fill=ACCENT, outline="")
        elif self._value > 0:
            x2 = min(w, max(float(h), w * self._value))
            draw_pill_rect(self, 0, 0, x2, h, fill=ACCENT)


class PlayerWindow(tk.Toplevel):
    """内置播放器（python-vlc / libvlc 嵌入 Tk 窗口）。"""

    def __init__(self, app, vlc_mod, instance, path, title=None):
        super().__init__(app)
        self.app = app
        self.vlc = vlc_mod
        self.instance = instance
        self.player = instance.media_player_new()
        self._seeking = False
        self._closed = False
        self._fullscreen = False
        self.title(tr("内置播放器", "Built-in Player") + " · " + APP_NAME)
        self.configure(bg=CARD)
        w, h = app.S(900), app.S(640)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - 24)}")
        self.minsize(app.S(640), app.S(420))

        self.video_frame = tk.Frame(self, bg="#000000")
        self.video_frame.pack(fill="both", expand=True)
        ctrl = tk.Frame(self, bg=CARD)
        ctrl.pack(fill="x")
        r1 = tk.Frame(ctrl, bg=CARD)
        r1.pack(fill="x", padx=app.S(10), pady=(app.S(6), app.S(2)))
        self.btn_play = FlatButton(r1, tr("⏸ 暂停", "⏸ Pause"), self.toggle_play, scale=app.scale, small=True)
        self.btn_play.pack(side="left")
        FlatButton(r1, tr("⏹ 停止", "⏹ Stop"), self.stop, scale=app.scale, small=True).pack(
            side="left", padx=(app.S(4), 0))
        FlatButton(r1, tr("⛶ 全屏", "⛶ Fullscreen"), self.toggle_fullscreen, scale=app.scale, small=True).pack(side="right")
        self.lbl_time = tk.Label(r1, text="00:00 / 00:00", bg=CARD, fg=T2, font=(FONT, 8))
        self.lbl_time.pack(side="left", padx=(app.S(10), 0))
        self.lbl_title = tk.Label(r1, text="", bg=CARD, fg=T3, font=(FONT, 8), anchor="e")
        self.lbl_title.pack(side="right", padx=(0, app.S(10)))

        self.seek = tk.Scale(ctrl, from_=0, to=1000, orient="horizontal", showvalue=0,
                             bg=CARD, troughcolor=LINE_STRONG, highlightthickness=0, bd=0,
                             sliderrelief="flat", activebackground=ACCENT, width=app.S(9))
        self.seek.pack(fill="x", padx=app.S(10), pady=(0, app.S(2)))
        self.seek.bind("<ButtonPress-1>", self._seek_press)
        self.seek.bind("<ButtonRelease-1>", self._seek_release)

        r3 = tk.Frame(ctrl, bg=CARD)
        r3.pack(fill="x", padx=app.S(10), pady=(0, app.S(6)))
        tk.Label(r3, text=tr("🔊 音量", "🔊 Volume"), bg=CARD, fg=T2, font=(FONT, 8)).pack(side="left")
        self.vol = tk.Scale(r3, from_=0, to=100, orient="horizontal", showvalue=0,
                            bg=CARD, troughcolor=LINE_STRONG, highlightthickness=0, bd=0,
                            sliderrelief="flat", activebackground=ACCENT, width=app.S(8),
                            length=app.S(140), command=self._set_vol)
        self.vol.set(80)
        self.vol.pack(side="left", padx=(app.S(6), 0))
        tk.Label(r3, text=tr("空格 播放/暂停 · Esc 关闭", "Space play/pause · Esc close"), bg=CARD, fg=T3,
                 font=(FONT, 7)).pack(side="right")

        self.update_idletasks()
        try:
            self.player.set_hwnd(self.video_frame.winfo_id())
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<space>", lambda e: self.toggle_play())
        self._load(path, title)
        self.after(200, self._tick)

    def _fmt(self, ms):
        try:
            ms = int(ms)
        except Exception:
            return "00:00"
        if ms < 0:
            ms = 0
        s = ms // 1000
        return f"{s // 60:02d}:{s % 60:02d}"

    def _load(self, path, title=None):
        try:
            self.player.stop()
        except Exception:
            pass
        try:
            media = self.instance.media_new(pathlib.Path(path).resolve().as_uri())
            self.player.set_media(media)
            self.player.audio_set_volume(int(float(self.vol.get())))
            self.player.play()
        except Exception:
            pass
        self.lbl_title.config(text=title or os.path.basename(path))

    def toggle_play(self):
        try:
            if self.player.is_playing():
                self.player.pause()
            else:
                self.player.play()
        except Exception:
            pass

    def stop(self):
        try:
            self.player.stop()
        except Exception:
            pass

    def _seek_press(self, _e):
        self._seeking = True

    def _seek_release(self, _e):
        try:
            length = self.player.get_length()
            if length > 0:
                self.player.set_time(int(length * float(self.seek.get()) / 1000))
        except Exception:
            pass
        self._seeking = False

    def _set_vol(self, v):
        try:
            self.player.audio_set_volume(int(float(v)))
        except Exception:
            pass

    def toggle_fullscreen(self):
        self._fullscreen = not self._fullscreen
        try:
            self.attributes("-fullscreen", self._fullscreen)
        except Exception:
            pass

    def _tick(self):
        if self._closed:
            return
        try:
            length = self.player.get_length()
            t = self.player.get_time()
            if length and length > 0:
                if not self._seeking:
                    self.seek.set(max(0.0, min(1000.0, t * 1000.0 / length)))
                self.lbl_time.config(text=f"{self._fmt(t)} / {self._fmt(length)}")
            playing = bool(self.player.is_playing())
            self.btn_play.config(text=tr("⏸ 暂停", "⏸ Pause") if playing else tr("▶ 播放", "▶ Play"))
        except Exception:
            pass
        self.after(250, self._tick)

    def close(self):
        self._closed = True
        try:
            self.player.stop()
        except Exception:
            pass
        try:
            self.player.release()
        except Exception:
            pass
        try:
            self.app.player_window = None
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        try:
            self.scale = max(1.0, self.winfo_fpixels("1i") / 96.0)
        except Exception:
            self.scale = 1.0
        try:
            self.style = ttk.Style(self)
            self.style.theme_use("clam")
        except Exception:
            self.style = ttk.Style(self)

        self.cfg = load_cfg()
        if self.cfg.get("lang") in ("zh", "en"):
            set_lang(self.cfg["lang"])
        pref = self.cfg.get("theme", "auto")
        if pref == "dark":
            set_theme(True)
        elif pref == "light":
            set_theme(False)
        else:
            set_theme(detect_system_dark())

        self.busy = False
        self.q = queue.Queue()
        self.buttons = []
        self.log_lines = []
        self.icon_photo = None
        self.avatar_imgs = {}
        self.avatar_refs = {}
        self._avatar_pending = set()
        self._avatar_tasks = queue.Queue()
        self._avatar_ready = []
        self.default_avatar = None
        self._avatar_started = False

        # 界面状态（跨重建保留）
        self.active_tab = "status"
        self.status_anim_phase = 0
        self.follow_q = ""
        self.liked_q = ""
        self.file_rel = ""
        self.follow_data = []
        self.follow_counts = {}
        self.liked_authors = []
        self.liked_videos = []
        self.all_videos = []
        self.feed_q = ""
        self.feed_source = "all"
        self.feed_author = "all"
        self.feed_sort = "new"
        self.feed_limit = 36
        self.feed_map = {}
        self.feed_canvas = None
        self.feed_inner = None
        self.feed_author_map = {}
        self.thumb_photos = {}
        self.thumb_small = {}
        self.thumb_refs = {}
        self._thumb_pending = set()
        self._thumb_ready = []
        self._thumb_tasks = queue.Queue()
        self.detail_handle = None
        self.author_video_map = {}
        self.vlc_mod = None
        self.vlc_instance = None
        self.player_window = None
        self.last_result_rc = None
        self._video_map = {}
        self._file_map = {}
        self.log = None
        self.follow_tree = None
        self.video_tree = None
        self.files_tree = None
        self.author_video_tree = None

        self.title(APP_NAME + " · " + tr("X 视频下载与资料库", "X Video Archiver"))
        if SMOKE_MODE:
            self.withdraw()
        self.configure(bg=BG)
        w, h = self.S(1040), self.S(800)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w)//2}+{max(0, (sh - h) // 2 - self.S(16))}")
        self.minsize(self.S(920), self.S(700))
        self._load_icon()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._prepare_default_avatar()
        self._build_all()
        self.refresh_all()
        self._load_recent_log()
        self.after(80, self._drain)
        self.after(400, self._poll_status)
        apply_window_frame(self)
        self.bind_all("<MouseWheel>", self._on_feed_wheel, add="+")

        self._avatar_started = True
        if not SMOKE_MODE:
            for _ in range(4):
                threading.Thread(target=self._avatar_worker, daemon=True).start()
            for _ in range(3):
                threading.Thread(target=self._thumb_worker, daemon=True).start()

    def S(self, px):
        return int(round(px * self.scale))

    def _load_icon(self):
        try:
            self.icon_photo = tk.PhotoImage(file=os.path.join(ICON_DIR, "app-128.png"))
            self.iconphoto(True, self.icon_photo)
        except Exception:
            self.icon_photo = None

    def _prepare_default_avatar(self):
        path = os.path.join(AVATAR_DIR, "_default.png")
        try:
            if not os.path.exists(path) and Image is not None:
                os.makedirs(AVATAR_DIR, exist_ok=True)
                im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                d.ellipse((0, 0, 95, 95), fill=ACCENT_SOFT if not IS_DARK else "#312e81")
                d.ellipse((32, 20, 64, 52), fill=ACCENT if not IS_DARK else "#a5b4fc")
                d.pieslice((16, 50, 80, 116), 180, 360, fill=ACCENT if not IS_DARK else "#a5b4fc")
                im.save(path)
            if os.path.exists(path):
                self.default_avatar = tk.PhotoImage(file=path).subsample(2)
        except Exception:
            self.default_avatar = None

    # ============ 外观构建 ============
    def _setup_tree_style(self):
        st = self.style
        try:
            st.configure("Treeview",
                         background=CARD, fieldbackground=CARD, foreground=T1,
                         borderwidth=0, relief="flat", rowheight=self.S(28),
                         font=(FONT, 9))
            st.configure("Treeview.Heading",
                         background=BG_SUBTLE, foreground=T2, relief="flat",
                         borderwidth=0, font=(FONT, 8, "bold"))
            st.map("Treeview",
                   background=[("selected", BG_SELECTED)],
                   foreground=[("selected", T1)])
            st.configure("Authors.Treeview",
                         background=CARD, fieldbackground=CARD, foreground=T1,
                         borderwidth=0, relief="flat", rowheight=self.S(50),
                         font=(FONT, 9))
            st.configure("Authors.Treeview.Heading",
                         background=BG_SUBTLE, foreground=T2, relief="flat",
                         borderwidth=0, font=(FONT, 8, "bold"))
            st.map("Authors.Treeview",
                   background=[("selected", BG_SELECTED)],
                   foreground=[("selected", T1)])
            st.configure("Vertical.TScrollbar", background=LINE_STRONG, troughcolor=CARD,
                         bordercolor=CARD, arrowcolor=T2, lightcolor=CARD, darkcolor=CARD)
            st.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=T1,
                         arrowcolor=T2, bordercolor=LINE_STRONG, lightcolor=CARD, darkcolor=CARD)
            st.map("TCombobox", fieldbackground=[("readonly", CARD)],
                   foreground=[("readonly", T1)], selectbackground=[("readonly", CARD)],
                   selectforeground=[("readonly", T1)])
            self.option_add("*TCombobox*Listbox.background", CARD)
            self.option_add("*TCombobox*Listbox.foreground", T1)
            self.option_add("*TCombobox*Listbox.selectBackground", ACCENT_SOFT)
            self.option_add("*TCombobox*Listbox.selectForeground", T1)
        except Exception:
            pass

    def _build_all(self):
        self._setup_tree_style()
        self.buttons = []
        self.avatar_refs = {}
        self.log = None
        self.follow_tree = None
        self.video_tree = None
        self.files_tree = None
        self.author_video_tree = None
        self.feed_canvas = None
        self.feed_inner = None
        self.thumb_refs = {}
        self._build_header()
        self._build_stats()
        self._build_tabbar()
        self._build_content()
        self._build_footer()

    def _build_header(self):
        head = tk.Frame(self, bg=CARD)
        head.grid(row=0, column=0, sticky="ew")
        hi = tk.Frame(head, bg=CARD)
        hi.pack(fill="x", padx=self.S(20), pady=(self.S(12), self.S(8)))
        top = tk.Frame(hi, bg=CARD)
        top.pack(fill="x")
        logo = VectorGlyph(top, "app", size=40, scale=self.scale, bg=CARD, fg=ACCENT)
        logo.pack(side="left", anchor="n")
        box = tk.Frame(top, bg=CARD)
        box.pack(side="left", padx=(self.S(12), 0), anchor="n")
        title_row = tk.Frame(box, bg=CARD)
        title_row.pack(anchor="w")
        tk.Label(title_row, text=APP_NAME, bg=CARD, fg=T1,
                 font=(FONT, 14, "bold")).pack(side="left")
        tk.Label(title_row, text=tr("X 视频下载与资料库", "X Video Archiver"),
                 bg=ACCENT_SOFT, fg=T1 if IS_DARK else ACCENT,
                 font=(FONT, 8, "bold"), padx=self.S(7), pady=self.S(2)).pack(
            side="left", padx=(self.S(8), 0))
        tk.Label(box, text=tr("喜欢视频 + 关注作者视频 → 本地下载、索引与播放；手动触发，无定时任务",
                             "Liked + followed-author videos → local download, index & player; on-demand only"),
                 bg=CARD, fg=T2, font=(FONT, 8)).pack(anchor="w", pady=(self.S(2), 0))

        right = tk.Frame(top, bg=CARD)
        right.pack(side="right", anchor="n")
        self.btn_lang = FlatButton(right, "🌐 中文" if i18n.LANG == "en" else "🌐 EN",
                                   self._toggle_lang, scale=self.scale, small=True)
        self.btn_lang.pack(side="right", padx=(self.S(6), 0), pady=(self.S(2), 0))
        self.btn_theme = FlatButton(right, tr("☀ 浅色", "☀ Light") if IS_DARK else tr("🌙 深色", "🌙 Dark"),
                                    self._toggle_theme, scale=self.scale, small=True)
        self.btn_theme.pack(side="right", padx=(self.S(6), 0), pady=(self.S(2), 0))
        self.status_pill = Pill(right, bg=CARD, scale=self.scale)
        self.status_pill.pack(side="right", padx=(self.S(8), 0), pady=(self.S(2), 0))

        status = tk.Frame(hi, bg=CARD)
        status.pack(fill="x", pady=(self.S(8), 0))
        self.head_hint = tk.Label(status, text="", bg=CARD, fg=T2, font=(FONT, 8))
        self.head_hint.pack(side="left")
        self.btn_main = FlatButton(status, tr("▶  更新推特视频", "▶  Update videos"), lambda: self.run_task(
            tr("更新推特视频", "Update videos"), [RUN, "all"]), primary=True, scale=self.scale)
        self.btn_main.pack(side="right")
        tk.Frame(head, bg=LINE, height=1).pack(fill="x")

    def _build_stats(self):
        card = tk.Frame(self, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=1, column=0, sticky="ew", padx=self.S(18), pady=(self.S(10), self.S(6)))
        self.stat_vars = {}
        specs = [
            ("total", tr("媒体总数", "Total media"), "film", ACCENT),
            ("like", tr("喜欢", "Likes"), "heart", HEART),
            ("follow", tr("关注作者视频", "Following videos"), "users", PURPLE),
            ("enabled", tr("已勾选同步", "Sync enabled"), "check", GREEN),
            ("checked", tr("已检查关注", "Checked authors"), "clock", T3),
            ("latest", tr("最新推文", "Latest tweet"), "clock", ORANGE),
        ]
        for i, (key, cap, ic, col) in enumerate(specs):
            cell = tk.Frame(card, bg=CARD)
            cell.pack(side="left", fill="x", expand=True, padx=(self.S(10), self.S(6)),
                      pady=self.S(8))
            g = VectorGlyph(cell, ic, size=20, scale=self.scale, bg=CARD, fg=col,
                            badge=True, badge_bg=ACCENT_SOFT)
            g.pack(side="left", anchor="n", padx=(0, self.S(6)))
            cb = tk.Frame(cell, bg=CARD)
            cb.pack(side="left", fill="x")
            tk.Label(cb, text=cap, bg=CARD, fg=T3, font=(FONT, 7)).pack(anchor="w")
            v = tk.StringVar(value="—")
            self.stat_vars[key] = v
            tk.Label(cb, textvariable=v, bg=CARD, fg=T1,
                     font=(FONT, 10 if key in ("latest", "enabled", "checked") else 16, "bold")).pack(
                anchor="w")
            if i < len(specs) - 1:
                tk.Frame(card, bg=LINE, width=1).pack(side="left", fill="y", pady=self.S(8))

    def _build_tabbar(self):
        bar = tk.Frame(self, bg=BG)
        bar.grid(row=2, column=0, sticky="ew", padx=self.S(18), pady=(self.S(2), self.S(4)))
        self.tab_btns = {}
        for key, label in [("status", tr("📊 状态", "📊 Status")),
                           ("following", tr("📋 关注", "📋 Following")),
                           ("feed", tr("🎞 视频流", "🎞 Feed")),
                           ("liked", tr("❤ 喜欢", "❤ Likes")),
                           ("files", tr("🎬 目录", "🎬 Files")),
                           ("log", tr("📜 日志", "📜 Log"))]:
            b = tk.Button(bar, text=label, font=(FONT, 9), bd=0, cursor="hand2",
                          padx=self.S(11), pady=self.S(5),
                          command=lambda k=key: self._show_tab(k))
            b.pack(side="left", padx=(0, self.S(5)))
            self.tab_btns[key] = b
        ab = tk.Frame(bar, bg=BG)
        ab.pack(side="right")
        for text, cmd in [
            (tr("❓ 喜欢", "❓ Likes"), lambda: self.run_task(tr("仅抓「喜欢」", "Fetch likes only"), [RUN, "likes"])),
            (tr("👥 轮询", "👥 Poll"), lambda: self.run_task(tr("轮询关注作者", "Poll following authors"), [RUN, "follow"])),
            (tr("🌐 全部", "🌐 All"), lambda: self.run_task(tr("全部关注作者", "All following authors"), [RUN, "follow", "--all"])),
            (tr("📤 导出", "📤 Export"), lambda: self.run_task(tr("导出关注名单", "Export following list"), [RUN, "export-following"])),
            (tr("🗃 同步", "🗃 Sync"), lambda: self.run_task(tr("同步数据库", "Sync database"), [RUN, "sync"])),
            (tr("🔑 登录", "🔑 Login"), lambda: self.run_task(tr("重新登录 X", "Sign in to X again"), [BROWSER_LOGIN, "login"])),
        ]:
            b = FlatButton(ab, text, cmd, scale=self.scale, small=True)
            b.pack(side="left", padx=(0, self.S(4)))
            self.buttons.append(b)

    def _make_tree(self, parent, columns, headings, widths, style="Treeview",
                   tree_col=None, tree_w=50, stretch_cols=()):
        wrap = tk.Frame(parent, bg=CARD)
        wrap.pack(fill="both", expand=True)
        if tree_col:
            cols = tuple(columns)
            show = "tree headings"
        else:
            cols = tuple(columns)
            show = "headings"
        tv = ttk.Treeview(wrap, columns=cols, show=show, style=style, selectmode="browse")
        if tree_col:
            tv.heading("#0", text=tree_col)
            tv.column("#0", width=self.S(tree_w), stretch=False, anchor="center")
        for c, h, w in zip(columns, headings, widths):
            tv.heading(c, text=h, anchor="w")
            tv.column(c, width=self.S(w), anchor="w", stretch=(c in stretch_cols))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return tv

    def _build_content(self):
        cont = tk.Frame(self, bg=BG)
        cont.grid(row=3, column=0, sticky="nsew", padx=self.S(18), pady=(0, self.S(6)))
        cont.grid_rowconfigure(0, weight=1)
        cont.grid_columnconfigure(0, weight=1)
        self.tab_frames = {}

        # ---- 状态（同步进度看板）----
        t = tk.Frame(cont, bg=BG)
        t.grid(row=0, column=0, sticky="nsew")
        self.tab_frames["status"] = t

        c1 = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        c1.pack(fill="x", pady=(0, self.S(8)))
        i1 = tk.Frame(c1, bg=CARD)
        i1.pack(fill="x", padx=self.S(14), pady=self.S(10))
        r1 = tk.Frame(i1, bg=CARD)
        r1.pack(fill="x")
        tk.Label(r1, text=tr("当前同步", "Current run"), bg=CARD, fg=T1,
                 font=(FONT, 11, "bold")).pack(side="left")
        FlatButton(r1, tr("🔄 刷新", "🔄 Refresh"), self._poll_status_once, scale=self.scale,
                   small=True).pack(side="right")
        FlatButton(r1, tr("⏬ 全量库（选作者）", "⏬ Full backfill (pick authors)"), self._open_full_pick_dialog,
                   scale=self.scale, small=True).pack(side="right", padx=(0, self.S(6)))
        self.st_state = tk.Label(r1, text=tr("● 空闲", "● Idle"), bg=CARD, fg=SUCCESS_FG,
                                 font=(FONT, 10, "bold"))
        self.st_state.pack(side="right", padx=(0, self.S(8)))
        srow = tk.Frame(i1, bg=CARD)
        srow.pack(fill="x", pady=(self.S(6), 0))
        tk.Label(srow, text=tr("下载内容", "Download"), bg=CARD, fg=T2, font=(FONT, 8)).pack(side="left")
        self.combo_media = ttk.Combobox(srow, state="readonly", width=20, font=(FONT, 8),
                                        values=tuple(media_labels().values()))
        self.combo_media.set(media_label(load_media_mode()))
        self.combo_media.pack(side="left", padx=(self.S(6), 0))
        self.combo_media.bind("<<ComboboxSelected>>", self._on_media_change)
        tk.Label(srow, text=tr("下一次抓取生效 · 图片点开用系统看图", "Applies to next run · images open in default viewer"), bg=CARD, fg=T3,
                 font=(FONT, 7)).pack(side="left", padx=(self.S(8), 0))
        self.st_stage = tk.Label(i1, text="", bg=CARD, fg=T2, font=(FONT, 8),
                                 anchor="w", justify="left")
        self.st_stage.pack(fill="x", pady=(self.S(6), self.S(4)))
        self.st_bar = ProgressBar(i1, scale=self.scale, bg=CARD)
        self.st_bar.pack(fill="x")
        self.st_progress = tk.Label(i1, text="", bg=CARD, fg=T3, font=(FONT, 8), anchor="w")
        self.st_progress.pack(fill="x", pady=(self.S(4), 0))
        self.st_done_lbl = tk.Label(i1, text="", bg=CARD, fg=T2, font=(FONT, 8),
                                    anchor="w", justify="left", wraplength=self.S(820))
        self.st_done_lbl.pack(fill="x", pady=(self.S(2), 0))

        # ---- 正在下载（左预览 / 中标题 / 右速度+进度）----
        cl = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        cl.pack(fill="x", pady=(0, self.S(8)))
        il = tk.Frame(cl, bg=CARD)
        il.pack(fill="x", padx=self.S(14), pady=self.S(10))
        hl = tk.Frame(il, bg=CARD)
        hl.pack(fill="x")
        tk.Label(hl, text=tr("正在下载", "Downloading"), bg=CARD, fg=T1,
                 font=(FONT, 11, "bold")).pack(side="left")
        self.live_count = tk.Label(hl, text="", bg=CARD, fg=T3, font=(FONT, 8))
        self.live_count.pack(side="right")
        body_l = tk.Frame(il, bg=CARD)
        body_l.pack(fill="x", pady=(self.S(8), 0))
        prev_box = tk.Frame(body_l, bg="#0f172a", width=self.S(146), height=self.S(82))
        prev_box.pack(side="left")
        prev_box.pack_propagate(False)
        self.live_prev = tk.Label(prev_box, bg="#0f172a", fg="#64748b", text="🎬",
                                  font=("Segoe UI Emoji", 18))
        self.live_prev.pack(expand=True)
        mid = tk.Frame(body_l, bg=CARD)
        mid.pack(side="left", fill="x", expand=True, padx=(self.S(10), self.S(10)))
        self.live_title = tk.Label(mid, text=tr("当前没有正在下载的文件", "Nothing downloading right now"), bg=CARD, fg=T1,
                                   font=(FONT, 9, "bold"), anchor="w", justify="left",
                                   wraplength=self.S(370))
        self.live_title.pack(anchor="w")
        self.live_sub = tk.Label(mid, text="", bg=CARD, fg=T3, font=(FONT, 8), anchor="w")
        self.live_sub.pack(anchor="w", pady=(self.S(2), 0))
        right_l = tk.Frame(body_l, bg=CARD, width=self.S(210), height=self.S(82))
        right_l.pack(side="right", fill="y")
        right_l.pack_propagate(False)
        self.live_speed = tk.Label(right_l, text="", bg=CARD,
                                   fg=ACCENT_LIGHT if IS_DARK else ACCENT_DK,
                                   font=(FONT, 12, "bold"), anchor="e")
        self.live_speed.pack(anchor="e")
        self.live_pct = tk.Label(right_l, text="", bg=CARD, fg=T2, font=(FONT, 8), anchor="e")
        self.live_pct.pack(anchor="e")
        self.live_bar = ProgressBar(right_l, scale=self.scale, bg=CARD, height=10)
        self.live_bar.pack(fill="x", pady=(self.S(4), 0))
        self.live_recent = tk.Label(il, text="", bg=CARD, fg=T3, font=(FONT, 7),
                                    anchor="w", justify="left", wraplength=self.S(820))
        self.live_recent.pack(fill="x", pady=(self.S(8), 0))

        c2 = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        c2.pack(fill="x", pady=(0, self.S(8)))
        i2 = tk.Frame(c2, bg=CARD)
        i2.pack(fill="x", padx=self.S(14), pady=self.S(10))
        r2 = tk.Frame(i2, bg=CARD)
        r2.pack(fill="x")
        tk.Label(r2, text=tr("关注作者检查进度", "Following check progress"), bg=CARD, fg=T1,
                 font=(FONT, 11, "bold")).pack(side="left")
        self.st_follow_val = tk.Label(r2, text="", bg=CARD, fg=T1, font=(FONT, 9, "bold"))
        self.st_follow_val.pack(side="right")
        self.st_follow_bar = ProgressBar(i2, scale=self.scale, bg=CARD)
        self.st_follow_bar.pack(fill="x", pady=(self.S(6), self.S(4)))
        self.st_pending = tk.Label(i2, text="", bg=CARD, fg=T3, font=(FONT, 8),
                                   anchor="w", justify="left", wraplength=self.S(820))
        self.st_pending.pack(fill="x")

        c3 = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        c3.pack(fill="x", pady=(0, self.S(2)))
        i3 = tk.Frame(c3, bg=CARD)
        i3.pack(fill="x", padx=self.S(14), pady=self.S(10))
        tk.Label(i3, text=tr("数据汇总", "Summary"), bg=CARD, fg=T1,
                 font=(FONT, 11, "bold")).pack(anchor="w")
        g = tk.Frame(i3, bg=CARD)
        g.pack(fill="x", pady=(self.S(6), 0))
        self.st_vals = {}
        for idx, (key, cap, fs) in enumerate([
                ("like", tr("喜欢视频", "Liked videos"), 14), ("follow", tr("关注作者视频", "Following videos"), 14),
                ("total", tr("视频总数", "Total videos"), 14), ("latest", tr("最新喜欢推文", "Latest liked tweet"), 10)]):
            cell = tk.Frame(g, bg=CARD)
            cell.pack(side="left", fill="x", expand=True,
                      padx=(0 if idx == 0 else self.S(10), 0))
            v = tk.StringVar(value="—")
            self.st_vals[key] = v
            tk.Label(cell, textvariable=v, bg=CARD, fg=T1,
                     font=(FONT, fs, "bold")).pack(anchor="w")
            tk.Label(cell, text=cap, bg=CARD, fg=T3, font=(FONT, 7)).pack(anchor="w")
        self.st_last = tk.Label(i3, text="", bg=CARD, fg=T2, font=(FONT, 8),
                                anchor="w", justify="left", wraplength=self.S(820))
        self.st_last.pack(fill="x", pady=(self.S(8), 0))

        # ---- 关注作者 ----
        t = tk.Frame(cont, bg=BG)
        t.grid(row=0, column=0, sticky="nsew")
        self.tab_frames["following"] = t
        self.follow_list_wrap = tk.Frame(t, bg=BG)
        self.follow_list_wrap.pack(fill="both", expand=True)
        top = tk.Frame(self.follow_list_wrap, bg=BG)
        top.pack(fill="x", pady=(0, self.S(6)))
        self._search_box(top, self.follow_q, self._on_follow_search)
        self.follow_summary = tk.Label(top, text="", bg=BG, fg=T2, font=(FONT, 8))
        self.follow_summary.pack(side="left", padx=(self.S(10), 0))
        FlatButton(top, tr("全选", "Select all"), lambda: self._set_all_follow(True),
                   scale=self.scale, small=True).pack(side="right", padx=(self.S(4), 0))
        FlatButton(top, tr("全不选", "Select none"), lambda: self._set_all_follow(False),
                   scale=self.scale, small=True).pack(side="right")
        card = tk.Frame(self.follow_list_wrap, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.follow_tree = self._make_tree(
            card,
            columns=("sync", "nick", "handle", "link", "videos", "uid", "followers", "media", "checked"),
            headings=(tr("同步", "Sync"), tr("昵称", "Name"), "@handle", tr("X 主页", "Profile"),
                      tr("视频", "Videos"), tr("用户 ID", "User ID"), tr("粉丝", "Followers"),
                      tr("媒体", "Media"), tr("上次检查", "Last checked")),
            widths=(92, 130, 112, 140, 50, 118, 62, 50, 108),
            style="Authors.Treeview", tree_col=tr("头像", "Avatar"), tree_w=46, stretch_cols=("nick",))
        self.follow_tree.tag_configure("off", foreground=T3)
        self.follow_tree.tag_configure("todo", foreground=ORANGE)
        self.follow_tree.bind("<Button-1>", self._on_follow_click)
        self.follow_tree.bind("<Double-1>", self._on_follow_double)

        # 作者视频页（点开某作者后显示）
        self.follow_detail_wrap = tk.Frame(t, bg=BG)
        dtop = tk.Frame(self.follow_detail_wrap, bg=BG)
        dtop.pack(fill="x", pady=(0, self.S(6)))
        FlatButton(dtop, tr("⬅ 返回列表", "⬅ Back to list"), self._follow_back, scale=self.scale, small=True).pack(side="left")
        FlatButton(dtop, tr("🌐 打开 X 主页", "🌐 Open X profile"), self._open_detail_profile,
                   scale=self.scale, small=True).pack(side="right")
        FlatButton(dtop, tr("▶ 播放所选", "▶ Play selected"), self._play_selected_author_video,
                   scale=self.scale, small=True).pack(side="right", padx=(0, self.S(6)))
        tk.Label(dtop, text=tr("双击视频播放", "Double-click a video to play"), bg=BG, fg=T3,
                 font=(FONT, 8)).pack(side="right", padx=(0, self.S(10)))
        info_card = tk.Frame(self.follow_detail_wrap, bg=CARD, highlightbackground=LINE,
                             highlightthickness=1)
        info_card.pack(fill="x", pady=(0, self.S(8)))
        ii = tk.Frame(info_card, bg=CARD)
        ii.pack(fill="x", padx=self.S(14), pady=self.S(10))
        self.detail_avatar_lbl = tk.Label(ii, bg=CARD)
        self.detail_avatar_lbl.pack(side="left", padx=(0, self.S(10)))
        dcol = tk.Frame(ii, bg=CARD)
        dcol.pack(side="left", fill="x", expand=True)
        self.detail_title = tk.Label(dcol, text="", bg=CARD, fg=T1,
                                     font=(FONT, 11, "bold"), anchor="w")
        self.detail_title.pack(anchor="w")
        self.detail_sub = tk.Label(dcol, text="", bg=CARD, fg=T3,
                                   font=(FONT, 8), anchor="w")
        self.detail_sub.pack(anchor="w", pady=(self.S(2), 0))
        vcard = tk.Frame(self.follow_detail_wrap, bg=CARD, highlightbackground=LINE,
                         highlightthickness=1)
        vcard.pack(fill="both", expand=True)
        self.author_video_tree = self._make_tree(
            vcard,
            columns=("date", "text", "file"),
            headings=(tr("日期", "Date"), tr("推文", "Tweet"), tr("文件", "File")),
            widths=(110, 480, 220),
            stretch_cols=("text",))
        self.author_video_tree.bind("<Double-1>", self._on_author_video_double)

        # ---- 视频流（缩略图卡片）----
        t = tk.Frame(cont, bg=BG)
        t.grid(row=0, column=0, sticky="nsew")
        self.tab_frames["feed"] = t
        top = tk.Frame(t, bg=BG)
        top.pack(fill="x", pady=(0, self.S(6)))
        self._search_box(top, self.feed_q, self._on_feed_search)
        tk.Label(top, text=tr("来源", "Source"), bg=BG, fg=T3, font=(FONT, 8)).pack(
            side="left", padx=(self.S(10), self.S(2)))
        self.combo_source = ttk.Combobox(top, state="readonly", width=12, font=(FONT, 8),
                                         values=[x[0] for x in self._feed_source_opts()])
        self.combo_source.set(self._opt_label(self.feed_source, self._feed_source_opts()))
        self.combo_source.pack(side="left")
        self.combo_source.bind("<<ComboboxSelected>>", self._on_feed_source)
        tk.Label(top, text=tr("作者", "Author"), bg=BG, fg=T3, font=(FONT, 8)).pack(
            side="left", padx=(self.S(8), self.S(2)))
        self.combo_author = ttk.Combobox(top, state="readonly", width=20, font=(FONT, 8),
                                         values=(self._all_authors_label(),))
        self.combo_author.set(self._all_authors_label())
        self.combo_author.pack(side="left")
        self.combo_author.bind("<<ComboboxSelected>>", self._on_feed_author)
        tk.Label(top, text=tr("排序", "Sort"), bg=BG, fg=T3, font=(FONT, 8)).pack(
            side="left", padx=(self.S(8), self.S(2)))
        self.combo_sort = ttk.Combobox(top, state="readonly", width=12, font=(FONT, 8),
                                       values=[x[0] for x in self._feed_sort_opts()])
        self.combo_sort.set(self._opt_label(self.feed_sort, self._feed_sort_opts()))
        self.combo_sort.pack(side="left")
        self.combo_sort.bind("<<ComboboxSelected>>", self._on_feed_sort)
        self.feed_summary = tk.Label(top, text="", bg=BG, fg=T2, font=(FONT, 8))
        self.feed_summary.pack(side="left", padx=(self.S(10), 0))

        wrap = tk.Frame(t, bg=BG)
        wrap.pack(fill="both", expand=True)
        self.feed_canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0, bd=0)
        self.feed_vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.feed_canvas.yview)
        self.feed_inner = tk.Frame(self.feed_canvas, bg=BG)
        self.feed_win = self.feed_canvas.create_window((0, 0), window=self.feed_inner, anchor="nw")
        self.feed_inner.bind(
            "<Configure>",
            lambda e: self.feed_canvas.configure(scrollregion=self.feed_canvas.bbox("all")))
        self.feed_canvas.bind(
            "<Configure>",
            lambda e: self.feed_canvas.itemconfigure(self.feed_win, width=e.width))
        self.feed_canvas.configure(yscrollcommand=self.feed_vsb.set)
        self.feed_canvas.pack(side="left", fill="both", expand=True)
        self.feed_vsb.pack(side="right", fill="y")

        # ---- 喜欢（按最新排序）----
        t = tk.Frame(cont, bg=BG)
        t.grid(row=0, column=0, sticky="nsew")
        self.tab_frames["liked"] = t
        top = tk.Frame(t, bg=BG)
        top.pack(fill="x", pady=(0, self.S(6)))
        self._search_box(top, self.liked_q, self._on_liked_search)
        self.liked_summary = tk.Label(top, text="", bg=BG, fg=T2, font=(FONT, 8))
        self.liked_summary.pack(side="left", padx=(self.S(10), 0))
        FlatButton(top, tr("▶ 打开所选", "▶ Open selected"), self._open_selected_video,
                   scale=self.scale, small=True).pack(side="right")
        tk.Label(top, text=tr("双击视频直接播放", "Double-click a video to play"), bg=BG, fg=T3,
                 font=(FONT, 8)).pack(side="right", padx=(0, self.S(10)))
        card = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.video_tree = self._make_tree(
            card,
            columns=("date", "author", "text", "file"),
            headings=(tr("日期", "Date"), tr("作者", "Author"), tr("推文", "Tweet"), tr("文件", "File")),
            widths=(115, 190, 330, 220),
            stretch_cols=("text",))
        self.video_tree.bind("<Double-1>", self._on_video_double)

        # ---- 视频目录 ----
        t = tk.Frame(cont, bg=BG)
        t.grid(row=0, column=0, sticky="nsew")
        self.tab_frames["files"] = t
        top = tk.Frame(t, bg=BG)
        top.pack(fill="x", pady=(0, self.S(6)))
        self.btn_back = FlatButton(top, tr("⬅ 返回", "⬅ Back"), self._dir_back, scale=self.scale, small=True)
        self.btn_back.pack(side="left")
        self.file_path_lbl = tk.Label(top, text="", bg=BG, fg=T2, font=(FONT, 8))
        self.file_path_lbl.pack(side="left", padx=(self.S(10), 0))
        FlatButton(top, tr("🔄 刷新", "🔄 Refresh"), self._render_files, scale=self.scale, small=True).pack(
            side="right")
        tk.Label(top, text=tr("双击文件夹进入 · 双击视频直接播放", "Double-click: open folder / play video"), bg=BG, fg=T3,
                 font=(FONT, 8)).pack(side="right", padx=(0, self.S(10)))
        card = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.files_tree = self._make_tree(
            card,
            columns=("name", "size", "mtime"),
            headings=(tr("名称", "Name"), tr("大小", "Size"), tr("修改时间", "Modified")),
            widths=(460, 110, 160),
            stretch_cols=("name",))
        self.files_tree.bind("<Double-1>", self._on_file_double)

        # ---- 运行日志 ----
        t = tk.Frame(cont, bg=BG)
        t.grid(row=0, column=0, sticky="nsew")
        self.tab_frames["log"] = t
        card = tk.Frame(t, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        wrap = tk.Frame(card, bg=BG_SUBTLE)
        wrap.pack(fill="both", expand=True, padx=self.S(10), pady=self.S(10))
        self.log = scrolledtext.ScrolledText(
            wrap, height=10, font=(MONO, 9), bg=BG_SUBTLE, fg=T1, relief="flat",
            wrap="word", state="disabled", insertbackground=T1, bd=0, highlightthickness=0)
        self.log.pack(fill="both", expand=True)

        self._show_tab(self.active_tab)

    def _search_box(self, parent, initial, on_change):
        wrap = tk.Frame(parent, bg=CARD, highlightbackground=LINE_STRONG, highlightthickness=1)
        wrap.pack(side="left")
        tk.Label(wrap, text="🔍", bg=CARD, fg=T3, font=("Segoe UI Emoji", 9)).pack(
            side="left", padx=(self.S(8), self.S(2)), pady=self.S(4))
        var = tk.StringVar(value=initial)
        ent = tk.Entry(wrap, textvariable=var, bg=CARD, fg=T1, font=(FONT, 9), bd=0,
                       highlightthickness=0, width=24, insertbackground=T1)
        ent.pack(side="left", padx=(0, self.S(6)), pady=self.S(5))
        var.trace_add("write", lambda *_: on_change(var.get()))
        return var

    def _build_footer(self):
        fw = tk.Frame(self, bg=CARD)
        fw.grid(row=4, column=0, sticky="ew")
        tk.Frame(fw, bg=LINE, height=1).pack(fill="x")
        foot = tk.Frame(fw, bg=CARD)
        foot.pack(fill="x", padx=self.S(18), pady=self.S(7))
        self.foot_hint = tk.Label(foot, text="", bg=CARD, fg=T3, font=(FONT, 8))
        self.foot_hint.pack(side="right")
        tk.Label(foot, text=tr("来源：x.com/i/history/likes（喜欢） · x.com/<作者>/media（关注） · 无定时任务",
                              "Sources: x.com/i/history/likes (likes) · x.com/<author>/media (following) · no scheduler"),
                 bg=CARD, fg=T3, font=(FONT, 8)).pack(side="left")

    # ============ Tab 切换 ============
    def _show_tab(self, name):
        self.active_tab = name
        for key, frame in self.tab_frames.items():
            if key == name:
                frame.tkraise()
        for key, b in self.tab_btns.items():
            if key == name:
                b.configure(bg=ACCENT_SOFT, fg=T1 if IS_DARK else ACCENT,
                            font=(FONT, 9, "bold"))
            else:
                b.configure(bg=BG, fg=T2, font=(FONT, 9))
        if name == "log" and self.log is not None:
            self._write_log_widget("\n".join(self.log_lines[-200:]), reset=True)
        elif name == "status":
            self._poll_status_once()

    def _feed_source_opts(self):
        return [(tr("全部来源", "All sources"), "all"), (tr("喜欢", "Likes"), "like"),
                (tr("关注作者", "Following"), "follow")]

    def _feed_sort_opts(self):
        return [(tr("最新优先", "Newest first"), "new"), (tr("最早优先", "Oldest first"), "old"),
                (tr("作者排序", "By author"), "author")]

    def _all_authors_label(self):
        return tr("全部作者", "All authors")

    @staticmethod
    def _opt_label(code, opts):
        return next((lbl for lbl, c in opts if c == code), opts[0][0])

    @staticmethod
    def _opt_code(label, opts):
        return next((c for lbl, c in opts if lbl == label), opts[0][1])

    # ---------- 状态看板 ----------
    def _poll_status(self):
        self._poll_status_once()
        self.after(1000, self._poll_status)

    def _poll_status_once(self):
        try:
            st = {}
            try:
                with open(os.path.join(BASE, "status.json"), encoding="utf-8") as f:
                    st = json.load(f)
            except Exception:
                st = {}
            running = st.get("state") == "running"
            if running:
                self.st_state.config(text=tr(f"● 正在运行：{st.get('task') or ''}", f"● Running: {st.get('task') or ''}"),
                                     fg=ACCENT_LIGHT if IS_DARK else ACCENT_DK)
                stage = st.get("stage") or "—"
                st_line = tr(f"当前阶段：{stage}", f"Stage: {stage}")
                try:
                    t0 = datetime.datetime.strptime(st.get("started_at") or "",
                                                    "%Y-%m-%d %H:%M:%S")
                    sec = int((datetime.datetime.now() - t0).total_seconds())
                    if sec >= 0:
                        st_line += tr(f" · 已用时 {sec // 60:02d}:{sec % 60:02d}", f" · elapsed {sec // 60:02d}:{sec % 60:02d}")
                except Exception:
                    pass
                self.st_stage.config(text=st_line)
                total = st.get("total")
                done = st.get("done") or 0
                if total:
                    self.st_bar.set(min(1.0, done / float(total)), False)
                    cur = st.get("current") or ""
                    extra = tr(f"正在检查：{cur}", f"Checking: {cur}") if cur else tr("准备下一项…", "Preparing next…")
                    self.st_progress.config(text=tr(f"{extra} · 已完成 {done} / {total}", f"{extra} · done {done} / {total}"))
                else:
                    self.status_anim_phase = (self.status_anim_phase + 12) % 100
                    self.st_bar.set(0, True)
                    self.st_bar.animate(self.status_anim_phase)
                    self.st_progress.config(text=tr("进行中…（喜欢列表阶段不显示条数进度）", "Running… (no per-item progress in likes stage)"))
                done_items = st.get("done_items") or []
                if done_items:
                    parts = []
                    for it in done_items[-12:]:
                        h = it.get("handle", "")
                        n = it.get("new") or 0
                        if it.get("rc", 0) != 0:
                            parts.append(f"@{h} ✗")
                        elif n:
                            parts.append(f"@{h} ✓+{n}")
                        else:
                            parts.append(f"@{h} ✓")
                    prefix = tr("已完成", "Completed") if len(done_items) <= 12 else tr(f"已完成（最近 12 / {len(done_items)}）", f"Completed (last 12 / {len(done_items)})")
                    self.st_done_lbl.config(text=prefix + tr("：", ": ") + "  ".join(parts))
                else:
                    self.st_done_lbl.config(text="")
            else:
                self.st_state.config(text=tr("● 空闲", "● Idle"), fg=SUCCESS_FG)
                if st.get("last_finished"):
                    self.st_stage.config(
                        text=tr(f"上次完成：{st.get('last_finished')} · {st.get('last_task') or ''} · "
                               f"{st.get('last_result') or ''}",
                               f"Last finished: {st.get('last_finished')} · {st.get('last_task') or ''} · "
                               f"{st.get('last_result') or ''}"))
                else:
                    self.st_stage.config(text=tr("还没有运行记录", "No runs yet"))
                self.st_bar.set(0, False)
                self.st_progress.config(text="")
                self.st_done_lbl.config(text="")

            con = sqlite3.connect(DB, timeout=5)
            f_en = con.execute("SELECT COUNT(*) FROM following WHERE enabled=1").fetchone()[0]
            f_ck = con.execute(
                "SELECT COUNT(*) FROM following WHERE enabled=1 AND last_checked IS NOT NULL"
            ).fetchone()[0]
            pending = [r[0] for r in con.execute(
                "SELECT handle FROM following WHERE enabled=1 AND last_checked IS NULL ORDER BY handle"
            ).fetchall()]
            like_n = con.execute("SELECT COUNT(*) FROM videos WHERE kind='like'").fetchone()[0]
            follow_n = con.execute("SELECT COUNT(*) FROM videos WHERE kind='follow'").fetchone()[0]
            latest = con.execute(
                "SELECT MAX(tweet_date) FROM videos WHERE kind='like'").fetchone()[0] or "—"
            con.close()

            self.st_follow_val.config(text=tr(f"已检查 {f_ck} / {f_en} · 待检查 {len(pending)} 位",
                                              f"Checked {f_ck} / {f_en} · {len(pending)} pending"))
            self.st_follow_bar.set(f_ck / float(f_en) if f_en else 0, False)
            if pending:
                show = (tr("、", ", ")).join(pending[:12]) + (" …" if len(pending) > 12 else "")
                self.st_pending.config(text=tr(f"待检查作者：{show}", f"Pending authors: {show}"))
            else:
                self.st_pending.config(text=tr("所有已勾选的关注作者都已检查过", "All enabled following authors have been checked"))
            self.st_vals["like"].set(str(like_n))
            self.st_vals["follow"].set(str(follow_n))
            self.st_vals["total"].set(str(like_n + follow_n))
            self.st_vals["latest"].set(str(latest)[:16])
            parts = []
            for k, lbl in (("last_likes_run", tr("喜欢", "Likes")), ("last_follow_run", tr("关注作者", "Following")),
                           ("last_sync_run", tr("数据库同步", "Database sync")), ("last_export_run", tr("导出关注", "Export following"))):
                if st.get(k):
                    parts.append(f"{lbl}{tr('：', ': ')}{st[k]}")
            self.st_last.config(text=(tr("上次运行时间 — ", "Last run times — ") + " · ".join(parts)) if parts
                                else tr("还没有运行记录", "No runs yet"))

            live = st.get("live")
            rec = st.get("recent") or []
            self.live_count.config(text=tr(f"本次已完成 {st.get('dl_done', 0)} 个文件", f"{st.get('dl_done', 0)} files downloaded this run"))
            if live:
                key = f"{live.get('tweet_id', '')}_{live.get('num', '')}"
                title = (live.get("title") or tr("(无文字)", "(no text)")).replace("\n", " ")
                self.live_title.config(text=title[:150])
                self.live_sub.config(
                    text=f"{live.get('nick') or live.get('author')} @{live.get('author', '')} · "
                         f".{live.get('ext', '')}")
                pct = live.get("pct")
                speed = live.get("speed") or ""
                self.live_speed.config(text=("↓ " + speed) if speed else tr("下载中…", "Downloading…"))
                self.live_pct.config(
                    text=(f"{pct}% · {live.get('size', '')}" if pct is not None else (live.get("size") or "")))
                if pct is not None:
                    self.live_bar.set(pct / 100.0, False)
                else:
                    self.status_anim_phase = (self.status_anim_phase + 12) % 100
                    self.live_bar.set(0, True)
                    self.live_bar.animate(self.status_anim_phase)
                ps = self.thumb_small.get(key)
                if ps is not None:
                    self.live_prev.config(image=ps, text="")
                else:
                    self.live_prev.config(image="", text="🎬")
            elif rec:
                last = rec[-1]
                key = f"{last.get('tweet_id', '')}_{last.get('num', '')}"
                title = (last.get("title") or tr("(无文字)", "(no text)")).replace("\n", " ")
                self.live_title.config(text=title[:150])
                self.live_sub.config(
                    text=f"{last.get('nick') or last.get('author')} @{last.get('author', '')} · "
                         f"{os.path.basename(last.get('path') or '')[:48]}")
                self.live_speed.config(text=tr("✓ 已完成", "✓ Done"))
                self.live_pct.config(text="")
                self.live_bar.set(1.0, False)
                ps = self.thumb_small.get(key)
                if ps is not None:
                    self.live_prev.config(image=ps, text="")
                else:
                    self.live_prev.config(image="", text="🎬")
                    if last.get("path"):
                        self._schedule_thumb(key, last.get("path"))
            else:
                self.live_title.config(text=tr("当前没有正在下载的文件", "Nothing downloading right now"))
                self.live_sub.config(text="")
                self.live_speed.config(text="")
                self.live_pct.config(text="")
                self.live_bar.set(0, False)
                self.live_prev.config(image="", text="🎬")
            if rec:
                parts2 = []
                for it in rec[-4:]:
                    tt = (it.get("title") or tr("(无文字)", "(no text)")).replace("\n", " ")[:16]
                    parts2.append(tt + (" ✓" if it.get("ok") else " ✗"))
                self.live_recent.config(text=tr("最近完成：", "Recently finished: ") + "  ·  ".join(parts2))
            else:
                self.live_recent.config(text="")
            for it in rec[-8:]:
                pth = it.get("path")
                if pth:
                    k2 = f"{it.get('tweet_id', '')}_{it.get('num', '')}"
                    if k2 not in self.thumb_photos:
                        self._schedule_thumb(k2, pth)
        except Exception:
            pass

    def _on_media_change(self, _e=None):
        label = self.combo_media.get()
        mode = next((k for k, v in media_labels().items() if v == label), "all")
        save_media_mode(mode)

    def _open_full_pick_dialog(self):
        if self.busy:
            return
        try:
            con = sqlite3.connect(DB, timeout=5)
            have = {r[1] for r in con.execute("PRAGMA table_info(following)")}
            if "full_pick" not in have:
                con.execute("ALTER TABLE following ADD COLUMN full_pick INTEGER NOT NULL DEFAULT 1")
                con.commit()
            rows = con.execute("""
                SELECT f.handle, f.name, COALESCE(f.media_count,0), f.followers, f.full_pick,
                  (SELECT COUNT(*) FROM videos v WHERE v.author_handle=f.handle AND v.kind='follow'
                     AND lower(v.video_path) LIKE '%.mp4'),
                  (SELECT COUNT(*) FROM videos v WHERE v.author_handle=f.handle AND v.kind='follow'
                     AND lower(v.video_path) NOT LIKE '%.mp4')
                FROM following f WHERE f.enabled=1
                ORDER BY COALESCE(f.media_count,0) DESC, f.handle COLLATE NOCASE
            """).fetchall()
            con.close()
        except Exception as exc:
            messagebox.showerror(tr("打开失败", "Cannot open"), str(exc), parent=self)
            return

        dlg = tk.Toplevel(self)
        dlg.title(tr("选择本轮全量回填的作者（按总媒体数从多到少）",
                    "Pick authors for full backfill (most media first)"))
        dlg.configure(bg=BG)
        dlg.transient(self)
        w, h = self.S(780), self.S(580)
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        dlg.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - 20)}")
        top = tk.Frame(dlg, bg=BG)
        top.pack(fill="x", padx=self.S(12), pady=(self.S(10), self.S(6)))
        tk.Label(top, text=tr("点「选」列勾选 / 取消；按总媒体数倒序（数字是全部媒体 tweets，含图片）",
                             "Click the Pick column to toggle; sorted by total media tweets (incl. images)"),
                 bg=BG, fg=T2, font=(FONT, 8)).pack(side="left")
        summary = tk.Label(top, text="", bg=BG, fg=T1, font=(FONT, 9, "bold"))
        summary.pack(side="right")

        wrap = tk.Frame(dlg, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        wrap.pack(fill="both", expand=True, padx=self.S(12), pady=(0, self.S(8)))
        cols = ("pick", "idx", "nick", "handle", "media", "havev", "havei", "followers")
        tv = ttk.Treeview(wrap, columns=cols, show="headings", style="Treeview", selectmode="browse")
        for c, h, wpx in (("pick", tr("选", "Pick"), 46), ("idx", "#", 36), ("nick", tr("昵称", "Name"), 130),
                          ("handle", "@handle", 140), ("media", tr("总媒体数", "Media"), 80),
                          ("havev", tr("已有视频", "Videos"), 74), ("havei", tr("已有图片", "Images"), 74),
                          ("followers", tr("粉丝", "Followers"), 70)):
            tv.heading(c, text=h)
            tv.column(c, width=self.S(wpx), anchor="w" if c in ("nick", "handle") else "center")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        tv.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        state = {"rows": list(rows)}

        def refresh_summary():
            cnt = sum(1 for r in state["rows"] if r[4])
            summary.config(text=tr(f"已选 {cnt} / {len(state['rows'])} 位", f"{cnt} / {len(state['rows'])} selected"))

        for r in rows:
            tv.insert("", "end", iid=r[0], values=(
                "☑" if r[4] else "☐", "", r[1] or r[0], "@" + r[0], r[2],
                r[5], r[6], fmt_num(r[3] or 0)))

        def set_all(on):
            con = sqlite3.connect(DB, timeout=5)
            con.execute("UPDATE following SET full_pick=? WHERE enabled=1", (1 if on else 0,))
            con.commit()
            con.close()
            state["rows"] = [(r[0], r[1], r[2], r[3], 1 if on else 0, r[5], r[6]) for r in state["rows"]]
            for r in state["rows"]:
                vals = list(tv.item(r[0], "values"))
                vals[0] = "☑" if r[4] else "☐"
                tv.item(r[0], values=vals)
            refresh_summary()

        def toggle(e):
            if tv.identify_region(e.x, e.y) != "cell":
                return
            if tv.identify_column(e.x) != "#1":
                return
            iid = tv.identify_row(e.y)
            if not iid:
                return
            con = sqlite3.connect(DB, timeout=5)
            cur = con.execute("SELECT full_pick FROM following WHERE handle=?", (iid,)).fetchone()
            newv = 0 if (cur and cur[0]) else 1
            con.execute("UPDATE following SET full_pick=? WHERE handle=?", (newv, iid))
            con.commit()
            con.close()
            state["rows"] = [((r[0], r[1], r[2], r[3], newv, r[5], r[6]) if r[0] == iid else r)
                             for r in state["rows"]]
            vals = list(tv.item(iid, "values"))
            vals[0] = "☑" if newv else "☐"
            tv.item(iid, values=vals)
            refresh_summary()

        tv.bind("<Button-1>", toggle)

        bottom = tk.Frame(dlg, bg=BG)
        bottom.pack(fill="x", padx=self.S(12), pady=(0, self.S(10)))
        FlatButton(bottom, tr("全选", "Select all"), lambda: set_all(True), scale=self.scale, small=True).pack(side="left")
        FlatButton(bottom, tr("全不选", "Select none"), lambda: set_all(False), scale=self.scale,
                   small=True).pack(side="left", padx=(self.S(6), 0))

        def start():
            cnt = sum(1 for r in state["rows"] if r[4])
            if cnt == 0:
                messagebox.showinfo(tr("提示", "Note"), tr("至少勾选一位作者", "Select at least one author"), parent=dlg)
                return
            dlg.destroy()
            self.run_task(tr("关注作者全量库", "Full backfill"), [RUN, "full"])

        FlatButton(bottom, tr("取消", "Cancel"), dlg.destroy, scale=self.scale, small=True).pack(side="right")
        FlatButton(bottom, tr("▶ 开始全量回填所选", "▶ Start backfill"), start, primary=True,
                   scale=self.scale).pack(side="right", padx=(0, self.S(6)))
        refresh_summary()
        dlg.update_idletasks()

    def _on_follow_search(self, q):
        self.follow_q = q
        self._render_follow()

    def _on_liked_search(self, q):
        self.liked_q = q
        self._render_liked_videos()

    # ---------- 视频流 ----------
    def _on_feed_search(self, q):
        self.feed_q = q
        self.feed_limit = 36
        self._render_feed()

    def _on_feed_source(self, _e=None):
        self.feed_source = self._opt_code(self.combo_source.get(), self._feed_source_opts())
        self._update_feed_authors()
        self.feed_limit = 36
        self._render_feed()

    def _on_feed_author(self, _e=None):
        v = self.combo_author.get()
        self.feed_author = "all" if v == self._all_authors_label() else v
        self.feed_limit = 36
        self._render_feed()

    def _on_feed_sort(self, _e=None):
        self.feed_sort = self._opt_code(self.combo_sort.get(), self._feed_sort_opts())
        self.feed_limit = 36
        self._render_feed()

    def _on_feed_wheel(self, e):
        c = self.feed_canvas
        if c is None:
            return
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return
        if w is None:
            return
        try:
            path = str(w)
            ok = (w is c or path.startswith(str(c) + ".") or
                  (self.feed_inner is not None and
                   (w is self.feed_inner or path.startswith(str(self.feed_inner) + "."))))
            if ok:
                c.yview_scroll(int(-e.delta / 120), "units")
        except Exception:
            pass

    def _update_feed_authors(self):
        src = self.feed_source
        handles = sorted({("@" + it[3]) for it in self.all_videos
                          if it[3] and (src == "all" or
                                        (src == "like" and it[2] == "like") or
                                        (src == "follow" and it[2] == "follow"))})
        all_lbl = self._all_authors_label()
        vals = [all_lbl] + handles
        if hasattr(self, "combo_author") and self.combo_author is not None:
            self.combo_author.configure(values=vals)
            if self.feed_author != "all" and self.feed_author not in vals:
                self.feed_author = "all"
            self.combo_author.set(all_lbl if self.feed_author == "all" else self.feed_author)

    def _filtered_feed(self):
        src = self.feed_source
        auth = self.feed_author
        q = self.feed_q.strip().lower()
        out = []
        for it in self.all_videos:
            if src == "like" and it[2] != "like":
                continue
            if src == "follow" and it[2] != "follow":
                continue
            if auth != "all" and ("@" + (it[3] or "")) != auth:
                continue
            if q and q not in (it[5] or "").lower() and q not in (it[4] or "").lower() \
                    and q not in (it[3] or "").lower():
                continue
            out.append(it)
        if self.feed_sort == "old":
            out.sort(key=lambda x: x[6] or "")
        elif self.feed_sort == "author":
            out.sort(key=lambda x: x[6] or "", reverse=True)
            out.sort(key=lambda x: (x[4] or x[3] or "").lower())
        else:
            out.sort(key=lambda x: x[6] or "", reverse=True)
        return out

    def _render_feed(self):
        inner = self.feed_inner
        if inner is None:
            return
        for c in inner.winfo_children():
            c.destroy()
        self.feed_map = {}
        self.thumb_refs = {}
        items = self._filtered_feed()
        total = len(items)
        shown = min(self.feed_limit, total)
        cols = 3
        for c in range(cols):
            inner.grid_columnconfigure(c, weight=1, uniform="feed")
        for i, it in enumerate(items[:shown]):
            r, c = divmod(i, cols)
            self._feed_card(inner, it, r, c)
        rem = total - shown
        if rem > 0:
            b = FlatButton(inner, tr(f"加载更多（还剩 {rem} 个）", f"Load more ({rem} left)"), self._feed_more, scale=self.scale)
            b.grid(row=(shown + cols - 1) // cols, column=0, columnspan=cols, pady=self.S(10))
        self.feed_summary.config(
            text=tr(f"共 {total} 个媒体 · 已显示 {shown} 个" + (" · 点缩略图打开" if total else ""),
                   f"{total} items · showing {shown}" + (" · click a thumbnail to open" if total else "")))

    def _feed_more(self):
        self.feed_limit += 36
        self._render_feed()

    def _feed_card(self, parent, it, r, c):
        tid, num, kind, handle, aname, content, date, path = it
        key = f"{tid}_{num}"
        th_w, th_h = self.S(292), self.S(164)
        card = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=r, column=c, sticky="nsew", padx=self.S(6), pady=self.S(6))
        ph = tk.Frame(card, bg="#0f172a", width=th_w, height=th_h)
        ph.pack(fill="x")
        ph.pack_propagate(False)
        img_lbl = tk.Label(ph, bg="#0f172a", fg="#64748b", text="🎬",
                           font=("Segoe UI Emoji", 22))
        img_lbl.pack(expand=True)
        photo = self.thumb_photos.get(key)
        if photo is not None:
            img_lbl.config(image=photo, text="")
        else:
            self.thumb_refs.setdefault(key, []).append(img_lbl)
            self._schedule_thumb(key, path)
        title = (content or "").replace("\n", " ").strip() or tr("(无文字)", "(no text)")
        if len(title) > 60:
            title = title[:60] + "…"
        tl = tk.Label(card, text=title, bg=CARD, fg=T1, font=(FONT, 9, "bold"),
                      anchor="w", justify="left", wraplength=th_w - self.S(12))
        tl.pack(fill="x", padx=self.S(8), pady=(self.S(6), self.S(2)))
        src = tr("喜欢", "Likes") if kind == "like" else tr("关注", "Following")
        ml = tk.Label(card, text=f"{aname or handle} @{handle} · {short_time(date)} · {src}",
                      bg=CARD, fg=T3, font=(FONT, 7), anchor="w")
        ml.pack(fill="x", padx=self.S(8), pady=(0, self.S(8)))
        self.feed_map[key] = path
        full_title = (content or "").replace("\n", " ").strip()[:120] or os.path.basename(path)
        for w in (card, ph, img_lbl, tl, ml):
            try:
                w.bind("<Button-1>", lambda e, p=path, t=full_title: self._open_video(p, t))
                w.configure(cursor="hand2")
            except Exception:
                pass

    # ============ 数据渲染 ============
    def refresh_stats(self, walk=True):
        s = read_stats(walk=walk)
        if not s:
            for v in self.stat_vars.values():
                v.set("—")
            return
        self.stat_vars["total"].set(str(s["total"]))
        self.stat_vars["like"].set(str(s["like"]))
        self.stat_vars["follow"].set(str(s["follow"]))
        self.stat_vars["enabled"].set(f"{s['f_enabled']}/{s['f_total']}")
        self.stat_vars["checked"].set(f"{s['f_checked']}/{s['f_enabled']}")
        self.stat_vars["latest"].set(str(s["latest"])[:10])
        if walk:
            self.foot_hint.config(
                text=tr(f"视频 {s['total']} 个 · {s['size_gb']:.2f} GB · 喜欢 {s['like']} / 关注作者 {s['follow']} · "
                       f"已勾选 {s['f_enabled']}/{s['f_total']}",
                       f"{s['total']} videos · {s['size_gb']:.2f} GB · likes {s['like']} / following {s['follow']} · "
                       f"enabled {s['f_enabled']}/{s['f_total']}"))
        if not self.busy:
            pending = tr(f" · 待检查 {s['f_pending']} 位", f" · {s['f_pending']} pending") if s.get("f_pending") else ""
            self.head_hint.config(
                text=tr(f"关注作者已检查 {s['f_checked']}/{s['f_enabled']}{pending} · 视频 {s['total']} 个 · "
                       f"数据库 {DB}",
                       f"Following checked {s['f_checked']}/{s['f_enabled']}{pending} · {s['total']} videos · "
                       f"DB {DB}"))

    def refresh_all(self):
        self.follow_data = load_following()
        self.follow_counts = follow_video_counts()
        self.liked_authors = load_liked_authors()
        self.liked_videos = load_liked_videos()
        self.all_videos = load_all_videos()
        for d in self.follow_data:
            self._schedule_avatar(d["handle"], d["avatar_url"])
        for d in self.liked_authors:
            self._schedule_avatar(d["handle"], d["avatar_url"])
        self.refresh_stats(walk=True)
        self._render_follow()
        try:
            if self.detail_handle and self.follow_detail_wrap.winfo_ismapped():
                self._render_author_videos()
        except Exception:
            pass
        self._render_liked_videos()
        try:
            self._update_feed_authors()
            self._render_feed()
        except Exception:
            pass
        self._render_files()

    def _drop_avatar_refs(self, tree):
        for h in list(self.avatar_refs):
            keep = [r for r in self.avatar_refs[h] if r[0] is not tree]
            if keep:
                self.avatar_refs[h] = keep
            else:
                self.avatar_refs.pop(h, None)

    def _avatar_for(self, tree, handle):
        photo = self.avatar_imgs.get(handle) or self.default_avatar
        if handle not in self.avatar_imgs:
            lst = self.avatar_refs.setdefault(handle, [])
            pair = (tree, handle)
            if pair not in lst:
                lst.append(pair)
        return photo

    def _render_follow(self):
        tv = self.follow_tree
        if tv is None:
            return
        tv.delete(*tv.get_children())
        self._drop_avatar_refs(tv)
        q = self.follow_q.strip().lower()
        enabled_n = sum(1 for d in self.follow_data if d["enabled"])
        pending_n = sum(1 for d in self.follow_data if d["enabled"] and not d["last_checked"])
        self.follow_summary.config(
            text=tr(f"已勾选 {enabled_n}/{len(self.follow_data)} · 待检查 {pending_n} 位 · 点「同步」勾选 · 点「主页」开主页 · 双击作者看视频",
                   f"{enabled_n}/{len(self.follow_data)} enabled · {pending_n} pending · click Sync to toggle · click Profile to open · double-click a row for videos"))
        for d in self.follow_data:
            if q and q not in (d["name"] or "").lower() and q not in d["handle"].lower() \
                    and q not in str(d["user_id"]).lower():
                continue
            img = self._avatar_for(tv, d["handle"])
            vals = (
                tr("☑ 已勾选", "☑ On") if d["enabled"] else tr("☐ 未勾选", "☐ Off"),
                d["name"] or d["handle"], "@" + d["handle"],
                "https://x.com/" + d["handle"], self.follow_counts.get(d["handle"], 0),
                d["user_id"] or "—",
                fmt_num(d["followers"]), fmt_num(d["media_count"]),
                short_time(d["last_checked"]),
            )
            kw = {"image": img} if img is not None else {}
            tags = ([] if d["enabled"] else ["off"]) + ([] if d["last_checked"] else ["todo"])
            tv.insert("", "end", iid=d["handle"], text="", values=vals,
                      tags=tuple(tags), **kw)

    def _on_follow_click(self, e):
        tv = self.follow_tree
        if tv is None:
            return
        if tv.identify_region(e.x, e.y) != "cell":
            return
        col = tv.identify_column(e.x)
        iid = tv.identify_row(e.y)
        if not iid:
            return
        if col == "#4":  # 推特主页列：点开主页
            try:
                webbrowser.open("https://x.com/" + iid)
            except Exception:
                pass
            return
        if col != "#1":  # 同步列：勾选/取消
            return
        d = next((x for x in self.follow_data if x["handle"] == iid), None)
        if not d:
            return
        on = not bool(d["enabled"])
        d["enabled"] = 1 if on else 0
        set_follow_enabled(iid, on)
        vals = list(tv.item(iid, "values"))
        vals[0] = tr("☑ 已勾选", "☑ On") if on else tr("☐ 未勾选", "☐ Off")
        tv.item(iid, values=vals, tags=() if on else ("off",))
        self._after_toggle()

    def _on_follow_double(self, e):
        tv = self.follow_tree
        if tv is None:
            return
        if tv.identify_region(e.x, e.y) != "cell":
            return
        if tv.identify_column(e.x) == "#4":  # 主页列由单击打开浏览器
            return
        iid = tv.identify_row(e.y)
        if iid:
            self.open_author_videos(iid)

    def open_author_videos(self, handle):
        self.detail_handle = handle
        d = next((x for x in self.follow_data if x["handle"] == handle), None)
        if d:
            self.detail_title.config(text=f"{d['name'] or handle}  @{handle}")
            self.detail_sub.config(
                text=tr(f"用户 ID {d['user_id'] or '—'} · 粉丝 {fmt_num(d['followers'])} · "
                       f"媒体 {fmt_num(d['media_count'])} · 上次检查 {short_time(d['last_checked'])}",
                       f"User ID {d['user_id'] or '—'} · followers {fmt_num(d['followers'])} · "
                       f"media {fmt_num(d['media_count'])} · last checked {short_time(d['last_checked'])}"))
        # 头像
        photo = self.avatar_imgs.get(handle)
        if photo is not None:
            self.detail_avatar_lbl.config(image=photo)
            self.detail_avatar_lbl.image = photo
        else:
            self.detail_avatar_lbl.config(image="")
        self._render_author_videos()
        self.follow_list_wrap.pack_forget()
        self.follow_detail_wrap.pack(fill="both", expand=True)

    def _follow_back(self):
        self.follow_detail_wrap.pack_forget()
        self.follow_list_wrap.pack(fill="both", expand=True)

    def _open_detail_profile(self):
        if self.detail_handle:
            try:
                webbrowser.open("https://x.com/" + self.detail_handle)
            except Exception:
                pass

    def _render_author_videos(self):
        tv = self.author_video_tree
        if tv is None:
            return
        tv.delete(*tv.get_children())
        self.author_video_map = {}
        h = self.detail_handle
        if not h:
            return
        vids = load_videos("follow", h)
        if not vids:
            tv.insert("", "end", iid="empty", values=("", tr("该作者还没有下载过视频（勾选同步并点「更新推特视频」后会抓取）",
                                                             "No downloaded videos for this author yet (enable Sync and click Update videos)"), ""))
            return
        for idx, (tid, num, content, date, path, url) in enumerate(vids):
            text = (content or "").replace("\n", " ").strip() or tr("(无文字)", "(no text)")
            if len(text) > 50:
                text = text[:50] + "…"
            iid = f"a{idx}"
            self.author_video_map[iid] = path
            tv.insert("", "end", iid=iid, values=(
                short_time(date), text, os.path.basename(path)[:60]))

    def _on_author_video_double(self, _e):
        tv = self.author_video_tree
        if tv is None:
            return
        sel = tv.selection()
        if sel:
            self._open_video(self.author_video_map.get(sel[0], ""))

    def _play_selected_author_video(self):
        tv = self.author_video_tree
        if tv is None:
            return
        sel = tv.selection()
        if sel:
            self._open_video(self.author_video_map.get(sel[0], ""))
        else:
            messagebox.showinfo(tr("提示", "Note"), tr("先在列表里选中一个视频", "Select a video in the list first"), parent=self)

    def _after_toggle(self):
        enabled_n = sum(1 for d in self.follow_data if d["enabled"])
        pending_n = sum(1 for d in self.follow_data if d["enabled"] and not d["last_checked"])
        self.follow_summary.config(
            text=tr(f"已勾选 {enabled_n}/{len(self.follow_data)} · 待检查 {pending_n} 位 · 点「同步」勾选 · 点「主页」开主页 · 双击作者看视频",
                   f"{enabled_n}/{len(self.follow_data)} enabled · {pending_n} pending · click Sync to toggle · click Profile to open · double-click a row for videos"))
        self.refresh_stats(walk=False)

    def _set_all_follow(self, on):
        q = self.follow_q.strip().lower()
        for d in self.follow_data:
            if q and q not in (d["name"] or "").lower() and q not in d["handle"].lower() \
                    and q not in str(d["user_id"]).lower():
                continue
            if bool(d["enabled"]) != on:
                d["enabled"] = 1 if on else 0
                set_follow_enabled(d["handle"], on)
        self._render_follow()
        self.refresh_stats(walk=False)

    def _render_liked_videos(self):
        tv = self.video_tree
        if tv is None:
            return
        tv.delete(*tv.get_children())
        self._video_map = {}
        q = self.liked_q.strip().lower()
        total = len(self.liked_videos)
        shown = 0
        for idx, row in enumerate(self.liked_videos):
            tid, num, handle, aname, content, date, path, url = row
            author_label = f"{aname or handle} @{handle}"
            if q and q not in author_label.lower() and q not in handle.lower() \
                    and q not in (content or "").lower():
                continue
            text = (content or "").replace("\n", " ").strip() or tr("(无文字)", "(no text)")
            if len(text) > 50:
                text = text[:50] + "…"
            iid = f"v{idx}"
            self._video_map[iid] = path
            tv.insert("", "end", iid=iid, values=(
                short_time(date), author_label, text, os.path.basename(path)[:60]))
            shown += 1
        self.liked_summary.config(
            text=tr(f"共 {total} 个喜欢的视频" + (f" · 匹配 {shown} 个" if q else "") +
                   " · 按最新排序 · 双击内置播放",
                   f"{total} liked videos" + (f" · {shown} match" if q else "") +
                   " · newest first · double-click to play"))

    def _on_video_double(self, _):
        tv = self.video_tree
        if tv is None:
            return
        sel = tv.selection()
        if not sel:
            return
        self._open_video(self._video_map.get(sel[0], ""))

    def _open_selected_video(self):
        tv = self.video_tree
        if tv is None:
            return
        sel = tv.selection()
        if sel:
            self._open_video(self._video_map.get(sel[0], ""))
        else:
            messagebox.showinfo(tr("提示", "Note"), tr("先在列表里选中一个视频", "Select a video in the list first"), parent=self)

    def _render_files(self):
        tv = self.files_tree
        if tv is None:
            return
        tv.delete(*tv.get_children())
        self._file_map = {}
        rel = self.file_rel
        target = os.path.join(OUT, rel) if rel else OUT
        if not os.path.isdir(target):
            self.file_rel = rel = ""
            target = OUT
        parts = [tr("下载", "Downloads")] + ([p for p in rel.split("\\") if p] if rel else [])
        self.file_path_lbl.config(text="  ›  ".join(parts))
        self.btn_back.configure(state="normal" if rel else "disabled")
        entries = []
        try:
            for e in os.scandir(target):
                try:
                    if e.is_dir():
                        entries.append((0, e.name.lower(), e, True))
                    elif e.name.lower().endswith((".mp4", ".jpg", ".jpeg", ".png", ".webp")):
                        entries.append((1, e.name.lower(), e, False))
                except OSError:
                    pass
        except OSError:
            pass
        entries.sort()
        for idx, (_, _, e, is_dir) in enumerate(entries):
            iid = str(idx)
            self._file_map[iid] = (e.path, is_dir)
            if is_dir:
                try:
                    cnt = sum(1 for _ in os.scandir(e.path))
                except OSError:
                    cnt = 0
                tv.insert("", "end", iid=iid, values=(
                    "📁  " + e.name, tr(f"{cnt} 项", f"{cnt} items"), ""))
            else:
                try:
                    st = e.stat()
                    mt = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                    sz = f"{st.st_size / 1024 / 1024:.1f} MB"
                except OSError:
                    mt, sz = "", ""
                icon = "🖼  " if e.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) else "🎬  "
                tv.insert("", "end", iid=iid, values=(icon + e.name, sz, mt))

    def _on_file_double(self, _):
        tv = self.files_tree
        if tv is None:
            return
        sel = tv.selection()
        if not sel:
            return
        path, is_dir = self._file_map.get(sel[0], ("", False))
        if not path:
            return
        if is_dir:
            try:
                r = os.path.relpath(path, OUT)
                self.file_rel = "" if r == "." else r
            except Exception:
                pass
            self._render_files()
        else:
            self._open_video(path)

    def _dir_back(self):
        if not self.file_rel:
            return
        parent = os.path.dirname(self.file_rel)
        self.file_rel = "" if parent == "." else parent
        self._render_files()

    def _ensure_vlc(self):
        if self.vlc_mod is not None:
            return True
        vd = os.path.join(BASE, "vlc64")
        lib = os.path.join(vd, "libvlc.dll")
        if not os.path.exists(lib):
            return False
        try:
            os.add_dll_directory(vd)
            os.environ["PYTHON_VLC_LIB_PATH"] = lib
            os.environ["PYTHON_VLC_MODULE_PATH"] = os.path.join(vd, "plugins")
            import vlc as vlc_mod
            self.vlc_mod = vlc_mod
            self.vlc_instance = vlc_mod.Instance(["--no-video-title-show", "--quiet"])
            return True
        except Exception:
            self.vlc_mod = None
            self.vlc_instance = None
            return False

    def _open_video(self, path, title=None):
        if not (path and os.path.exists(path)):
            messagebox.showwarning(tr("文件不存在", "File not found"), path or "", parent=self)
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".mp4", ".m4v", ".mov", ".webm"):
            try:
                os.startfile(path)
            except Exception as exc:
                messagebox.showerror(tr("无法打开", "Cannot open"), str(exc), parent=self)
            return
        if self._ensure_vlc():
            try:
                if self.player_window is not None and self.player_window.winfo_exists():
                    self.player_window.load(path, title)
                    self.player_window.deiconify()
                    self.player_window.lift()
                    self.player_window.focus_set()
                    return
                self.player_window = PlayerWindow(self, self.vlc_mod, self.vlc_instance, path, title)
                return
            except Exception:
                pass
        try:
            os.startfile(path)
        except Exception as exc:
            messagebox.showerror(tr("无法打开", "Cannot open"), str(exc), parent=self)

    # ============ 头像 ============
    def _schedule_avatar(self, handle, url):
        if SMOKE_MODE:
            return
        h = (handle or "").lower()
        if not h or h in self.avatar_imgs or h in self._avatar_pending:
            return
        path = os.path.join(AVATAR_DIR, h + ".png")
        if os.path.exists(path):
            self._avatar_pending.add(h)
            self._avatar_ready.append(h)
            return
        if not url or Image is None:
            return
        self._avatar_pending.add(h)
        self._avatar_tasks.put((h, url))

    def _avatar_worker(self):
        while True:
            h, url = self._avatar_tasks.get()
            try:
                path = os.path.join(AVATAR_DIR, h + ".png")
                if not os.path.exists(path):
                    u = url.replace("_normal.", "_200x200.") if "_normal." in url else url
                    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=12) as r:
                        data = r.read()
                    im = Image.open(io.BytesIO(data)).convert("RGB")
                    w, hh = im.size
                    m = min(w, hh)
                    im = im.crop(((w - m) // 2, (hh - m) // 2, (w - m) // 2 + m, (hh - m) // 2 + m))
                    im = im.resize((96, 96), Image.LANCZOS)
                    os.makedirs(AVATAR_DIR, exist_ok=True)
                    im.save(path)
                self.q.put(("avatar", h))
            except Exception:
                self.q.put(("avatar_fail", h))

    def _apply_avatar(self, h):
        try:
            photo = tk.PhotoImage(file=os.path.join(AVATAR_DIR, h + ".png")).subsample(2)
            self.avatar_imgs[h] = photo
            for (tree, iid) in list(self.avatar_refs.get(h, [])):
                try:
                    if tree.winfo_exists() and tree.exists(iid):
                        tree.item(iid, image=photo)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self._avatar_pending.discard(h)

    # ============ 缩略图 ============
    def _schedule_thumb(self, key, path):
        if SMOKE_MODE:
            return
        if key in self.thumb_photos or key in self._thumb_pending:
            return
        cache = os.path.join(THUMB_DIR, key + ".jpg")
        if os.path.exists(cache) and os.path.getsize(cache) > 0:
            self._thumb_pending.add(key)
            self._thumb_ready.append(key)
            return
        self._thumb_pending.add(key)
        self._thumb_tasks.put((key, path))

    def _thumb_worker(self):
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        while True:
            key, path = self._thumb_tasks.get()
            try:
                cache = os.path.join(THUMB_DIR, key + ".jpg")
                if not (os.path.exists(cache) and os.path.getsize(cache) > 0):
                    os.makedirs(THUMB_DIR, exist_ok=True)
                    ext = os.path.splitext(path)[1].lower()
                    if ext in (".jpg", ".jpeg", ".png", ".webp"):
                        if Image is not None and ImageOps is not None:
                            im = Image.open(path).convert("RGB")
                            im = ImageOps.fit(im, (480, 270), Image.LANCZOS)
                            im.save(cache, quality=85)
                    else:
                        for ss in ("1", "0"):
                            try:
                                subprocess.run(
                                    [FFMPEG, "-nostdin", "-y", "-loglevel", "error", "-ss", ss,
                                     "-i", path, "-frames:v", "1", "-vf", "scale=480:-2",
                                     "-q:v", "4", cache],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=30, creationflags=no_win)
                            except Exception:
                                pass
                            if os.path.exists(cache) and os.path.getsize(cache) > 0:
                                break
                if os.path.exists(cache) and os.path.getsize(cache) > 0:
                    self.q.put(("thumb", key))
                else:
                    self.q.put(("thumb_fail", key))
            except Exception:
                self.q.put(("thumb_fail", key))

    def _apply_thumb(self, key):
        cache = os.path.join(THUMB_DIR, key + ".jpg")
        try:
            if Image is None or ImageTk is None or ImageOps is None:
                return
            im = Image.open(cache).convert("RGB")
            im = ImageOps.fit(im, (self.S(292), self.S(164)), Image.LANCZOS)
            photo = ImageTk.PhotoImage(im)
            self.thumb_photos[key] = photo
            try:
                self.thumb_small[key] = photo.subsample(2)
            except Exception:
                pass
            for lbl in self.thumb_refs.get(key, []):
                try:
                    if lbl.winfo_exists():
                        lbl.config(image=photo, text="")
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self._thumb_pending.discard(key)

    # ============ 日志 ============
    def _load_recent_log(self):
        try:
            with open(LOG, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()[-120:]
            self._append_log("\n".join(lines))
        except Exception:
            pass

    def _append_log(self, text):
        if not text:
            return
        lines = text.splitlines()
        self.log_lines.extend(lines)
        self.log_lines = self.log_lines[-400:]
        if self.log is not None:
            self._write_log_widget("\n".join(lines))

    def _write_log_widget(self, text, reset=False):
        if self.log is None:
            return
        self.log.configure(state="normal")
        cur = self.log.get("1.0", "end").strip()
        if reset or not cur:
            self.log.delete("1.0", "end")
        elif cur:
            self.log.insert("end", "\n")
        if text:
            self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    # ============ 任务 ============
    def _set_busy(self, busy):
        self.busy = busy
        for b in self.buttons + [self.btn_main]:
            try:
                b.set_disabled(busy)
            except Exception:
                b.configure(state="disabled" if busy else "normal")

    def _set_pill(self, text, bg, fg):
        try:
            self.status_pill.set(text, bg, fg)
        except Exception:
            pass

    def run_task(self, title, args):
        if self.busy:
            return
        self._set_busy(True)
        self._set_pill(tr("●  正在运行…", "●  Running…"), ACCENT_SOFT, ACCENT_LIGHT if IS_DARK else ACCENT_DK)
        self.head_hint.config(text=tr(f"正在执行：{title} ...", f"Running: {title} ..."))
        self._append_log(tr(f"—— 开始：{title} ——", f"--- Start: {title} ---"))
        threading.Thread(target=self._worker, args=(title, args), daemon=True).start()

    def _worker(self, title, args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1",
                   TWEETVAULT_LANG=i18n.LANG)
        cmd = [PYTHON, "-u"] + args
        if getattr(sys, "frozen", False):
            script = os.path.basename(args[0]).lower()
            exe = os.path.join(BASE, "tweetvault-login.exe" if "browser_cookies" in script
                               else "tweetvault-cli.exe")
            if os.path.exists(exe):
                cmd = [exe] + args[1:]
        try:
            p = subprocess.Popen(
                cmd, cwd=BASE, env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in p.stdout:
                self.q.put(("log", line.rstrip("\n")))
            rc = p.wait()
            self.q.put(("done", title, rc))
        except Exception as exc:
            self.q.put(("log", tr(f"启动失败：{exc}", f"Failed to start: {exc}")))
            self.q.put(("done", title, 1))

    def _drain(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._append_log(item[1])
                elif kind == "avatar":
                    self._avatar_ready.append(item[1])
                elif kind == "avatar_fail":
                    self._avatar_pending.discard(item[1])
                elif kind == "thumb":
                    self._thumb_ready.append(item[1])
                elif kind == "thumb_fail":
                    self._thumb_pending.discard(item[1])
                elif kind == "done":
                    _, title, rc = item
                    self.last_result_rc = rc
                    self._set_busy(False)
                    self.refresh_all()
                    if rc == 0:
                        self._append_log(tr(f"—— 完成：{title} ——", f"--- Done: {title} ---"))
                        self._set_pill(tr("●  空闲", "●  Idle"), SUCCESS_BG, SUCCESS_FG)
                        self.head_hint.config(
                            text=tr(f"上次完成 {datetime.datetime.now():%H:%M} · {title}",
                                   f"Last done {datetime.datetime.now():%H:%M} · {title}"))
                    else:
                        self._append_log(tr(f"—— 结束（退出码 {rc}）：{title} ——", f"--- Ended (exit code {rc}): {title} ---"))
                        self._set_pill(tr(f"●  退出码 {rc}", f"●  Exit code {rc}"), DANGER_SOFT, DANGER)
        except queue.Empty:
            pass
        # 头像分批加载，避免主线程一次卡住
        n = 0
        while self._avatar_ready and n < 8:
            h = self._avatar_ready.pop(0)
            self._apply_avatar(h)
            n += 1
        m = 0
        while self._thumb_ready and m < 4:
            k = self._thumb_ready.pop(0)
            self._apply_thumb(k)
            m += 1
        self.after(80, self._drain)

    def _toggle_theme(self):
        set_theme(not IS_DARK)
        self.cfg["theme"] = "dark" if IS_DARK else "light"
        save_cfg(self.cfg)
        self._rebuild_ui()

    def _toggle_lang(self):
        new_lang = "en" if i18n.LANG == "zh" else "zh"
        set_lang(new_lang)
        self.cfg["lang"] = new_lang
        save_cfg(self.cfg)
        self._rebuild_ui()

    def _rebuild_ui(self):
        for child in self.winfo_children():
            child.destroy()
        self.configure(bg=BG)
        self._build_all()
        self.refresh_all()
        self._set_busy(self.busy)
        if not self.busy:
            self._set_pill(tr("●  空闲", "●  Idle"), SUCCESS_BG, SUCCESS_FG)
        else:
            self._set_pill(tr("●  正在运行…", "●  Running…"), ACCENT_SOFT, ACCENT_LIGHT if IS_DARK else ACCENT_DK)
        if self.log_lines:
            self._write_log_widget("\n".join(self.log_lines[-80:]), reset=True)
        apply_window_frame(self)
        self._poll_status_once()


def main():
    app = App()
    app._set_pill(tr("●  空闲", "●  Idle"), SUCCESS_BG, SUCCESS_FG)
    app.head_hint.config(text=tr(f"已勾选同步 {sum(1 for d in app.follow_data if d['enabled'])}/"
                                f"{len(app.follow_data)} 位关注作者 · 数据库 {DB}",
                                f"Sync enabled for {sum(1 for d in app.follow_data if d['enabled'])}/"
                                f"{len(app.follow_data)} followed authors · DB {DB}"))
    app.mainloop()


if __name__ == "__main__":
    if "--smoke-ui" in sys.argv:
        app = App()
        app.withdraw()
        app.update()
        app.destroy()
        sys.exit(0)
    if "--smoke-test" in sys.argv:
        app = App()
        app.withdraw()
        app.update()
        ok_vlc = app._ensure_vlc()
        app.destroy()
        sys.exit(0 if ok_vlc else 3)
    if "--smoke-task" in sys.argv:
        import time as _time
        app = App()
        app.withdraw()
        app.update()
        app.run_task(tr("同步数据库", "Database sync"), [RUN, "sync"])
        t0 = _time.time()
        while app.busy and _time.time() - t0 < 60:
            app.update()
            _time.sleep(0.05)
        app.update()
        ok = (app.last_result_rc == 0) and any(("数据库同步" in l or "Database sync" in l) for l in app.log_lines)
        app.destroy()
        sys.exit(0 if ok else 4)
    main()
