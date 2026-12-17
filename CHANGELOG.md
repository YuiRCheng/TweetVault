# Changelog

## 2.0.0 — 2026-12-17

- Renamed project to **TweetVault** for an open-source release.
- Added bilingual UI (English / Simplified Chinese) with one-click switch in the header; CLI messages follow `TWEETVAULT_LANG`.
- Added bilingual README, disclaimer and documentation.
- Removed all hard-coded local paths; everything is resolved relative to the script directory (`paths.py`), with `TWEETVAULT_DATA` / `data_root.txt` overrides.
- `config.json` / `config_follow.json` are now generated from `.example` templates on first run.
- English default folder names (`likes` / `follows`); legacy Chinese folder names are still read by the sync step.
- Dark mode polish: combobox dropdowns and listboxes follow the theme; player window strings localized.
- GUI no longer depends on a hard-coded Python path; frozen builds invoke bundled CLI helpers.
- Added `.gitignore`, `requirements.txt`, LICENSE (MIT), CI syntax check, and updated `build.ps1`.

## 1.x (local releases)

- Initial Tkinter app: likes + following monitor, SQLite library, thumbnail feed, built-in VLC player, auto light/dark theme.
