#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
exec python main.py
