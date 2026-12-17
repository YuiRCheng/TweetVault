# TweetVault（X 视频典藏）

[English](README.md) | [简体中文](README.zh-CN.md)

**TweetVault** 是一个本地运行的 X（Twitter）视频归档桌面工具：抓取你「喜欢」列表里的视频、轮询你勾选的关注作者的新视频，写入本地 SQLite 资料库，并支持离线浏览、搜索与播放。

> 原名「推特视频下载器 / X Video」。改名是为了更准确地表达功能：它不只是单次下载器，而是把你在 X 上喜欢的、关注创作者发布的视频收进本地资料库长期保存。

## 功能

- **喜欢归档**：增量抓取最新喜欢的视频，`--full` 可全量回填。
- **关注作者监控**：轮换检查关注作者（每次 25 位或全部），可按需为指定作者建立全量历史库。
- **本地资料库**：SQLite 索引推文正文、作者、日期、文件路径和原帖链接；gallery-dl archive 自动去重。
- **桌面界面**：状态看板、关注作者管理（头像、同步开关）、缩略图视频流、喜欢列表、目录浏览，以及内置播放器（python-vlc，缺库时退回系统播放器）。
- **中英双语**：界面右上角一键切换中/英文；命令行消息跟随 `TWEETVAULT_LANG`。
- **深色 / 浅色主题**：右上角切换；首次启动跟随 Windows 系统主题。
- **可移植、重隐私**：所有路径相对程序目录；cookie、浏览器配置、数据库、下载内容全部被 `.gitignore` 排除。

## 环境要求

- Windows 10/11，Python 3.10+
- [gallery-dl](https://github.com/mikf/gallery-dl)、`playwright`、`Pillow`
- 可选：`python-vlc` + VLC 3.x 运行时（内置播放器）、`ffmpeg`（视频流缩略图）

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## 快速开始

```powershell
# 1. 首次登录 X（弹出独立 Chromium 窗口，登录成功后自动关闭并写好 cookies.txt）
python browser_cookies.py login

# 2. 启动图形界面
python gui.pyw
```

首次运行会由 `.example` 模板自动生成 `config.json` / `config_follow.json`，数据默认放在 `./data/`：

```
data/
  downloads/likes/<作者>/...
  downloads/follows/<作者>/...
  tweetvault.db
  following.txt
```

运行状态文件（cookies、浏览器 profile、日志、archive、缩略图、头像、status.json）放在脚本同目录，均已排除在 git 之外。

### 命令行

```powershell
python run.py all                # 喜欢 + 轮询一批关注作者 + 同步数据库
python run.py likes [--full]     # 只抓喜欢（--full 全量回填）
python run.py follow [--all]     # 轮询关注作者（默认 25 位，--all 全部）
python run.py full               # 给勾选的作者建全量历史库
python run.py export-following   # 导出关注名单到数据库和 following.txt
python run.py sync               # 扫描已下载元数据写入数据库
python run.py status             # 查看资料库 / 关注作者概况
```

### 配置

| 环境变量 | 作用 |
| --- | --- |
| `TWEETVAULT_DATA` | 数据根目录（默认 `./data`） |
| `TWEETVAULT_LANG` | `zh` 或 `en` |
| `FFMPEG` | `ffmpeg` 可执行文件路径（不在 PATH 时使用） |

也可以在脚本同目录新建 `data_root.txt` 写入数据目录路径，替代环境变量。

语言与主题偏好保存在 `gui-config.json`；下载内容类型（全部 / 仅视频 / 仅图片）保存在 `settings.json`。

## 打包独立 EXE

```powershell
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

生成 `dist/TweetVault.exe`（图形界面）、`dist/tweetvault-cli.exe`（命令行）和 `dist/tweetvault-login.exe`（X 登录助手）。打包版会自动调用同目录的 CLI 程序。

## 项目结构

| 文件 | 作用 |
| --- | --- |
| `gui.pyw` | Tkinter 桌面界面 |
| `run.py` | 命令行：下载、监控、导出、同步、状态 |
| `browser_cookies.py` | Playwright 刷新 X cookie |
| `paths.py` | 可移植路径解析与配置模板生成 |
| `i18n.py` | 中英文消息选择 |
| `config.example.json` / `config_follow.example.json` | gallery-dl 配置模板 |

## 声明与免责声明

- **中文**：TweetVault 是非官方个人归档工具，与 X Corp. 无关。请使用自己的账号，并遵守 X 服务条款及当地法律法规和版权规定；仅保存你有权保存的内容，未经作者许可请勿二次分发或公开传播下载的媒体。本项目按 MIT 许可证「按现状」提供，不作任何担保，使用后果由使用者自行承担。
- **English**: TweetVault is an unofficial personal archiving tool, not affiliated with X Corp. Use your own account and comply with the X Terms of Service and applicable laws. Only download content you have the right to save, and do not redistribute downloaded media without permission. Provided "as is" under the MIT License without warranty; you are responsible for your own use.

## 许可证

MIT — 见 [LICENSE](LICENSE)。
