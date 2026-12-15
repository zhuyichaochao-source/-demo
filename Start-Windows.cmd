@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 server.py
) else (
  python server.py
)
if errorlevel 1 (
  echo Check Python 3.10+ or open http://127.0.0.1:18762/ if BioDesk is already running.
  pause
)
