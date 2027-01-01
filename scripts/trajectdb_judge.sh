#!/usr/bin/env bash
# One command judge route: start pinned local TrajectDB, load a folder,
# write full results JSON, stop the server. Loopback only.
# Usage: bash scripts/trajectdb_judge.sh FOLDER [OUT_JSON]
set -euo pipefail
folder="${1:?Usage: bash scripts/trajectdb_judge.sh FOLDER [OUT_JSON]}"
out="${2:-traceproof_trajectdb_results.json}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${TRAJECTDB_PORT:-4318}"
export TRAJECTDB_API_KEYS="${TRAJECTDB_API_KEYS:-admin:change_me_local_only}"
api_key="${TRAJECTDB_API_KEYS#*:}"
TRAJECTDB_PORT="$port" bash "$repo_root/scripts/start_trajectdb.sh" > /tmp/traceproof-trajectdb.log 2>&1 &
server_pid=$!
cleanup() { kill "$server_pid" 2>/dev/null || true; }
trap cleanup EXIT
for _ in $(seq 1 80); do
  if curl -fsS "http://127.0.0.1:${port}/readyz" >/dev/null 2>&1; then break; fi
  sleep 0.25
done
curl -fsS "http://127.0.0.1:${port}/readyz" >/dev/null
cd "$repo_root"
TRAJECTDB_URL="http://127.0.0.1:${port}" TRAJECTDB_API_KEY="$api_key" PYTHONPATH=src .venv/bin/python -m traceproof.trajectdb_client "$folder" --out "$out"
echo "Results written to $out"
