#!/usr/bin/env bash
# AnimeVerse Intelligence - one-time setup for macOS and Linux (safe to run again).
#   ./scripts/setup.sh            install everything
#   ./scripts/setup.sh --yes      also install uv without asking, if it is missing
#
# 1. Checks for uv (Python package manager; it downloads a suitable Python by itself).
# 2. Installs the backend + Wikipedia MCP server into backend/.venv from the lockfile.
# 3. Creates .env from .env.example if missing.
# 4. Builds the web interface if Node.js is installed; otherwise uses the pre-built frontend/dist.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
YES=0
[ "${1:-}" = "--yes" ] && YES=1

step() { printf '\n==> %s\n' "$1"; }
ok() { printf '    OK  %s\n' "$1"; }
warn() { printf '    !   %s\n' "$1"; }

echo "AnimeVerse Intelligence setup"
echo "Project folder: $ROOT"

step "Checking for uv (Python package manager)"
if ! command -v uv >/dev/null 2>&1 && [ -x "$HOME/.local/bin/uv" ]; then
  export PATH="$HOME/.local/bin:$PATH"
fi
if ! command -v uv >/dev/null 2>&1; then
  warn "uv is not installed. It is the official installer from Astral: https://docs.astral.sh/uv/"
  if [ "$YES" -ne 1 ]; then
    read -r -p "    Install uv now? (y/n) " answer
    case "$answer" in [Yy]*) ;; *)
      echo "Setup stopped. Install uv with:  curl -LsSf https://astral.sh/uv/install.sh | sh"
      exit 1 ;;
    esac
  fi
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || { echo "uv installed but not on PATH. Open a new terminal and run setup again."; exit 1; }
fi
ok "$(uv --version)"

step "Installing Python dependencies into backend/.venv (first run downloads packages)"
(cd "$ROOT/backend" && uv sync --frozen)
"$ROOT/backend/.venv/bin/python" -c "import animeverse, wikipedia_mcp, mcp, starlette, httpx; print('    imports ok: animeverse', animeverse.__version__)"
ok "Python environment ready"

step "Configuration"
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  ok "Created .env from .env.example (no API keys needed)"
else
  ok ".env already exists - left unchanged"
fi
mkdir -p "$ROOT/data"

step "Web interface"
if command -v npm >/dev/null 2>&1; then
  ok "Node.js $(node --version)"
  (
    cd "$ROOT/frontend"
    npm ci --no-audit --no-fund
    npm run build || { warn "Vite build failed; trying the esbuild fallback"; npm run build:esbuild; }
  )
  ok "Interface built into frontend/dist"
elif [ -f "$ROOT/frontend/dist/index.html" ]; then
  ok "Node.js not found - using the pre-built interface in frontend/dist (fine for normal use)"
else
  echo "Node.js is not installed and frontend/dist is missing. Install Node.js 20.19+ and run setup again."
  exit 1
fi

printf '\nSetup complete.\nStart the app:  ./scripts/run.sh\nRun the tests:  ./scripts/test.sh\n'
