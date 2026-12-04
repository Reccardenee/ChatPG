<#
.SYNOPSIS
  Build the user-guide screenshots against an isolated demo database.

.DESCRIPTION
  Starts three throwaway processes on dedicated ports, seeds backend/demo.db,
  drives the UI with Playwright and writes PNGs to docs/images/user-guide/.

    stub LLM   127.0.0.1:5099  (scripts/demo/stub_llm.py)
    backend    127.0.0.1:8775  (backend/demo.db)
    frontend   127.0.0.1:5175

  backend/are.db is never opened.  Everything is stopped on exit.
#>
param(
  [switch]$SkipSeed,
  [switch]$KeepRunning
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"
$python = Join-Path $backendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
  throw "Backend interpreter not found at $python"
}

function Wait-ForUrl([string]$url, [int]$seconds = 90) {
  $deadline = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $deadline) {
    try {
      $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
      if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) { return }
    } catch {
      # not ready yet
    }
    Start-Sleep -Milliseconds 500
  }
  throw "Timed out waiting for $url"
}

function Test-PortFree([int]$port) {
  $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  return -not $listeners
}

foreach ($port in 5099, 8775, 5175) {
  if (-not (Test-PortFree $port)) {
    throw "Port $port is already in use. Stop the process listening on it and retry."
  }
}

$processes = @()

function Start-ServiceProcess([string]$file, [string[]]$arguments, [string]$workdir, [string]$logName) {
  $logDir = Join-Path $root "logs"
  New-Item -ItemType Directory -Force -Path $logDir | Out-Null
  $stdout = Join-Path $logDir "$logName.out.log"
  $stderr = Join-Path $logDir "$logName.err.log"
  $process = Start-Process -FilePath $file -ArgumentList $arguments `
    -WorkingDirectory $workdir -PassThru -NoNewWindow `
    -RedirectStandardOutput $stdout -RedirectStandardError $stderr
  $script:processes += $process
  return $process
}

try {
  if (-not $SkipSeed) {
    Write-Host "Seeding demo database..."
    & $python (Join-Path $root "scripts\demo\seed_demo.py")
    if ($LASTEXITCODE -ne 0) { throw "Demo seed failed" }
  }

  Write-Host "Starting stub LLM on 5099..."
  Start-ServiceProcess $python @("scripts/demo/stub_llm.py") $root "guide-stub" | Out-Null

  Write-Host "Starting demo backend on 8775..."
  $env:DATABASE_URL = "sqlite:///./demo.db"
  $env:KOBOLDCPP_BASE_URL = "http://127.0.0.1:5099"
  $env:LLM_PROVIDER = "koboldcpp"
  Start-ServiceProcess $python @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8775") $backendDir "guide-backend" | Out-Null

  Write-Host "Starting frontend on 5175..."
  $env:BACKEND_URL = "http://127.0.0.1:8775"
  Start-ServiceProcess "npm.cmd" @("run", "dev", "--", "--host", "127.0.0.1", "--port", "5175", "--strictPort") $frontendDir "guide-frontend" | Out-Null

  Wait-ForUrl "http://127.0.0.1:5099/v1/models" 30
  Wait-ForUrl "http://127.0.0.1:8775/health" 90
  Wait-ForUrl "http://127.0.0.1:5175" 90

  Write-Host "Capturing screenshots..."
  Push-Location $frontendDir
  try {
    & node "scripts/capture-guide.mjs" "--web" "http://127.0.0.1:5175" "--out" (Join-Path $root "docs\images\user-guide")
    if ($LASTEXITCODE -ne 0) { throw "Screenshot capture failed" }
  } finally {
    Pop-Location
  }
} finally {
  if ($KeepRunning) {
    Write-Host "Leaving demo stack running (ports 5099/8775/5175)."
  } else {
    foreach ($process in $processes) {
      if ($process -and -not $process.HasExited) {
        & taskkill /PID $process.Id /T /F 2>$null | Out-Null
      }
    }
  }
}
