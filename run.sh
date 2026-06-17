#!/usr/bin/env bash
# FormulaBase — one-command setup and launch (macOS / Linux)
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}

echo "FormulaBase ─ setup & launch"
echo "----------------------------"

if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3.10+ is required but '$PY' was not found." >&2
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "• Creating virtual environment (.venv)…"
  "$PY" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "• Installing dependencies…"
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

echo "• Seeding demo database…"
python -m app.seed

echo ""
echo "✓ Ready. Opening http://127.0.0.1:8000  (press Ctrl+C to stop)"
echo ""
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
