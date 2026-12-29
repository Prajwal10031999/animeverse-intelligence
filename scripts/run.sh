#!/usr/bin/env bash
# Start AnimeVerse Intelligence on http://127.0.0.1:8000 (macOS / Linux) and open it in the browser.
# Any AnimeVerse already running is stopped first, so this always runs the current code. Ctrl+C stops it.
#   ./scripts/run.sh               start and open the browser
#   ./scripts/run.sh --no-browser  start only
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/backend/.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "AnimeVerse is not set up yet. Run ./scripts/setup.sh first."
  exit 1
fi
[ -f "$ROOT/frontend/dist/index.html" ] || echo "Warning: frontend/dist is missing - only the API will be available."

PORT="${ANIMEVERSE_PORT:-8000}"
URL="http://127.0.0.1:$PORT"
"$ROOT/scripts/stop.sh" --quiet

if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  echo "Port $PORT is used by another program. Close it, or set ANIMEVERSE_PORT=8010 in .env, then start again."
  exit 1
fi

if [ "${1:-}" != "--no-browser" ]; then
  (
    for _ in $(seq 1 60); do
      if curl -fs "$URL/api/v1/health" >/dev/null 2>&1; then
        if command -v open >/dev/null 2>&1; then open "$URL"
        elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1
        else echo "Open $URL in your browser."; fi
        break
      fi
      sleep 1
    done
  ) &
fi

echo "Starting AnimeVerse Intelligence at $URL  (Ctrl+C to stop)"
exec "$PY" -m animeverse
