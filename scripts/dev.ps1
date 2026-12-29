# Development mode: backend on :8000 (new window) + Vite dev server with hot reload on :5173.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { Write-Host "Run scripts\setup.ps1 first." -ForegroundColor Yellow; exit 1 }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Write-Host "Dev mode needs Node.js (https://nodejs.org)." -ForegroundColor Yellow; exit 1 }

Start-Process powershell -ArgumentList @("-NoExit", "-Command", "Set-Location '$Root'; & '$Py' -m animeverse") | Out-Null
Set-Location (Join-Path $Root "frontend")
Write-Host "Backend starting in a new window. Vite dev server: http://127.0.0.1:5173" -ForegroundColor Cyan
& npm run dev
