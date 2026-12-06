#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
python -m pip install --disable-pip-version-check --no-input -r requirements.txt
exec python -u main.py
