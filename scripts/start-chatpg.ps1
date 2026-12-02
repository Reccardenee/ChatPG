<#
.SYNOPSIS
  Launch all ChatPG components: backend, frontend, and optionally koboldcpp.
.DESCRIPTION
  Starts the FastAPI backend (port 8000), the Vite frontend (port 5173),
  and optionally the koboldcpp LLM server (port 5001).
  Waits for health checks and prints access URLs.
  Cleanly shuts down all processes on Ctrl+C.
.PARAMETER KoboldCpp
  Path to koboldcpp.exe. If provided, the LLM server is also started.
.PARAMETER Model
  Path to the GGUF model file for koboldcpp. Required with -KoboldCpp.
.PARAMETER SkipInstall
  Skip pip/npm install checks.
.PARAMETER SkipFrontend
  Skip starting the frontend dev server.
.PARAMETER SkipBackend
  Skip starting the backend server.
.EXAMPLE
  .\scripts\start-chatpg.ps1
  .\scripts\start-chatpg.ps1 -KoboldCpp .\koboldcpp.exe -Model .\gemma-3-4b-it-Q4_K_M.gguf
#>

param(
  [string]$KoboldCpp = "",
  [string]$Model = "",
  [switch]$SkipInstall,
  [switch]$SkipFrontend,
  [switch]$SkipBackend
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# Ensure Node.js is on PATH (PATH variables are ';'-separated lists).
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  $nodeDirs = @("C:\Program Files\nodejs") +
    ([Environment]::GetEnvironmentVariable("PATH", "Machine") -split ';') +
    ([Environment]::GetEnvironmentVariable("PATH", "User") -split ';')
  foreach ($dir in $nodeDirs) {
    if ($dir -and (Test-Path (Join-Path $dir "node.exe"))) {
      $env:Path = "$dir;$env:Path"
      break
    }
  }
}

# Prefer the backend virtualenv when present.
$venvPython = Join-Path $backendDir ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPython) { $venvPython } else { "python" }

$green = "$([char]27)[32m"
$yellow = "$([char]27)[33m"
$red = "$([char]27)[31m"
$cyan = "$([char]27)[36m"
$bold = "$([char]27)[1m"

# Registry of child processes to clean up on exit
$global:children = [System.Collections.ArrayList]@()

function Start-Prog {
  # Output goes to logs\<Name>.out.log / .err.log so crashes can be diagnosed.
  param([string]$Name, [string]$File, [string]$Arguments, [string]$WorkDir)
  $p = Start-Process -FilePath $File -ArgumentList $Arguments -WorkingDirectory $WorkDir `
    -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "$Name.out.log") `
    -RedirectStandardError (Join-Path $logDir "$Name.err.log")
  [void]$global:children.Add($p)
  return $p
}

function Invoke-Captured {
  # pip and npm write progress and notices to stderr. PowerShell 5.1 promotes any
  # stderr byte from a native command to a terminating error while
  # $ErrorActionPreference is "Stop", so the install steps must capture the
  # streams themselves and judge by exit code. Logs go to logs\<Name>.out.log
  # and logs\<Name>.err.log so a failure can be read after the fact.
  param([string]$Name, [string]$File, [string[]]$Arguments, [string]$WorkDir)
  $p = Start-Process -FilePath $File -ArgumentList $Arguments -WorkingDirectory $WorkDir `
    -NoNewWindow -Wait -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "$Name.out.log") `
    -RedirectStandardError (Join-Path $logDir "$Name.err.log")
  return $p.ExitCode
}

function Write-LogTail($name, $lines = 20) {
  $path = Join-Path $logDir "$name.err.log"
  if (Test-Path $path) {
    Get-Content $path -Tail $lines | ForEach-Object { Write-Host "    $_" }
  }
}

function Cleanup {
  Write-Host "`n$yellow`nShutting down...$([char]27)[0m"
  foreach ($p in $global:children) {
    if (!$p.HasExited) {
      try {
        $null = taskkill /F /T /PID $p.Id 2>$null
      } catch {}
    }
  }
}

function Run {
  param([string]$Name, [scriptblock]$ScriptBlock)
  Write-Host "${bold}-> $Name...$([char]27)[0m"
  & $ScriptBlock
  if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
    Write-Host "${red}FAILED: $Name$([char]27)[0m"
    Cleanup
    exit 1
  }
}

function WaitForPort($port, $timeoutSeconds = 15) {
  $end = [datetime]::UtcNow.AddSeconds($timeoutSeconds)
  while ([datetime]::UtcNow -lt $end) {
    try {
      $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port" -UseBasicParsing -TimeoutSec 2
      if ($r.StatusCode -eq 200 -or $r.StatusCode -eq 404) { return $true }
    } catch {}
    Start-Sleep 0.5
  }
  return $false
}

function WaitForHealth($url, $timeoutSeconds = 15) {
  $end = [datetime]::UtcNow.AddSeconds($timeoutSeconds)
  while ([datetime]::UtcNow -lt $end) {
    try {
      $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
      if ($r.StatusCode -eq 200) { return $true }
    } catch {}
    Start-Sleep 0.5
  }
  return $false
}

function Clear-Port($port, $name) {
  # Only processes *listening* on the port; never touch outbound connections.
  # ($PID is a read-only automatic variable, hence $procId.)
  $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($procId in $listeners) {
    if ($procId -and $procId -ne 0) {
      Write-Host "  ${yellow}Port $port ($name) in use by PID $procId -- stopping...$([char]27)[0m"
      # taskkill writes to stderr whenever the PID is already gone; under
      # $ErrorActionPreference = "Stop" that would abort the launcher.
      try { taskkill /F /T /PID $procId 2>$null | Out-Null } catch {}
      Start-Sleep 1
    }
  }
}

try { [Console]::TreatControlCAsInput = $false } catch {}

Write-Host @"

$cyan+==========================================+
|        ChatPG -- Launch Sequence          |
+==========================================+$([char]27)[0m

"@

# --- 1. Prerequisites -------------------------------------------------
Write-Host "$bold`n[1/5] Checking prerequisites...$([char]27)[0m"

Run "Python" { $v = & $python --version; Write-Host "  $v ($python)" }
Run "Node" { $v = node --version; Write-Host "  $v" }
Run "npm" { $v = npm --version; Write-Host "  v$v" }

# --- 2. Install dependencies ------------------------------------------
if (!$SkipInstall) {
  Write-Host "$bold`n[2/5] Installing dependencies...$([char]27)[0m"

  Write-Host "  ${yellow}Python packages...$([char]27)[0m"
  $pipArgs = @(
    '-m', 'pip', 'install', '-r', (Join-Path $backendDir "requirements.txt"),
    '-q', '--disable-pip-version-check'
  )
  if ((Invoke-Captured -Name "pip-install" -File $python -Arguments $pipArgs -WorkDir $backendDir) -ne 0) {
    Write-Host "  ${red}pip install failed (logs\pip-install.err.log)$([char]27)[0m"
    Write-LogTail "pip-install"
    Cleanup; exit 1
  }

  Write-Host "  ${yellow}npm packages...$([char]27)[0m"
  $npmArgs = @('install', '--silent', '--no-audit', '--no-fund')
  if ((Invoke-Captured -Name "npm-install" -File "npm.cmd" -Arguments $npmArgs -WorkDir $frontendDir) -ne 0) {
    Write-Host "  ${red}npm install failed (logs\npm-install.err.log)$([char]27)[0m"
    Write-LogTail "npm-install"
    Cleanup; exit 1
  }
}

# --- 3. Start koboldcpp (optional) ------------------------------------
if ($KoboldCpp -and (Test-Path $KoboldCpp)) {
  Write-Host "$bold`n[3/5] Starting koboldcpp on port 5001...$([char]27)[0m"
  if (!$Model -or !(Test-Path $Model)) {
    Write-Host "  ${red}Model file not found: $Model$([char]27)[0m"
    Cleanup; exit 1
  }
  Clear-Port 5001 "LLM server"
  $kargs = "--model ""$(Resolve-Path $Model)"" --port 5001"
  $kproc = Start-Prog -Name "koboldcpp" -File $KoboldCpp -Arguments $kargs -WorkDir $root

  if (WaitForHealth "http://127.0.0.1:5001" 60) {
    Write-Host "  ${green}LLM server ready$([char]27)[0m"
  } else {
    Write-Host "  ${yellow}koboldcpp health check timed out (continuing)$([char]27)[0m"
  }
} else {
  Write-Host "$bold`n[3/5] Skipping koboldcpp (use -KoboldCpp to enable)$([char]27)[0m"
  Write-Host "  ${yellow}Chat will fall back to configured LLM provider$([char]27)[0m"
}

# --- 4. Start backend -------------------------------------------------
if (!$SkipBackend) {
  Clear-Port 8000 "backend"
  Start-Sleep 2
  Write-Host "$bold`n[4/5] Starting backend on port 8000...$([char]27)[0m"
  $bproc = Start-Prog -Name "backend" -File $python -Arguments "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkDir $backendDir

  # Retry health check up to 3 times with increasing delays
  $backendReady = $false
  for ($attempt = 1; $attempt -le 3; $attempt++) {
    $timeout = 20 + ($attempt - 1) * 10
    if (WaitForHealth "http://127.0.0.1:8000/health" $timeout) {
      $backendReady = $true
      break
    }
    if ($attempt -lt 3) {
      Write-Host "  ${yellow}Backend health check attempt $attempt failed, retrying...$([char]27)[0m"
      Start-Sleep 3
    }
  }

  if ($backendReady) {
    Write-Host "  ${green}Backend ready$([char]27)[0m"
  } else {
    Write-Host "  ${red}Backend failed to start after 3 attempts (see logs\backend.err.log)$([char]27)[0m"
    Cleanup; exit 1
  }
} else {
  Write-Host "$bold`n[4/5] Skipping backend$([char]27)[0m"
}

# --- 5. Start frontend ------------------------------------------------
if (!$SkipFrontend) {
  Clear-Port 5173 "frontend"
  Write-Host "$bold`n[5/5] Starting frontend on port 5173...$([char]27)[0m"
  $fproc = Start-Prog -Name "frontend" -File "cmd.exe" -Arguments "/c npx.cmd vite --port 5173 --host 127.0.0.1" -WorkDir $frontendDir

  Start-Sleep 4
  if (WaitForPort 5173 10) {
    Write-Host "  ${green}Frontend ready$([char]27)[0m"
  } else {
    Write-Host "  ${yellow}Frontend may still be starting...$([char]27)[0m"
  }
} else {
  Write-Host "$bold`n[5/5] Skipping frontend$([char]27)[0m"
}

# --- Summary ----------------------------------------------------------
Write-Host @"

$green+==========================================+
|          All systems running             |
+==========================================+$([char]27)[0m

  ${cyan}Frontend:$([char]27)[0m    http://127.0.0.1:5173
  ${cyan}Backend:$([char]27)[0m     http://127.0.0.1:8000
  ${cyan}API docs:$([char]27)[0m    http://127.0.0.1:8000/docs
  ${cyan}Logs:$([char]27)[0m        $logDir
  ${cyan}LLM:$([char]27)[0m         http://localhost:5001 (if koboldcpp started)

${yellow}Press Ctrl+C to stop all services$([char]27)[0m
"@

# Block until Ctrl+C (skip in non-interactive mode)
if ([Environment]::UserInteractive) {
  try {
    while ($true) { Start-Sleep 1 }
  } finally {
    Cleanup
  }
}
