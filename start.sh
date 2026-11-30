#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "[INFO] Virtual environment not found. Creating .venv..."
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
fi

if [ ! -f "config.toml" ]; then
    echo "[ERROR] config.toml not found! Please create it from README.md example."
    exit 1
fi

echo "[INFO] Starting HUichan on http://127.0.0.1:8000 ..."
exec .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips="127.0.0.1"
