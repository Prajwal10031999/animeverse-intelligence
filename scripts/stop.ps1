# Stop every running AnimeVerse Intelligence server on this computer.
# Finds them by their command line ("python -m animeverse"), so it works even when a server is stuck or
# does not answer on the network. Its Wikipedia MCP helper processes are stopped too. Other Python programs
# are never touched.
param(
    [switch]$Quiet
)
$ErrorActionPreference = "Continue"

function Get-AnimeVerseProcesses {
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^pythonw?(\.exe)?$' -and $_.CommandLine })
    $servers = @($all | Where-Object { $_.CommandLine -match '-m\s+"?animeverse"?(\s|$)' })
    $serverIds = @($servers | ForEach-Object { $_.ProcessId })
    # the server's Wikipedia MCP helper (only children of an AnimeVerse server, never another MCP client's)
    $helpers = @($all | Where-Object {
            $_.CommandLine -match '-m\s+"?wikipedia_mcp"?' -and ($serverIds -contains $_.ParentProcessId)
        })
    $helperIds = @($helpers | ForEach-Object { $_.ProcessId })
    $grandHelpers = @($all | Where-Object { $helperIds -contains $_.ParentProcessId })
    return @($servers + $helpers + $grandHelpers)
}

$procs = Get-AnimeVerseProcesses
if ($procs.Count -eq 0) {
    if (-not $Quiet) { Write-Host "AnimeVerse is not running." -ForegroundColor Green }
    exit 0
}
foreach ($p in $procs) {
    Write-Host ("Stopping AnimeVerse process {0} ({1})" -f $p.ProcessId, $p.Name)
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
# wait until they are gone (max ~10 s)
for ($i = 0; $i -lt 20; $i++) {
    if ((Get-AnimeVerseProcesses).Count -eq 0) { break }
    Start-Sleep -Milliseconds 500
}
$left = Get-AnimeVerseProcesses
if ($left.Count -gt 0) {
    Write-Host "Some AnimeVerse processes could not be stopped. Open Task Manager, find 'Python' and end it, or restart the PC." -ForegroundColor Red
    exit 1
}
Write-Host "AnimeVerse stopped." -ForegroundColor Green
exit 0
