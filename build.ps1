# Build standalone executables with PyInstaller.
# Usage: powershell -ExecutionPolicy Bypass -File .\build.ps1
# Requires: Python 3.10+, tkinter, Pillow, pyinstaller (pip install pyinstaller pillow)

$ErrorActionPreference = 'Stop'

$root  = Split-Path -Parent $MyInvocation.MyCommand.Path
$icon  = Join-Path $root 'app.ico'
$icons = Join-Path $root 'icons'
$dist  = Join-Path $root 'dist'
$tmp   = Join-Path $root 'build_tmp'

Set-Location $root

python -m PyInstaller --noconfirm --clean --onefile --noconsole `
    --name TweetVault `
    --hidden-import vlc `
    --icon $icon `
    --add-data "$icons;icons" `
    --add-data "config.example.json;." `
    --add-data "config_follow.example.json;." `
    --distpath $dist --workpath $tmp --specpath $tmp `
    gui.pyw
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (GUI): $LASTEXITCODE" }

python -m PyInstaller --noconfirm --clean --onefile --console `
    --name tweetvault-cli `
    --distpath $dist --workpath $tmp --specpath $tmp `
    run.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (CLI): $LASTEXITCODE" }

python -m PyInstaller --noconfirm --clean --onefile --console `
    --name tweetvault-login `
    --distpath $dist --workpath $tmp --specpath $tmp `
    browser_cookies.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (login): $LASTEXITCODE" }

Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host ("Built: " + (Join-Path $dist 'TweetVault.exe'))
