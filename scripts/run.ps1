# Start AnimeVerse Intelligence on http://127.0.0.1:8000 and open it in the default browser.
# Any AnimeVerse already running (for example an older version after an update) is stopped first, so this
# always runs the current code. Stop it with Ctrl+C or by closing this window.
# A log of this launcher is written to data\logs\launcher.log; the server logs to data\logs\server.log.
param(
    [switch]$NoBrowser
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$logDir = Join-Path $Root "data\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
try { Start-Transcript -Path (Join-Path $logDir "launcher.log") -Append | Out-Null } catch { }

$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Host "AnimeVerse is not set up yet. Run 'Setup AnimeVerse.cmd' (scripts\setup.ps1) first." -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path (Join-Path $Root "frontend\dist\index.html"))) {
    Write-Host "Warning: frontend\dist is missing - only the API will be available. Run setup again." -ForegroundColor Yellow
}

$port = 8000
if ($env:ANIMEVERSE_PORT) { $port = [int]$env:ANIMEVERSE_PORT }
$url = "http://127.0.0.1:$port"
$current = ((& $Py -c "import animeverse; print(animeverse.__version__)" 2>$null) | Out-String).Trim()
Write-Host ("[{0}] launcher: AnimeVerse {1}, port {2}" -f (Get-Date -Format s), $current, $port)

# 1. Stop any AnimeVerse that is already running (by process, not by network - works even if it is stuck).
& (Join-Path $PSScriptRoot "stop.ps1") -Quiet
if ($LASTEXITCODE -ne 0) { exit 1 }

# 2. Is the port free now?
$busy = $null
try { $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue } catch { }
if ($busy) {
    $owners = ($busy | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object {
            $p = Get-Process -Id $_ -ErrorAction SilentlyContinue
            if ($p) { "$($p.ProcessName) (id $_)" } else { "id $_" }
        }) -join ", "
    Write-Host "Port $port is still used by: $owners" -ForegroundColor Yellow
    Write-Host "Close that program, or set ANIMEVERSE_PORT=8010 in .env, then start again." -ForegroundColor Yellow
    exit 1
}

# 3. Open the browser once the new server answers its health check.
if (-not $NoBrowser) {
    Start-Job -ArgumentList $url -ScriptBlock {
        param($u)
        for ($i = 0; $i -lt 60; $i++) {
            try {
                Invoke-WebRequest "$u/api/v1/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
                Start-Process $u
                break
            } catch {
                Start-Sleep -Seconds 1
            }
        }
    } | Out-Null
}

Write-Host "Starting AnimeVerse Intelligence $current at $url  (close this window or press Ctrl+C to stop)" -ForegroundColor Cyan
try { Stop-Transcript | Out-Null } catch { }
& $Py -m animeverse
