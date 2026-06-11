#!/usr/bin/env bash
# Starts the Anarchy routing backend (FastAPI :8077) and frontend (Vite :5173).
# macOS / Linux. Usage:  ./start.sh
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# venv python lives in bin/ on macOS & Linux (Scripts/ on Windows).
py="$root/backend/.venv/bin/python"
if [ ! -x "$py" ]; then
  echo "Backend venv not found at $py"
  echo "Run first:  cd backend && python3 -m venv .venv && ./.venv/bin/python -m pip install -r requirements.txt"
  exit 1
fi

echo "Starting backend on http://127.0.0.1:8077 ..."
( cd "$root/backend" && "$py" main.py ) &
backend_pid=$!

# Stop the backend whenever this script exits (Ctrl-C, frontend quit, etc.).
cleanup() { kill "$backend_pid" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

sleep 2
echo "Starting frontend on http://localhost:5173 ..."
( cd "$root/frontend" && npm run dev )
