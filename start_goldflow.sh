#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt
export DEMO_MODE=1 DEMO_PRICE_PAISE=650000 DB_PATH=gold.sqlite3
printf '\nOpen http://127.0.0.1:8000 after startup. Simulation only.\n'
exec .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
