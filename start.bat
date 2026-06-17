@echo off
rem FormulaBase launcher - double-click to start
cd /d "%~dp0"
if not exist app\main.py (
  echo This start.bat must sit next to the "app" and "web" folders.
  echo Current folder: %cd%
  pause
  exit /b 1
)
echo Starting FormulaBase at http://127.0.0.1:8030  (close this window or press Ctrl+C to stop)
start "" "http://127.0.0.1:8030"
python -m uvicorn app.main:app --port 8030
pause
