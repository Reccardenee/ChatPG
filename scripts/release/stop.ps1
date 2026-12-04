# ChatPG - stop a running copy started with Start ChatPG.bat.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $root "logs\pids.json"

function Test-Port($port) {
  $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  return [bool]$listener
}

function Stop-Tree($procId) {
  if ($procId) {
    try { taskkill /F /T /PID $procId 2>$null | Out-Null } catch {}
  }
}

Write-Host ""
if (!(Test-Path $pidFile)) {
  Write-Host "  No running ChatPG process was recorded."
  if ((Test-Port 8000) -or (Test-Port 5001)) {
    Write-Host "  Something is still listening on port 8000 or 5001." -ForegroundColor Yellow
    Write-Host "  Close the ChatPG console window, or restart the computer if needed."
  }
  Write-Host ""
  exit 0
}

try {
  $record = Get-Content $pidFile -Raw | ConvertFrom-Json
} catch {
  Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
  Write-Host "  The process list was unreadable; nothing was stopped." -ForegroundColor Yellow
  Write-Host ""
  exit 1
}

Write-Host "  Stopping ChatPG..."
Stop-Tree $record.backend
Stop-Tree $record.koboldcpp
Start-Sleep 2
Remove-Item $pidFile -Force -ErrorAction SilentlyContinue

if ((Test-Port 8000) -or (Test-Port 5001)) {
  Write-Host "  One or more ports are still in use. Close the ChatPG console window." -ForegroundColor Yellow
} else {
  Write-Host "  ChatPG stopped." -ForegroundColor Green
}
Write-Host ""
