#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PORT="${PORT:-8000}"
ENABLE_LIVE_TRACKING="${ENABLE_LIVE_TRACKING:-1}"
if [[ "${1:-}" == "--no-yolo" ]]; then
  ENABLE_LIVE_TRACKING=0
fi

# Pick an existing venv, or create a local .venv inside the repo
if [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python" ]]; then
  VENV_DIR="$VIRTUAL_ENV"
elif [[ -x "$REPO_ROOT/.venv/bin/python" ]]; then
  VENV_DIR="$REPO_ROOT/.venv"
else
  echo "Creating virtual environment in .venv..."
  python3 -m venv "$REPO_ROOT/.venv"
  VENV_DIR="$REPO_ROOT/.venv"
fi

PY="$VENV_DIR/bin/python"
UVICORN="$VENV_DIR/bin/uvicorn"

# Install dependencies only on first run (or if requirements.txt changed)
STAMP="$VENV_DIR/.deps_sha256"
REQ_HASH="$(sha256sum "$REPO_ROOT/requirements.txt" 2>/dev/null | awk '{print $1}' || shasum -a 256 "$REPO_ROOT/requirements.txt" | awk '{print $1}')"
if [[ ! -f "$STAMP" || "$(cat "$STAMP")" != "$REQ_HASH" ]]; then
  echo "Installing dependencies from requirements.txt..."
  "$PY" -m pip install -r "$REPO_ROOT/requirements.txt"
  echo "$REQ_HASH" > "$STAMP"
fi

# Free port if an older server is still running
if command -v fuser >/dev/null 2>&1; then
  fuser -k "${PORT}/tcp" >/dev/null 2>&1 || true
fi

URL="http://127.0.0.1:${PORT}"
echo "Starting Indoor Asset Tracking server on ${URL} (ENABLE_LIVE_TRACKING=${ENABLE_LIVE_TRACKING})..."
ENABLE_LIVE_TRACKING="$ENABLE_LIVE_TRACKING" "$UVICORN" api.app:app --host 0.0.0.0 --port "$PORT" &
SERVER_PID=$!

trap 'echo; echo "Stopping server..."; kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true' EXIT INT TERM

# Wait for /health before opening the browser
for _ in $(seq 1 30); do
  if command -v curl >/dev/null 2>&1 && curl -sf "${URL}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 || true
fi

echo "Dashboard ready at ${URL} — press Ctrl+C to stop."
wait "$SERVER_PID"
