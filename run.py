# -*- coding: utf-8 -*-
"""TweetVault CLI - X (Twitter) like/following video downloader and local library.

Usage:
  python run.py all               # likes + one batch of followed authors + sync DB
  python run.py likes [--full]    # only liked videos (--full for full backfill)
  python run.py follow [--all]    # poll followed authors (25 per run, --all for everyone)
  python run.py full              # full media timeline for selected followed authors
  python run.py export-following  # export your following list to DB + following.txt
  python run.py sync              # scan downloaded metadata into the database
  python run.py status            # show database / following summary
Set TWEETVAULT_LANG=zh|en to choose CLI message language (default: auto).
"""
import os
import sys
import ast
import json
import queue
import re
import sqlite3
import subprocess
import threading
import time
import datetime
import urllib.parse

from i18n import t
from paths import (BASE, CONFIG_FOLLOW, CONFIG_LIKES, COOKIES, DB_PATH,
                   FOLLOW_DIR, FOLLOWING_TXT, LIKE_DIR, LOG, LOGDIR, OUT, ROOT,
                   SETTINGS_FILE, STATUS_FILE, ensure_gallery_configs)

ensure_gallery_configs()
URL_LIKES = "https://x.com/i/history/likes"
BATCH_SIZE = 25          # 每小时轮询的关注作者数
FOLLOW_RANGE = 30        # 每位作者每次只看最新 30 个媒体文件
LIKES_RANGE = 300        # 每次增量只看最新 300 条喜欢

os.makedirs(LOGDIR, exist_ok=True)
os.makedirs(OUT, exist_ok=True)


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    line = f"[{now()}] {msg}"
    try:
        print(line)
    except Exception:
        pass
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def get_media_mode():
    """全部 / 仅视频 / 仅图片（settings.json 的 media 字段：all / video / image）"""
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            m = str(json.load(f).get("media") or "all").lower()
        if m in ("all", "video", "image"):
            return m
    except Exception:
        pass
    return "all"


def effective_config(conf_path):
    """按下载内容选择生成一次性的 gallery-dl 配置（过滤视频/图片/全部）"""
    try:
        with open(conf_path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
        tw = cfg.setdefault("extractor", {}).setdefault("twitter", {})
        mode = get_media_mode()
        if mode == "video":
            tw["file-filter"] = "extension == 'mp4'"
        elif mode == "image":
            tw["file-filter"] = "extension in ('jpg','jpeg','png','webp')"
        else:
            tw.pop("file-filter", None)
        outcfg = cfg.setdefault("output", {})
        outcfg["mode"] = "term"
        outcfg["shorten"] = False
        cfg.setdefault("downloader", {})["progress"] = 0.5
        out = os.path.join(BASE, "_eff_" + os.path.basename(conf_path))
        with open(out, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        return out
    except Exception:
        return conf_path


def write_status(**kw):
    try:
        cur = {}
        if os.path.exists(STATUS_FILE):
            try:
                with open(STATUS_FILE, encoding="utf-8") as f:
                    cur = json.load(f)
            except Exception:
                cur = {}
        cur.update(kw)
        cur["updated_at"] = now()
        tmp = STATUS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False)
        os.replace(tmp, STATUS_FILE)
    except Exception:
        pass


def finish_status(task, rc):
    write_status(state="idle", stage="", done=0, total=None, current="", live=None,
                 last_task=task, last_finished=now(),
                 last_result=(t("成功", "OK") if rc == 0 else t(f"失败（退出码 {rc}）", f"Failed (exit code {rc})")))


def db():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS videos (
      tweet_id TEXT NOT NULL,
      media_num INTEGER NOT NULL DEFAULT 0,
      kind TEXT NOT NULL,
      author_handle TEXT,
      author_name TEXT,
      author_id TEXT,
      author_avatar TEXT,
      tweet_text TEXT,
      tweet_date TEXT,
      video_path TEXT,
      tweet_url TEXT,
      added_at TEXT,
      PRIMARY KEY (tweet_id, media_num)
    );
    CREATE TABLE IF NOT EXISTS following (
      handle TEXT PRIMARY KEY,
      user_id TEXT,
      name TEXT,
      followers INTEGER,
      media_count INTEGER,
      description TEXT,
      avatar_url TEXT,
      enabled INTEGER NOT NULL DEFAULT 1,
      full_pick INTEGER NOT NULL DEFAULT 1,
      last_checked TEXT,
      added_at TEXT
    );
    CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
    """)
    # 老库补列
    def _ensure_cols(table, cols):
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, ddl in cols:
            if name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
    _ensure_cols("videos", [("author_id", "TEXT"), ("author_avatar", "TEXT")])
    _ensure_cols("following", [("enabled", "INTEGER NOT NULL DEFAULT 1"), ("avatar_url", "TEXT"),
                               ("full_pick", "INTEGER NOT NULL DEFAULT 1")])
    con.commit()
    return con


def _refresh_from_edge():
    """Edge 没在运行时，从 Edge 重新导出 x.com 的 cookie 到 cookies.txt"""
    try:
        from gallery_dl import cookies as gdc, util
        cs = gdc.load_cookies(("edge", None, None, None, None))
    except Exception as exc:
        log(t(f"cookies: 读取 Edge cookie 失败（多半是 Edge 正在运行），改用无头浏览器刷新 ({type(exc).__name__})",
                  f"cookies: could not read Edge cookies (Edge is probably running), falling back to headless browser ({type(exc).__name__})"))
        return False

    wanted = []
    for c in cs:
        d = (c.domain or "").lower()
        if not (d == "x.com" or d.endswith(".x.com") or d == "twitter.com" or d.endswith(".twitter.com")):
            continue
        if not c.value:
            continue
        wanted.append(c)

    if not any(c.name == "auth_token" for c in wanted):
        log(t("cookies: Edge 里没找到 x.com 登录态 (auth_token)，改用无头浏览器刷新",
                  "cookies: no x.com auth_token in Edge, falling back to headless browser"))
        return False

    tmp = COOKIES + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fp:
        util.cookiestxt_store(fp, wanted)
    os.replace(tmp, COOKIES)
    log(t(f"cookies: 已从 Edge 刷新（{len(wanted)} 条）", f"cookies: refreshed from Edge ({len(wanted)} cookies)"))
    return True


def refresh_cookies():
    """优先从 Edge 取（Edge 关着时），否则用 Playwright 无头浏览器刷新，最后沿用 cookies.txt"""
    if _refresh_from_edge():
        return True
    try:
        import browser_cookies
        if browser_cookies.refresh_headless():
            log(t("cookies: 已通过无头浏览器刷新", "cookies: refreshed via headless browser"))
            return True
    except Exception as exc:
        log(t(f"cookies: 无头浏览器刷新失败 ({type(exc).__name__}: {exc})",
                          f"cookies: headless refresh failed ({type(exc).__name__}: {exc})"))
    log(t("cookies: 沿用现有 cookies.txt" if os.path.exists(COOKIES) else "cookies: 没有 cookies.txt，请先运行 browser_cookies.py login",
                  "cookies: reusing existing cookies.txt" if os.path.exists(COOKIES) else "cookies: no cookies.txt, run `browser_cookies.py login` first"))
    return os.path.exists(COOKIES)


def gallery(conf, args, timeout=None):
    cmd = [sys.executable, "-m", "gallery_dl", "--config", effective_config(conf)] + args
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run(cmd, cwd=BASE, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def _parse_size_bytes(s):
    m = re.match(r"\s*([\d.,]+)\s*([KMGT]?i?B)", s or "")
    if not m:
        return None
    try:
        val = float(m.group(1).replace(",", ""))
    except Exception:
        return None
    u = m.group(2).upper()
    mult = {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12,
            "KIB": 1024, "MIB": 1024 ** 2, "GIB": 1024 ** 3, "TIB": 1024 ** 4}.get(u, 1)
    return val * mult


def _fmt_rate(bps):
    try:
        bps = float(bps)
    except Exception:
        return ""
    if bps >= 1024 ** 3:
        return f"{bps / 1024 ** 3:.2f} GB/s"
    if bps >= 1024 ** 2:
        return f"{bps / 1024 ** 2:.2f} MB/s"
    if bps >= 1024:
        return f"{bps / 1024:.1f} KB/s"
    return f"{max(0.0, bps):.0f} B/s"


class LiveTracker:
    """把 gallery-dl 的实时输出转成 status.json 里的 live / recent / dl_done"""

    def __init__(self):
        self.live = None
        self.recent = []
        self.done_files = 0
        self.current_item = None
        self._last_flush = 0.0
        self._last_b = None
        self._last_t = 0.0
        self._last_speed = ""

    def on_item(self, d):
        self.current_item = d
        self.live = {
            "tweet_id": d.get("tweet_id", ""), "num": d.get("num", ""),
            "ext": d.get("ext", ""), "author": d.get("author", ""),
            "nick": d.get("nick", ""), "title": d.get("title", ""),
            "pct": None, "size": "", "speed": "",
        }
        self._last_b = None
        self._last_t = 0.0
        self._last_speed = ""
        self._flush(True)

    def on_progress(self, pct, size, speed):
        if self.live is None:
            return
        if pct is not None:
            self.live["pct"] = pct
        self.live["size"] = size
        # 自己按 ~0.4s 窗口算实时速度，代替 gallery-dl 给的整段平均速度
        now_t = time.time()
        b = _parse_size_bytes(size)
        disp = speed
        if b is not None:
            if self._last_b is not None and now_t - self._last_t >= 0.35 and b >= self._last_b:
                disp = _fmt_rate((b - self._last_b) / (now_t - self._last_t))
                self._last_b = b
                self._last_t = now_t
            elif self._last_speed:
                disp = self._last_speed
            elif self._last_b is None:
                self._last_b = b
                self._last_t = now_t
        self._last_speed = disp
        self.live["speed"] = disp
        self._flush(False)

    def on_finish(self, state, path):
        item = self.current_item or {}
        if state != "done":
            self.live = None
            self.current_item = None
            self._flush(True)
            return
        rec = {
            "tweet_id": item.get("tweet_id", ""), "num": item.get("num", ""),
            "ext": item.get("ext", ""), "author": item.get("author", ""),
            "nick": item.get("nick", ""), "title": item.get("title", ""),
            "path": path, "ok": True,
        }
        self.recent.append(rec)
        self.recent = self.recent[-12:]
        self.done_files += 1
        self.live = None
        self.current_item = None
        self._last_b = None
        self._last_speed = ""
        self._flush(True)

    def idle(self):
        self.live = None
        self.current_item = None
        self._last_b = None
        self._last_speed = ""
        self._flush(True)

    def _flush(self, force):
        now_t = time.time()
        if force or now_t - self._last_flush >= 0.4:
            write_status(live=self.live, recent=self.recent, dl_done=self.done_files)
            self._last_flush = now_t


def _handle_gdl_token(tok, tracker, lines):
    t = tok.strip()
    if not t:
        return
    if tok.startswith("XDL|"):
        try:
            parts = tok.split("|", 6)
            if len(parts) >= 7:
                _, tid, num, ext, author, nick, crepr = parts
                try:
                    title = ast.literal_eval(crepr)
                except Exception:
                    title = crepr.strip("'\"")
                if not isinstance(title, str):
                    title = str(title)
                tracker.on_item({
                    "tweet_id": tid.strip(), "num": num.strip(), "ext": ext.strip(),
                    "author": author.strip(), "nick": nick.strip(), "title": title,
                })
        except Exception:
            pass
        return
    if t.startswith("* ") or t.startswith("# "):
        state = "done" if t.startswith("* ") else "skip"
        body = t[2:].strip()
        m = re.search(r"([A-Za-z]:[\\/].*?\.(?:mp4|jpg|jpeg|png|webp))", body)
        if m:
            tracker.on_finish(state, m.group(1))
            if state == "done":
                lines.append(body)
            return
    m = re.match(r"^\s*(\d+)%\s+([\d.,]+)\s*([KMGT]?i?B)\s+([\d.,]+)\s*([KMGT]?i?B)\s*/\s*s", t)
    if m:
        tracker.on_progress(int(m.group(1)), f"{m.group(2)} {m.group(3)}",
                            f"{m.group(4)} {m.group(5)}/s")
        return
    m = re.match(r"^\s*([\d.,]+)\s*([KMGT]?i?B)\s+([\d.,]+)\s*([KMGT]?i?B)\s*/\s*s", t)
    if m:
        tracker.on_progress(None, f"{m.group(1)} {m.group(2)}",
                            f"{m.group(3)} {m.group(4)}/s")
        return
    if not t.startswith("["):
        lines.append(t)


def gallery_stream(conf, args, tracker, timeout=None):
    """流式运行 gallery-dl：实时解析进度/文件名，写 status.json；返回 (returncode, lines)"""
    cfg_path = effective_config(conf)
    cmd = [sys.executable, "-u", "-m", "gallery_dl", "--config", cfg_path,
           "--Print", "prepare:XDL|{tweet_id}|{num}|{extension}|{author[name]}|{author[nick]}|{content!r}"] + args
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    try:
        proc = subprocess.Popen(cmd, cwd=BASE, env=env,
                                stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        return 1, [t(f"启动 gallery-dl 失败: {exc}", f"Failed to start gallery-dl: {exc}")]
    fd = proc.stdout.fileno()
    q = queue.Queue()

    def _reader():
        try:
            while True:
                data = os.read(fd, 4096)
                if not data:
                    break
                q.put(data)
        finally:
            q.put(None)

    threading.Thread(target=_reader, daemon=True).start()
    lines = []
    buf = b""
    t0 = time.time()
    while True:
        try:
            data = q.get(timeout=0.2)
        except queue.Empty:
            if timeout is not None and time.time() - t0 > timeout:
                try:
                    proc.kill()
                except Exception:
                    pass
                break
            continue
        if data is None:
            break
        buf += data
        parts = re.split(rb"[\r\n]", buf)
        buf = parts.pop()
        for raw in parts:
            _handle_gdl_token(raw.decode("utf-8", "replace"), tracker, lines)
        if timeout is not None and time.time() - t0 > timeout:
            try:
                proc.kill()
            except Exception:
                pass
            break
    if buf:
        _handle_gdl_token(buf.decode("utf-8", "replace"), tracker, lines)
    try:
        rc = proc.wait(timeout=10)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        rc = 1
    return rc, lines


def log_tail(p, n=15):
    lines = (p.stdout or "").strip().splitlines()
    for line in lines[-n:]:
        log("  " + line)
    for line in (p.stderr or "").strip().splitlines()[-5:]:
        log("  [stderr] " + line)


def cmd_likes(full=False):
    args = ["--write-metadata"]
    if not full:
        args += ["--range", str(LIKES_RANGE)]
    args.append(URL_LIKES)
    write_status(stage=t("喜欢列表", "Likes"), done=0, total=None, current="", done_items=[],
                 live=None, recent=[], dl_done=0)
    log(t("喜欢列表：" + ("全量回填" if full else f"增量（最新 {LIKES_RANGE} 条）"),
              "Likes: " + ("full backfill" if full else f"incremental (latest {LIKES_RANGE})")))
    tracker = LiveTracker()
    rc, out_lines = gallery_stream(CONFIG_LIKES, args, tracker)
    for line in out_lines[-12:]:
        log("  " + line)
    tracker.idle()
    write_status(last_likes_run=now())
    log(t(f"喜欢列表结束，退出码 {rc}", f"Likes finished, exit code {rc}"))
    return rc


def _load_cookie_dict():
    from gallery_dl import util
    with open(COOKIES, encoding="utf-8") as fp:
        cs = util.cookiestxt_load(fp)
    return {c.name: c.value for c in cs}


def cmd_export_following():
    """用 twid cookie 取自己的账号 id，抓取全部关注作者，写入数据库和 关注作者.txt"""
    try:
        ck = _load_cookie_dict()
    except Exception as exc:
        log(t(f"导出关注：读 cookies.txt 失败 ({exc})", f"Export following: cannot read cookies.txt ({exc})"))
        return 1
    twid = urllib.parse.unquote(ck.get("twid", ""))
    if "=" not in twid:
        log(t("导出关注：cookies 里没有 twid，无法确定账号 id",
                  "Export following: no twid cookie, cannot determine account id"))
        return 1
    rest_id = twid.rsplit("=", 1)[-1].strip()
    if not rest_id.isdigit():
        log(t(f"导出关注：twid 格式不对: {twid[:30]}", f"Export following: unexpected twid format: {twid[:30]}"))
        return 1

    url = f"https://x.com/id:{rest_id}/following"
    log(t(f"导出关注：账号 id {rest_id}，抓取 {url}", f"Export following: account id {rest_id}, fetching {url}"))
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, "-m", "gallery_dl", "--config", effective_config(CONFIG_FOLLOW),
           "-j", url]
    p = subprocess.run(cmd, cwd=BASE, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    users = {}
    try:
        data = json.loads(p.stdout or "[]")
    except Exception:
        data = []
    for obj in data if isinstance(data, list) else []:
        if not (isinstance(obj, list) and len(obj) >= 3 and isinstance(obj[2], dict)):
            continue
        d = obj[2]
        core = d.get("core") or {}
        legacy = d.get("legacy") or {}
        handle = core.get("screen_name") or legacy.get("screen_name") or d.get("name")
        if not handle:
            continue
        bio = d.get("profile_bio") or {}
        users[handle.lower()] = {
            "handle": handle.lower(),
            "user_id": str(d.get("rest_id") or d.get("id") or ""),
            "nick": core.get("name") or legacy.get("name") or d.get("nick") or "",
            "followers": (d.get("relationship_counts") or {}).get("followers",
                                                               legacy.get("followers_count")),
            "media_count": (d.get("tweet_counts") or {}).get("media_tweets",
                                                              legacy.get("media_count")),
            "description": bio.get("description") or legacy.get("description") or "",
            "avatar_url": ((d.get("avatar") or {}).get("image_url")
                           or legacy.get("profile_image_url_https") or ""),
        }

    if not users:
        log(t("导出关注：没解析到作者，输出末尾：", "Export following: no authors parsed, tail of output:"))
        log_tail(p, 20)
        return 1

    con = db()
    ts = now()
    for handle, d in users.items():
        con.execute("""
            INSERT INTO following (handle, user_id, name, followers, media_count, description,
                                   avatar_url, added_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(handle) DO UPDATE SET
              user_id=excluded.user_id, name=excluded.name,
              followers=excluded.followers, media_count=excluded.media_count,
              description=excluded.description, avatar_url=excluded.avatar_url
        """, (handle, d["user_id"], d["nick"], d["followers"], d["media_count"],
              d["description"][:500], d["avatar_url"], ts))
    con.commit()

    lines = ["handle\tnick\tfollowers\tmedia_count"]
    for handle, d in sorted(users.items()):
        lines.append(f"{handle}\t{d['nick']}\t{d['followers']}\t{d['media_count']}")
    with open(FOLLOWING_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    write_status(last_export_run=now())

    log(t(f"导出关注：共 {len(users)} 位作者，已写入数据库和 following.txt",
                  f"Export following: {len(users)} authors written to database and following.txt"))
    return 0


def _count_mp4():
    n = 0
    exts = (".mp4", ".jpg", ".jpeg", ".png", ".webp")
    for _r, _d, fs in os.walk(OUT):
        n += sum(1 for f in fs if f.lower().endswith(exts))
    return n


def cmd_follow(all_authors=False):
    con = db()
    if all_authors:
        rows = con.execute(
            "SELECT handle FROM following WHERE enabled=1 ORDER BY last_checked ASC, handle").fetchall()
    else:
        rows = con.execute(
            "SELECT handle FROM following WHERE enabled=1 ORDER BY last_checked ASC, handle LIMIT ?",
            (BATCH_SIZE,)).fetchall()
    if not rows:
        log(t("关注监控：following 表为空，先运行 export-following",
                  "Follow monitor: following table is empty, run export-following first"))
        return 0
    total = len(rows)
    done_items = []
    tracker = LiveTracker()
    write_status(stage=t("关注作者", "Following"), done=0, total=total, current="", done_items=done_items,
                 live=None, recent=[], dl_done=0)
    log(t(f"关注监控：本轮检查 {total} 位作者", f"Follow monitor: checking {total} authors this run"))
    start_total = _count_mp4()
    fail = 0
    for idx, (handle,) in enumerate(rows, 1):
        tracker.idle()
        write_status(stage=t("关注作者", "Following"), done=idx - 1, total=total, current="@" + handle,
                     done_items=done_items, live=None)
        before = _count_mp4()
        rc, out_lines = gallery_stream(
            CONFIG_FOLLOW, ["--write-metadata", "--range", str(FOLLOW_RANGE),
                            f"https://x.com/{handle}/media"], tracker, timeout=900)
        con.execute("UPDATE following SET last_checked=? WHERE handle=?", (now(), handle))
        con.commit()
        new_n = _count_mp4() - before
        done_items.append({"handle": handle, "new": new_n, "rc": rc})
        write_status(stage=t("关注作者", "Following"), done=idx, total=total, current="@" + handle,
                     done_items=done_items, live=None)
        if rc != 0:
            fail += 1
            last = (out_lines[-1] if out_lines else "")[:120]
            log(t(f"  关注监控 [{idx}/{total}] @{handle}: 退出码 {rc} {last}",
                                  f"  Follow [{idx}/{total}] @{handle}: exit code {rc} {last}"))
        elif new_n:
            log(t(f"  关注监控 [{idx}/{total}] @{handle}: 新下载 {new_n} 个媒体",
                                      f"  Follow [{idx}/{total}] @{handle}: {new_n} new media"))
        else:
            log(t(f"  关注监控 [{idx}/{total}] @{handle}: 无新内容", f"  Follow [{idx}/{total}] @{handle}: nothing new"))
    write_status(last_follow_run=now())
    log(t(f"关注监控结束，本轮新下载 {_count_mp4() - start_total} 个媒体，失败 {fail} 位",
                  f"Follow monitor finished: {_count_mp4() - start_total} new media, {fail} authors failed"))
    return 1 if fail else 0


def cmd_follow_full():
    """给本轮选中的关注作者（full_pick=1）建全量库：抓完整个 media 时间线"""
    con = db()
    rows = con.execute(
        "SELECT handle FROM following WHERE full_pick=1 "
        "ORDER BY COALESCE(media_count,0) DESC, handle COLLATE NOCASE").fetchall()
    if not rows:
        log(t("全量库：没有勾选任何作者（full_pick=1），先在 GUI「选择全量作者」里选",
                  "Full backfill: no author selected (full_pick=1); pick authors in the GUI first"))
        return 0
    total = len(rows)
    done_items = []
    tracker = LiveTracker()
    write_status(stage=t("关注作者全量库", "Full backfill"), done=0, total=total, current="", done_items=done_items,
                 live=None, recent=[], dl_done=0)
    log(t(f"全量库：开始抓取 {total} 位关注作者的全部历史内容（按总媒体数从多到少）",
                  f"Full backfill: fetching complete history of {total} followed authors (most media first)"))
    start_total = _count_mp4()
    fail = 0
    for idx, (handle,) in enumerate(rows, 1):
        tracker.idle()
        write_status(stage=t("关注作者全量库", "Full backfill"), done=idx - 1, total=total, current="@" + handle,
                     done_items=done_items, live=None)
        before = _count_mp4()
        rc, out_lines = gallery_stream(
            CONFIG_FOLLOW, ["--write-metadata", f"https://x.com/{handle}/media"],
            tracker, timeout=None)
        con.execute("UPDATE following SET last_checked=? WHERE handle=?", (now(), handle))
        con.commit()
        new_n = _count_mp4() - before
        done_items.append({"handle": handle, "new": new_n, "rc": rc})
        write_status(stage=t("关注作者全量库", "Full backfill"), done=idx, total=total, current="@" + handle,
                     done_items=done_items, live=None)
        if rc != 0:
            fail += 1
            last = (out_lines[-1] if out_lines else "")[:120]
            log(t(f"  全量库 [{idx}/{total}] @{handle}: 退出码 {rc} {last}",
                                  f"  Backfill [{idx}/{total}] @{handle}: exit code {rc} {last}"))
        else:
            log(t(f"  全量库 [{idx}/{total}] @{handle}: 新下载 {new_n} 个媒体",
                                      f"  Backfill [{idx}/{total}] @{handle}: {new_n} new media"))
    write_status(last_follow_run=now())
    log(t(f"全量库结束，本轮新下载 {_count_mp4() - start_total} 个媒体，失败 {fail} 位",
                  f"Full backfill finished: {_count_mp4() - start_total} new media, {fail} authors failed"))
    return 1 if fail else 0


def cmd_sync():
    """扫描 下载 目录下的 metadata JSON，写入 videos 表"""
    write_status(stage=t("数据库同步", "Database sync"))
    con = db()
    n = 0
    for root, _dirs, files in os.walk(OUT):
        for fn in files:
            if not fn.endswith(".json"):
                continue
            meta_path = os.path.join(root, fn)
            try:
                with open(meta_path, encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                continue
            tweet_id = str(d.get("tweet_id") or "")
            if not tweet_id:
                continue
            author = d.get("author") or {}
            handle = author.get("name") or ""
            aname = author.get("nick") or handle
            if fn.lower().endswith(".json"):
                video_path = meta_path[:-5]
            else:
                video_path = os.path.splitext(meta_path)[0] + ".mp4"
            if not os.path.exists(video_path):
                alt = os.path.splitext(meta_path)[0] + ".mp4"
                if os.path.exists(alt):
                    video_path = alt
                else:
                    continue
            ext = os.path.splitext(video_path)[1].lower()
            if ext not in (".mp4", ".jpg", ".jpeg", ".png", ".webp"):
                continue
            rel = os.path.relpath(root, OUT)
            kind = rel.split(os.sep)[0]
            if kind in (LIKE_DIR, "喜欢"):
                kind = "like"
            elif kind in (FOLLOW_DIR, "关注"):
                kind = "follow"
            num = d.get("num")
            if num is None:
                try:
                    num = int(os.path.splitext(fn)[0].rsplit("_", 1)[-1])
                except Exception:
                    num = 0
            author_id = str(author.get("id") or "")
            author_avatar = author.get("profile_image") or ""
            con.execute("""
                INSERT INTO videos (tweet_id, media_num, kind, author_handle, author_name,
                                    author_id, author_avatar, tweet_text, tweet_date,
                                    video_path, tweet_url, added_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tweet_id, media_num) DO UPDATE SET
                  kind=excluded.kind, author_handle=excluded.author_handle,
                  author_name=excluded.author_name, author_id=excluded.author_id,
                  author_avatar=excluded.author_avatar, tweet_text=excluded.tweet_text,
                  tweet_date=excluded.tweet_date, video_path=excluded.video_path,
                  tweet_url=excluded.tweet_url
            """, (tweet_id, int(num), kind, handle, aname, author_id, author_avatar,
                  d.get("content", ""), str(d.get("date", "")),
                  video_path, f"https://x.com/{handle}/status/{tweet_id}" if handle else "",
                  now()))
            n += 1
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
    write_status(last_sync_run=now())
    log(t(f"数据库同步：本次处理 {n} 条，库内共 {total} 条视频",
                  f"Database sync: processed {n} entries, {total} total in DB"))
    return 0


def cmd_status():
    con = db()
    rows = dict(con.execute("SELECT kind, COUNT(*) FROM videos GROUP BY kind").fetchall())
    total = con.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
    latest = con.execute("SELECT MAX(tweet_date) FROM videos").fetchone()[0]
    f_total = con.execute("SELECT COUNT(*) FROM following").fetchone()[0]
    f_enabled = con.execute("SELECT COUNT(*) FROM following WHERE enabled=1").fetchone()[0]
    f_checked = con.execute("SELECT COUNT(*) FROM following WHERE last_checked IS NOT NULL").fetchone()[0]
    print(t(f"数据库: {DB_PATH}", f"Database: {DB_PATH}"))
    print(t(f"视频总数: {total}（喜欢 {rows.get('like', 0)}，关注作者 {rows.get('follow', 0)}）",
            f"Total videos: {total} (likes {rows.get('like', 0)}, following {rows.get('follow', 0)})"))
    print(t(f"最新推文日期: {latest}", f"Latest tweet date: {latest}"))
    print(t(f"关注作者: {f_total} 位，已勾选同步 {f_enabled} 位，已检查 {f_checked} 位",
            f"Following: {f_total} authors, {f_enabled} enabled, {f_checked} checked"))
    return 0


def main():
    argv = sys.argv[1:]
    mode = argv[0] if argv else "all"

    if mode == "status":
        return cmd_status()
    if mode == "sync":
        write_status(state="running", task=t("同步数据库", "Database sync"), stage=t("数据库同步", "Database sync"),
                     done=0, total=None, current="", started_at=now(), done_items=[],
                     live=None, recent=[], dl_done=0)
        try:
            rc = cmd_sync()
        except Exception:
            finish_status(t("同步数据库", "Database sync"), 1)
            raise
        finish_status(t("同步数据库", "Database sync"), rc)
        return rc

    if mode not in ("all", "likes", "follow", "full", "export-following"):
        print(__doc__)
        return 0

    task = {
        "all": t("更新推特视频", "Update videos"),
        "likes": t("全量回填「喜欢」", "Backfill likes") if "--full" in argv else t("喜欢增量", "Likes incremental"),
        "follow": t("关注作者监控", "Poll following"),
        "full": t("关注作者全量库", "Full backfill"),
        "export-following": t("导出关注名单", "Export following"),
    }[mode]
    write_status(state="running", task=task, stage=t("刷新登录态", "Refreshing login"), done=0, total=None,
                 current="", started_at=now(), done_items=[], live=None, recent=[], dl_done=0)
    try:
        refresh_cookies()
        if mode == "likes":
            rc = cmd_likes(full="--full" in argv)
            cmd_sync()
        elif mode == "follow":
            rc = cmd_follow(all_authors="--all" in argv)
            cmd_sync()
        elif mode == "full":
            rc = cmd_follow_full()
            cmd_sync()
        elif mode == "export-following":
            rc = cmd_export_following()
        else:
            rc = cmd_likes(full=False)
            if rc == 0:
                rc = cmd_follow(all_authors=False)
            if rc == 0:
                rc = cmd_sync()
    except Exception:
        finish_status(task, 1)
        raise
    finish_status(task, rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
