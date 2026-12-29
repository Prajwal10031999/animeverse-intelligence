#!/usr/bin/env bash
# Run every automated check (macOS / Linux). Tests use temporary databases, never data/animeverse.sqlite3.
#   ./scripts/test.sh            offline tests (fixtures; no internet needed)
#   ./scripts/test.sh --live     also the live tests against the real AniList, Jikan, Kitsu, MangaDex, Wikipedia
#   ./scripts/test.sh --skip-e2e skip the browser tests
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
[ -x "$PY" ] || { echo "Run ./scripts/setup.sh first."; exit 1; }
LIVE=0; E2E=1
for a in "$@"; do
  case "$a" in --live) LIVE=1 ;; --skip-e2e) E2E=0 ;; esac
done
mkdir -p "$ROOT/data/test-logs"
LOG="$ROOT/data/test-logs/$(date +%Y-%m-%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
FAILED=()
check() {
  local name="$1"; shift
  printf '\n==> %s\n' "$name"
  if "$@"; then echo "    PASS"; else echo "    FAIL"; FAILED+=("$name"); fi
}
unset ANIMEVERSE_LIVE_TESTS

check "MCP server tests" bash -c "cd '$ROOT/mcp_servers/wikipedia' && '$PY' -m pytest -q"
check "Backend tests" bash -c "cd '$ROOT/backend' && '$PY' -m pytest -q"
check "Ruff lint" "$PY" -m ruff check "$ROOT/backend/src" "$ROOT/mcp_servers/wikipedia/src"
if command -v npm >/dev/null 2>&1 && [ -d "$ROOT/frontend/node_modules" ]; then
  check "Frontend type check" bash -c "cd '$ROOT/frontend' && npm run typecheck"
  check "Frontend unit tests" bash -c "cd '$ROOT/frontend' && npm test"
  check "Frontend build" bash -c "cd '$ROOT/frontend' && npm run build"
  if [ "$E2E" -eq 1 ]; then
    if [ -z "${ANIMEVERSE_CHROMIUM_PATH:-}" ]; then
      check "Install Playwright Chromium (once)" bash -c "cd '$ROOT/frontend' && npx playwright install chromium"
    fi
    check "Browser end-to-end tests" bash -c "cd '$ROOT/frontend' && ANIMEVERSE_PYTHON='$PY' npm run test:e2e"
  fi
else
  echo "Skipping frontend checks: needs Node.js and frontend/node_modules (run setup with Node.js installed)."
fi
if [ "$LIVE" -eq 1 ]; then
  export ANIMEVERSE_LIVE_TESTS=1
  check "LIVE: Wikipedia MCP server" bash -c "cd '$ROOT/mcp_servers/wikipedia' && '$PY' -m pytest -v tests/test_live.py"
  check "LIVE: data sources" bash -c "cd '$ROOT/backend' && '$PY' -m pytest -v tests/live"
  check "LIVE: MCP protocol smoke test" "$PY" "$ROOT/scripts/mcp_smoke.py"
fi

echo
echo "Log saved to $LOG"
if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "${#FAILED[@]} check(s) failed: ${FAILED[*]}"
  exit 1
fi
echo "All checks passed."
