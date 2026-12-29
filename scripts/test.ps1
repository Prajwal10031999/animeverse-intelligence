# Runs every automated check and writes a log to data\test-logs\<timestamp>.log
#
#   scripts\test.ps1            offline tests (fixtures; no internet needed)
#   scripts\test.ps1 -Live      also the LIVE tests against the real AniList, Jikan, Kitsu, MangaDex and
#                               Wikipedia (through our MCP server). Needs internet.
#   scripts\test.ps1 -SkipE2E   skip the browser tests
#
# Tests never touch your real data\animeverse.sqlite3: they use temporary databases.
param(
    [switch]$Live,
    [switch]$SkipE2E
)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { Write-Host "Run scripts\setup.ps1 first." -ForegroundColor Yellow; exit 1 }

$logDir = Join-Path $Root "data\test-logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$log = Join-Path $logDir "$stamp.log"
Start-Transcript -Path $log | Out-Null

$results = New-Object System.Collections.Generic.List[object]
function Run-Check($name, [scriptblock]$block) {
    Write-Host ""
    Write-Host "==> $name" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    $start = Get-Date
    & $block
    $code = $LASTEXITCODE
    $secs = [int]((Get-Date) - $start).TotalSeconds
    $status = "PASS"
    if ($code -ne 0) { $status = "FAIL" }
    $results.Add([pscustomobject]@{ Check = $name; Result = $status; ExitCode = $code; Seconds = $secs })
    if ($status -eq "PASS") { Write-Host "    PASS ($secs s)" -ForegroundColor Green } else { Write-Host "    FAIL exit $code" -ForegroundColor Red }
}

Write-Host "AnimeVerse test run $stamp"
& $Py --version
& uv --version
if (Get-Command node -ErrorAction SilentlyContinue) { Write-Host ("node " + (& node --version)) }

Remove-Item Env:ANIMEVERSE_LIVE_TESTS -ErrorAction SilentlyContinue

Run-Check "MCP server tests (offline, includes real stdio protocol test)" {
    Push-Location (Join-Path $Root "mcp_servers\wikipedia"); & $Py -m pytest -q; Pop-Location
}
Run-Check "Backend tests (unit, connectors, integration, real MCP client connection)" {
    Push-Location (Join-Path $Root "backend"); & $Py -m pytest -q; Pop-Location
}
Run-Check "Ruff lint (backend + MCP server)" {
    & $Py -m ruff check backend\src mcp_servers\wikipedia\src
}

$hasNode = [bool](Get-Command node -ErrorAction SilentlyContinue)
$hasModules = Test-Path (Join-Path $Root "frontend\node_modules")
if ($hasNode -and $hasModules) {
    Push-Location (Join-Path $Root "frontend")
    Run-Check "Frontend type check (tsc with real React types)" { & npm run typecheck }
    Run-Check "Frontend unit tests" { & npm test }
    Run-Check "Frontend production build (Vite)" { & npm run build }
    if (-not $SkipE2E) {
        Run-Check "Install Playwright Chromium (once)" { & npx playwright install chromium }
        $env:ANIMEVERSE_PYTHON = $Py
        Run-Check "Browser end-to-end tests (Playwright, sample-data server)" { & npm run test:e2e }
    }
    Pop-Location
} else {
    Write-Host ""
    Write-Host "Skipping frontend checks: Node.js and frontend\node_modules are needed (run setup with Node.js installed)." -ForegroundColor Yellow
}

if ($Live) {
    $env:ANIMEVERSE_LIVE_TESTS = "1"
    Run-Check "LIVE: Wikipedia MCP server against real Wikipedia" {
        Push-Location (Join-Path $Root "mcp_servers\wikipedia"); & $Py -m pytest -v tests\test_live.py; Pop-Location
    }
    Run-Check "LIVE: AniList, Jikan, Kitsu, MangaDex and Wikipedia-via-MCP from the backend" {
        Push-Location (Join-Path $Root "backend"); & $Py -m pytest -v tests\live; Pop-Location
    }
    Run-Check "LIVE: protocol smoke test - start MCP server over stdio, list tools, search, read article" {
        & $Py (Join-Path $Root "scripts\mcp_smoke.py")
    }
    Remove-Item Env:ANIMEVERSE_LIVE_TESTS -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "Summary" -ForegroundColor White
$results | Format-Table -AutoSize | Out-String | Write-Host
$failed = @($results | Where-Object { $_.Result -eq "FAIL" }).Count
Stop-Transcript | Out-Null
Write-Host "Log saved to $log"
if ($failed -gt 0) { Write-Host "$failed check(s) failed." -ForegroundColor Red; exit 1 }
Write-Host "All checks passed." -ForegroundColor Green
