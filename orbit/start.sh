#!/usr/bin/env bash
# Orbit - start the backend and the frontend together.
set -euo pipefail
cd "$(dirname "$0")"

echo "============================================================"
echo "  Orbit - a fully local, free agentic coding harness"
echo "============================================================"

command -v python3 >/dev/null 2>&1 || { echo "[error] python3 not found. Install Python 3.10+."; exit 1; }
command -v npm     >/dev/null 2>&1 || { echo "[error] npm not found. Install Node 18+."; exit 1; }

# --- backend virtual environment -------------------------------------------
if [ ! -x ".venv/bin/python" ]; then
    echo "[setup] Creating a Python virtual environment in .venv ..."
    python3 -m venv .venv
fi
PY=".venv/bin/python"

echo "[setup] Installing backend dependencies ..."
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r backend/requirements.txt

if [ "${ORBIT_OPTIONAL:-0}" = "1" ]; then
    echo "[setup] Installing optional backend extras (playwright, trafilatura, pytest) ..."
    "$PY" -m pip install --quiet -r backend/requirements-optional.txt
fi

# --- frontend dependencies --------------------------------------------------
if [ ! -d "frontend/node_modules" ]; then
    echo "[setup] Installing frontend dependencies (this can take a minute) ..."
    ( cd frontend && npm install )
fi

# --- local config -----------------------------------------------------------
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "[setup] Created .env from .env.example."
fi

echo
echo "[run] Backend  -> http://localhost:8000   (docs at /docs)"
echo "[run] Frontend -> http://localhost:5173"
echo

"$PY" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!
cleanup() { kill "$BACKEND_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "Make sure Ollama is running:  ollama serve"
echo "Open http://localhost:5173 once the dev server prints 'ready'."
echo

( cd frontend && npm run dev )
