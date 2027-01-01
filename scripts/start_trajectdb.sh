#!/usr/bin/env bash
# Start local TrajectDB v1.14.2 on loopback only.
# Example:
#   TRAJECTDB_API_KEYS='admin:change_me_local_only' bash scripts/start_trajectdb.sh
# Then in another shell:
#   TRAJECTDB_URL=http://127.0.0.1:4318 TRAJECTDB_API_KEY='change_me_local_only' \
#     PYTHONPATH=src .venv/bin/python -m traceproof.trajectdb_client examples
set -euo pipefail
version="v1.14.2"
platform="linux-amd64"
archive="trajectdb-${version}-${platform}.tar.gz"
base="https://github.com/future-agi/trajectdb/releases/download/${version}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port="${TRAJECTDB_PORT:-4318}"

if [ -n "${TRACEPROOF_TRAJECTDB_HOME:-}" ]; then
  work="$TRACEPROOF_TRAJECTDB_HOME"
elif [ -x "$repo_root/.tools/trajectdb" ]; then
  # Pinned local binary already present, gitignored. Data stays beside it.
  work="$repo_root/.tools"
else
  work="$HOME/.cache/traceproof-trajectdb"
fi
mkdir -p "$work"
cd "$work"
if [ ! -x ./trajectdb ]; then
  curl -fsSL "$base/$archive" -o "$archive"
  curl -fsSL "$base/SHA256SUMS.txt" -o SHA256SUMS.txt
  awk -v name="$archive" 'NF==2 && $2==name {print; n++} END {exit n!=1}' SHA256SUMS.txt > selected.sha256
  sha256sum -c selected.sha256
  tar -xzf "$archive" trajectdb
  chmod +x trajectdb
fi
./trajectdb --version
: "${TRAJECTDB_API_KEYS:?Set TRAJECTDB_API_KEYS locally, for example admin:change_me_local_only}"
echo "TrajectDB ${version} on http://127.0.0.1:${port} data ${work}/data"
exec ./trajectdb serve --data "$work/data" --bind "127.0.0.1:${port}"
