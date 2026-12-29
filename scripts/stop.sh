#!/usr/bin/env bash
# Stop every running AnimeVerse server on this computer (found by its command line "python -m animeverse").
# Its Wikipedia MCP helper exits by itself when the server stops. Other Python programs are not touched.
set -uo pipefail
QUIET=0
[ "${1:-}" = "--quiet" ] && QUIET=1

pids=$(pgrep -f -- '-m animeverse( |$)' || true)
if [ -z "$pids" ]; then
  [ "$QUIET" -eq 1 ] || echo "AnimeVerse is not running."
  exit 0
fi
for pid in $pids; do
  echo "Stopping AnimeVerse process $pid"
  kill "$pid" 2>/dev/null || true
done
for _ in $(seq 1 20); do
  pgrep -f -- '-m animeverse( |$)' >/dev/null || { echo "AnimeVerse stopped."; exit 0; }
  sleep 0.5
done
for pid in $(pgrep -f -- '-m animeverse( |$)' || true); do kill -9 "$pid" 2>/dev/null || true; done
echo "AnimeVerse stopped (forced)."
