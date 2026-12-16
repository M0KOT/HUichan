#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "[INFO] Virtual environment not found. Creating .venv..."
    python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
fi

PORT=$(.venv/bin/python3 -c 'import tomllib; print(tomllib.load(open("config.toml", "rb"))["board"].get("port", 5566))')

echo "[INFO] Starting HUichan on http://127.0.0.1:$PORT ..."
exec .venv/bin/uvicorn main:app --host 127.0.0.1 --port "$PORT" --workers 2 --proxy-headers --forwarded-allow-ips="127.0.0.1"
