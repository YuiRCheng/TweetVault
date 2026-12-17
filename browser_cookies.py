# -*- coding: utf-8 -*-
"""Maintain the X login session with an isolated Playwright Chromium profile.

Usage:
  python browser_cookies.py login     # open a visible Chromium window, sign in to X once (auto-closes)
  python browser_cookies.py refresh   # headless: visit x.com and write fresh cookies.txt
  python browser_cookies.py check     # headless: verify the saved session is still valid
"""
import os
import sys
import time
import datetime

from i18n import t
from paths import BASE, BROWSER_LOG as LOG, COOKIES, LOGDIR, PROFILE

os.makedirs(LOGDIR, exist_ok=True)

LAUNCH_ARGS = ["--disable-blink-features=AutomationControlled"]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")


def log(msg):
    line = f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    try:
        print(line)
    except Exception:
        pass
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _write_cookies(playwright_cookies):
    """把 Playwright 格式的 cookie 写成 gallery-dl 能读的 Netscape cookies.txt"""
    from gallery_dl import util
    from http.cookiejar import Cookie

    out = []
    for c in playwright_cookies:
        domain = c.get("domain") or ""
        dl = domain.lower().lstrip(".")
        if not (dl == "x.com" or dl == "twitter.com" or dl.endswith(".x.com") or dl.endswith(".twitter.com")):
            continue
        value = c.get("value")
        name = c.get("name")
        if not name or not value:
            continue
        exp = c.get("expires")
        expires = None if (exp is None or exp < 0) else int(exp)
        path = c.get("path") or "/"
        out.append(Cookie(
            0, name, value, None, False, domain,
            domain.startswith("."), domain.startswith("."),
            path, False, bool(c.get("secure")), expires,
            False, None, None, {},
        ))

    if not any(c.name == "auth_token" for c in out):
        return 0

    tmp = COOKIES + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fp:
        util.cookiestxt_store(fp, out)
    os.replace(tmp, COOKIES)
    return len(out)


def _has_auth(playwright_cookies):
    return any(c.get("name") == "auth_token" and c.get("value") for c in playwright_cookies)


def cmd_login(timeout_min=10):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PROFILE, headless=False, args=LAUNCH_ARGS, user_agent=UA,
            no_viewport=True,
        )
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://x.com/login", wait_until="domcontentloaded", timeout=60000)
            log(t("已打开登录窗口：请在窗口里登录 X（扫码或账号密码），登录成功后窗口会自动关闭",
                  "Login window opened: sign in to X in the window; it closes automatically once signed in"))
            deadline = time.time() + timeout_min * 60
            ok = False
            while time.time() < deadline:
                time.sleep(2)
                try:
                    ck = ctx.cookies()
                except Exception:
                    break
                if _has_auth(ck):
                    page.wait_for_timeout(4000)
                    ck = ctx.cookies()
                    ok = True
                    break
                if not ctx.pages:
                    break
            n = _write_cookies(ctx.cookies()) if ok else 0
            log(t(f"登录{'成功' if ok else '未完成'}，已写入 {n} 条 cookie",
                  f"Login {'succeeded' if ok else 'not completed'}, wrote {n} cookies"))
            return 0 if ok else 1
        finally:
            ctx.close()


def refresh_headless():
    """无头模式验证登录态并把 cookie 写到 cookies.txt；成功返回 True"""
    from playwright.sync_api import sync_playwright
    if not os.path.isdir(PROFILE):
        return False
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PROFILE, headless=True, args=LAUNCH_ARGS, user_agent=UA,
        )
        try:
            ck = ctx.cookies()
            if not _has_auth(ck):
                return False
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://x.com/home", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(4000)
            if "login" in page.url or "flow" in page.url:
                return False
            n = _write_cookies(ctx.cookies())
            if n:
                log(t(f"无头刷新成功，已写入 {n} 条 cookie", f"Headless refresh succeeded, wrote {n} cookies"))
            return n > 0
        except Exception as exc:
            log(t(f"无头刷新失败: {type(exc).__name__}: {exc}", f"Headless refresh failed: {type(exc).__name__}: {exc}"))
            return False
        finally:
            ctx.close()


def cmd_check():
    from playwright.sync_api import sync_playwright
    if not os.path.isdir(PROFILE):
        print(t("尚未登录：没有 browser-profile", "Not signed in: no browser-profile directory"))
        return 1
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, headless=True, args=LAUNCH_ARGS, user_agent=UA)
        try:
            ck = ctx.cookies()
            auth = _has_auth(ck)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://x.com/home", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            print(f"auth_token={auth} url={page.url}")
            return 0 if (auth and "login" not in page.url) else 1
        finally:
            ctx.close()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    if mode == "login":
        return cmd_login()
    if mode == "refresh":
        ok = refresh_headless()
        print(t("刷新成功", "Refresh OK") if ok else t("刷新失败（未登录或会话过期，请运行 login）",
                                                    "Refresh failed (not signed in or session expired; run `login`)"))
        return 0 if ok else 1
    if mode == "check":
        return cmd_check()
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
