@echo off
chcp 65001 > nul
title HUichan Server

cd /d "%~dp0"


if exist ".venv\Scripts\python.exe" (
    call .venv\Scripts\activate.bat
)

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Virtual environment not found. Creating .venv...
    python -m venv .venv
    .venv\Scripts\python.exe -pip install -r requirements.txt
    echo [INFO] PEPE3APYCTI BATHIK.
    pause
    exit /b 1

)


echo [INFO] Starting HUichan on http://127.0.0.1:8000 ...
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --proxy-headers

pause
