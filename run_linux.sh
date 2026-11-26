#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo
echo "======================================"
echo "          LOCALDROP V1 - LINUX"
echo "======================================"
echo

if [ ! -x ".venv/bin/python" ]; then
    echo "[1/3] Creating Python virtual environment..."
    if ! command -v python3 >/dev/null 2>&1; then
        echo "Python 3 is required. Install Python 3 and python3-venv first."
        exit 1
    fi
    python3 -m venv .venv
fi

echo "[2/3] Checking and installing dependencies if needed..."
if ! .venv/bin/python -c "import flask, qrcode, PyQt5" >/dev/null 2>&1; then
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
else
    echo "Dependencies are already installed."
fi

echo "[3/3] Launching LocalDrop..."
exec .venv/bin/python main.py
