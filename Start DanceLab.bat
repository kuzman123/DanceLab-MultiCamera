@echo off
setlocal
title DanceLab Multi-Camera
cd /d "%~dp0" || exit /b 1
set "URL=http://127.0.0.1:8766/"
py -3 -c "import urllib.request as u,sys; sys.exit(0 if b'<title>DanceLab Multi-Camera' in u.urlopen('%URL%',timeout=2).read(2048) else 1)" 2>nul
if not errorlevel 1 (
    start "" "%URL%"
    exit /b 0
)
echo Starting DanceLab. Keep this window open while using the console.
py -3 control_panel.py
if errorlevel 1 pause
