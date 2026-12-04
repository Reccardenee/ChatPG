# ChatPG - start the language model, the backend and the browser.
# Run this through Start ChatPG.bat. Keep the console window open while playing.
param(
  [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
$kobold = Join-Path $root "koboldcpp.exe"
$model = Join-Path $root "models\Qwen2.5-7B-Instruct-Q4_K_M.gguf"
$logDir = Join-Path $root "logs"
$pidFile = Join-Path $logDir "pids.json"
$url = "http://127.0.0.1:8000"

$children = New-Object System.Collections.ArrayList
$started = @()

function Write-Step($text) {
  Write-Host ""
  Write-Host "== $text ==" -ForegroundColor Cyan
}

function Test-Port($port) {
  $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  return [bool]$listener
}

function Wait-Url($address, $seconds) {
  $end = [datetime]::UtcNow.AddSeconds($seconds)
  while ([datetime]::UtcNow -lt $end) {
    try {
      $response = Invoke-WebRequest -Uri $address -UseBasicParsing -TimeoutSec 3
      if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) { return $true }
    } catch {
      if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -lt 500) { return $true }
    }
    Start-Sleep 1
  }
  return $false
}

function Stop-Children {
  foreach ($proc in $children) {
    if ($proc -and !$proc.HasExited) {
      try { taskkill /F /T /PID $proc.Id 2>$null | Out-Null } catch {}
    }
  }
  if (Test-Path $pidFile) { Remove-Item $pidFile -Force -ErrorAction SilentlyContinue }
}

function Start-Hidden($name, $file, $arguments, $workDir) {
  $proc = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $workDir `
    -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "$name.out.log") `
    -RedirectStandardError (Join-Path $logDir "$name.err.log")
  [void]$children.Add($proc)
  return $proc
}

if (!(Test-Path $python)) {
  Write-Host ""
  Write-Host "  ChatPG is not set up yet." -ForegroundColor Yellow
  Write-Host "  Double-click START HERE.bat first (it needs internet)."
  Write-Host ""
  Read-Host "Press Enter to close"
  exit 1
}

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# Another copy may already be running in this folder.
if (Test-Port 8000) {
  if (Wait-Url "$url/api/health" 3) {
    Write-Host ""
    Write-Host "  ChatPG is already running. Opening $url" -ForegroundColor Green
    if (!$NoBrowser) { Start-Process $url }
    Start-Sleep 2
    exit 0
  }
  Write-Host ""
  Write-Host "  Port 8000 is used by another program." -ForegroundColor Red
  Write-Host "  Close it (or run Stop ChatPG.bat) and try again."
  Read-Host "Press Enter to close"
  exit 1
}

try {
  Write-Host ""
  Write-Host "  ChatPG" -ForegroundColor White
  Write-Host "  Loading the language model. The first start takes a minute."
  Write-Host ""

  Write-Step "1/3  Language model"
  if (Test-Port 5001) {
    Write-Host "  A model server is already running on port 5001; using it."
  } elseif (!(Test-Path $kobold) -or !(Test-Path $model)) {
    throw "koboldcpp.exe or the model file is missing. Run START HERE.bat again."
  } else {
    Write-Host "  Starting koboldcpp with Qwen2.5 7B..."
    $koboldProc = Start-Hidden "koboldcpp" $kobold "--model `"$model`" --port 5001 --host 127.0.0.1" $root
    $started += $koboldProc.Id
    if (!(Wait-Url "http://127.0.0.1:5001" 300)) {
      throw "The model server did not answer within five minutes. See logs\koboldcpp.err.log."
    }
    Write-Host "  Model server ready" -ForegroundColor Green
  }

  Write-Step "2/3  Backend"
  $env:SERVE_FRONTEND = "true"
  $env:PYTHONUNBUFFERED = "1"
  Write-Host "  Starting the app..."
  $backendProc = Start-Hidden "backend" $python "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" $backend
  $started += $backendProc.Id
  if (!(Wait-Url "$url/api/health" 120)) {
    throw "The backend did not start. See logs\backend.err.log."
  }
  Write-Host "  App ready" -ForegroundColor Green

  Write-Step "3/3  Browser"
  $record = @{ backend = $backendProc.Id; koboldcpp = $(if ($started.Count -gt 1) { $started[0] } else { $null }) }
  $record | ConvertTo-Json | Set-Content -Encoding UTF8 $pidFile
  if (!$NoBrowser) {
    Write-Host "  Opening $url"
    Start-Process $url
  } else {
    Write-Host "  Open $url in your browser."
  }

  Write-Host ""
  Write-Host "  ChatPG is running." -ForegroundColor Green
  Write-Host "  Keep this window open. Press Ctrl+C or close it to stop."
  Write-Host "  Logs: $logDir"
  Write-Host ""

  while ($true) { Start-Sleep 2 }
} catch {
  Write-Host ""
  Write-Host "  START FAILED" -ForegroundColor Red
  Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
  Write-Host "  Logs: $logDir"
  Write-Host ""
  Stop-Children
  Read-Host "Press Enter to close"
  exit 1
} finally {
  Stop-Children
}
