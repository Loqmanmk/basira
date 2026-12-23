@echo off
rem Double-click to start Basira for the phone. Options are passed on, for example: --demo
title Basira
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
  echo uv is not installed. See README.md
  pause
  exit /b 1
)
if not exist "frontend\dist\service-worker.js" (
  echo Building the phone app, only the first time...
  call npm --prefix frontend run build
  if errorlevel 1 (
    pause
    exit /b 1
  )
)

echo Starting Basira. Keep this window open. Press Ctrl+C to stop.
uv run --project backend basira serve --wifi %*
rem Stay open, so an error can be read.
pause
