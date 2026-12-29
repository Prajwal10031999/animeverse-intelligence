# AnimeVerse Intelligence - one-time setup for Windows (PowerShell 5.1+).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Or double-click "Setup AnimeVerse.cmd" in the project folder.
#
# What it does (safe to run again):
#   1. Checks for uv (Python package manager); offers to install it from astral.sh if missing.
#   2. Creates backend\.venv with Python + all backend and MCP-server dependencies (uv downloads Python if needed).
#   3. Creates .env from .env.example if you do not have one yet.
#   4. Builds the web interface if Node.js is installed; otherwise uses the pre-built frontend\dist.
param(
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Ok($text) { Write-Host "    OK  $text" -ForegroundColor Green }
function Warn($text) { Write-Host "    !   $text" -ForegroundColor Yellow }

Write-Host "AnimeVerse Intelligence setup" -ForegroundColor White
Write-Host "Project folder: $Root"

# ---------------------------------------------------------------------------------------------- 1. uv
Step "Checking for uv (Python package manager)"
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
    $local = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
    if (Test-Path $local) {
        $env:Path = "$(Split-Path $local);$env:Path"
        $uv = Get-Command uv -ErrorAction SilentlyContinue
    }
}
if (-not $uv) {
    Warn "uv is not installed."
    Write-Host "    uv is the official installer from Astral (https://docs.astral.sh/uv/). It installs to your user folder."
    $answer = Read-Host "    Install uv now? (y/n)"
    if ($answer -notmatch '^[Yy]') {
        Write-Host "Setup stopped. Install uv yourself with:" -ForegroundColor Yellow
        Write-Host '    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
        exit 1
    }
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$(Join-Path $env:USERPROFILE '.local\bin');$env:Path"
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if (-not $uv) { throw "uv was installed but is not on PATH. Close this window, open a new one and run setup again." }
}
Ok ("uv " + ((& uv --version) -replace '^uv ', ''))

# ---------------------------------------------------------------------------------------------- 2. Python env
Step "Installing Python dependencies into backend\.venv (first run downloads packages; this can take a few minutes)"
Push-Location (Join-Path $Root "backend")
try {
    & uv sync --frozen
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed (exit $LASTEXITCODE). See the messages above." }
} finally {
    Pop-Location
}
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "Expected $Py after uv sync, but it does not exist." }
& $Py -c "import animeverse, wikipedia_mcp, mcp, starlette, httpx; print('    imports ok: animeverse', animeverse.__version__)"
if ($LASTEXITCODE -ne 0) { throw "The Python environment is incomplete." }
Ok "Python environment ready (backend\uv.lock records exact versions)"

# ---------------------------------------------------------------------------------------------- 3. .env
Step "Configuration"
$envFile = Join-Path $Root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $Root ".env.example") $envFile
    Ok "Created .env from .env.example (no API keys needed; AI summaries are off until you enable them)"
} else {
    Ok ".env already exists - left unchanged"
}
New-Item -ItemType Directory -Force -Path (Join-Path $Root "data") | Out-Null

# ---------------------------------------------------------------------------------------------- 4. frontend
Step "Web interface"
$dist = Join-Path $Root "frontend\dist\index.html"
$node = Get-Command node -ErrorAction SilentlyContinue
if ($SkipFrontend) {
    Warn "Skipped (-SkipFrontend)."
} elseif (-not $node) {
    if (Test-Path $dist) {
        Ok "Node.js not found - using the pre-built interface in frontend\dist (fine for normal use)."
        Write-Host "    Install Node.js 20.19+ (https://nodejs.org) only if you want to change or rebuild the interface."
    } else {
        throw "Node.js is not installed and frontend\dist is missing. Install Node.js LTS from https://nodejs.org and run setup again."
    }
} else {
    Ok ("Node.js " + (& node --version))
    Push-Location (Join-Path $Root "frontend")
    try {
        if (Test-Path "package-lock.json") { & npm ci } else { & npm install }
        if ($LASTEXITCODE -ne 0) { throw "npm install failed (exit $LASTEXITCODE)" }
        & npm run build
        if ($LASTEXITCODE -ne 0) {
            Warn "Vite build failed; trying the esbuild fallback build"
            & npm run build:esbuild
            if ($LASTEXITCODE -ne 0) { throw "Both frontend builds failed. See the messages above." }
        }
        Ok "Interface built into frontend\dist"
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Start the app:   double-click 'Start AnimeVerse.cmd'   (or: powershell -ExecutionPolicy Bypass -File scripts\run.ps1)"
Write-Host "Run all tests:   powershell -ExecutionPolicy Bypass -File scripts\test.ps1 -Live"
