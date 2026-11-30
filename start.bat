@echo off
chcp 65001 > nul
title HUichan Server

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Virtual environment not found. Creating .venv...
    python -m venv .venv
    .venv\Scripts\pip.exe install -r requirements.txt
)

if not exist "config.toml" (
    echo [ERROR] config.toml not found! Please create it from README.md example.
    pause
    exit /b 1
)

echo [INFO] Starting HUichan on http://127.0.0.1:8000 ...
.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000 --proxy-headers

pause
