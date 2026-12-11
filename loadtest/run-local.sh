#!/usr/bin/env bash
# Start the local API (moto in-process), run the k6 redirect test against it,
# and stop the API again. Extra arguments go to k6, e.g. -e RATE=100.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${PORT:-8787}"
PYTHONPATH=src uv run python tools/local_api.py --port "$PORT" --quiet &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true' EXIT
for _ in $(seq 1 50); do
  curl -sf -o /dev/null -X OPTIONS "http://127.0.0.1:$PORT/links" && break
  sleep 0.2
done
k6 run -e API_URL="http://127.0.0.1:$PORT" "$@" loadtest/redirect.js
