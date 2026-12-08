#!/usr/bin/env bash
# Start the backend (port 8000) and frontend (port 5173) together. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x backend/.venv/bin/python ]; then
  echo "Setting up backend…"
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi
if [ ! -d frontend/node_modules ]; then
  echo "Installing frontend dependencies…"
  (cd frontend && npm install --no-audit --no-fund)
fi

export AI_PROVIDER="${AI_PROVIDER:-offline}"
trap 'kill 0' EXIT
(cd backend && exec .venv/bin/python -m uvicorn app:app --workers 1 --port 8000) &
(cd frontend && exec npx vite --port 5173 --strictPort) &
echo "Lead List Builder: http://localhost:5173  (API docs: http://localhost:8000/docs, AI_PROVIDER=$AI_PROVIDER)"
wait
