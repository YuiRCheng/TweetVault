# TweetVault

[English](README.md) | [简体中文](README.zh-CN.md)

**TweetVault** is a local desktop app that archives videos from X (Twitter): it downloads videos from your **Likes** timeline and from followed authors you select, indexes them into a local SQLite library, and lets you browse, search and play everything offline.

> Former name: *X Video / 推特视频下载器*. The new name reflects what it actually does — a local vault for the X videos you care about (likes + followed creators), not just a one-shot downloader.

## Features

- **Likes archiver** — incremental fetch of the latest liked videos (or full backfill with `--full`).
- **Following monitor** — rotates through followed authors (25 per run, or all), keeping a full history library on demand.
- **Local library** — SQLite index with tweet text, author, date, path and original link; duplicate-safe via gallery-dl archive.
- **Desktop GUI** — status dashboard, following manager (avatars, enable/disable sync), thumbnail feed, liked list, file browser and a built-in player (python-vlc, falls back to the system player).
- **Bilingual** — English and Simplified Chinese UI, switchable with one click; CLI messages follow `TWEETVAULT_LANG`.
- **Dark / light theme** — toggle in the header; respects the Windows system theme on first launch.
- **Portable & private** — all paths are relative to the app folder; cookies, browser profiles, databases and downloads are excluded from git.

## Requirements

- Windows 10/11, Python 3.10+
- [gallery-dl](https://github.com/mikf/gallery-dl), `playwright`, `Pillow`
- Optional: `python-vlc` + VLC 3.x runtime (for the built-in player), `ffmpeg` (for feed thumbnails)

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## Quick start

```powershell
# 1. Sign in to X once (opens a Chromium window, auto-closes after login)
python browser_cookies.py login

# 2. Launch the GUI
python gui.pyw
```

On first run, `config.json` / `config_follow.json` are generated from the `.example` templates, and data is stored under `./data/`:

```
data/
  downloads/likes/<author>/...
  downloads/follows/<author>/...
  tweetvault.db
  following.txt
```

Runtime state (cookies, browser profile, logs, archive, thumbnails, avatars, `status.json`) lives next to the scripts and is git-ignored.

### CLI

```powershell
python run.py all                # likes + one batch of followed authors + sync DB
python run.py likes [--full]     # liked videos only (--full = full backfill)
python run.py follow [--all]     # poll followed authors (25 per run, --all = everyone)
python run.py full               # complete media timeline for selected authors
python run.py export-following   # export your following list to DB + following.txt
python run.py sync               # index downloaded metadata into SQLite
python run.py status             # show library / following summary
```

### Configuration

| Environment variable | Purpose |
| --- | --- |
| `TWEETVAULT_DATA` | Data root (default: `./data`) |
| `TWEETVAULT_LANG` | `zh` or `en` |
| `FFMPEG` | Path to `ffmpeg` if not on `PATH` |

You can also put a path in `data_root.txt` next to the scripts instead of using an environment variable.

Language and theme preferences are stored in `gui-config.json`. Media mode (all / videos only / images only) is in `settings.json`.

## Build a standalone EXE

```powershell
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

This produces `dist/TweetVault.exe` (GUI), `dist/tweetvault-cli.exe` (CLI) and `dist/tweetvault-login.exe` (X login helper). The GUI calls the CLI binaries automatically when frozen.

## Project structure

| File | Role |
| --- | --- |
| `gui.pyw` | Tkinter desktop GUI |
| `run.py` | CLI: download, monitor, export, sync, status |
| `browser_cookies.py` | Playwright helper to refresh X cookies |
| `paths.py` | Portable path resolution + config generation |
| `i18n.py` | EN/ZH message selector |
| `config.example.json` / `config_follow.example.json` | gallery-dl config templates |

## Disclaimer / 免责声明

- **English**: TweetVault is an unofficial personal archiving tool. It is not affiliated with X Corp. You must use your own account and comply with the X Terms of Service and all applicable laws. Only download content you have the right to save, and do not redistribute or publicly share downloaded media without the creator's permission. The software is provided "as is" under the MIT License, without warranty of any kind; you are solely responsible for how you use it.
- **中文**：TweetVault 是非官方个人归档工具，与 X Corp. 无关。请使用自己的账号，并遵守 X 服务条款及当地法律法规和版权规定；仅保存你有权保存的内容，未经作者许可请勿二次分发或公开传播下载的媒体。本项目按 MIT 许可证「按现状」提供，不作任何担保，使用后果由使用者自行承担。

## License

MIT — see [LICENSE](LICENSE).
