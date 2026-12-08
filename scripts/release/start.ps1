# ChatPG - start the language model, the backend and the browser.
# Run this through Start ChatPG.bat. Keep the console window open while playing.
#
# The model server uses an NVIDIA GPU when one is present: the script asks
# nvidia-smi how much VRAM the card has and offloads as many transformer
# layers as fit. If the GPU start fails it retries with fewer layers and
# finally falls back to the CPU, so the app still starts on any machine.
param(
  [switch]$NoBrowser,
  [switch]$SmokeTest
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

# KoboldCpp counts 29 offloadable blocks for Qwen2.5-7B (28 transformer
# layers plus the output layer). The app budgets 4096 prompt tokens plus up
# to 1024 reply tokens, so 8192 leaves room for long sessions.
$modelLayers = 29
$contextSize = 8192

$children = New-Object System.Collections.ArrayList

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

function Wait-Model($process, $seconds) {
  # Like Wait-Url, but stops early when the model server has already died
  # (usually an out-of-memory GPU start) instead of waiting the full timeout.
  $end = [datetime]::UtcNow.AddSeconds($seconds)
  while ([datetime]::UtcNow -lt $end) {
    if ($process -and $process.HasExited) { return $false }
    try {
      $response = Invoke-WebRequest -Uri "http://127.0.0.1:5001" -UseBasicParsing -TimeoutSec 3
      if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) { return $true }
    } catch {
      if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -lt 500) { return $true }
    }
    Start-Sleep 1
  }
  return $false
}

function Stop-ProcessTree($process) {
  if ($process -and !$process.HasExited) {
    try { taskkill /F /T /PID $process.Id 2>$null | Out-Null } catch {}
  }
}

function Stop-Children {
  foreach ($proc in $children) { Stop-ProcessTree $proc }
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

function Get-NvidiaInfo {
  $exe = $null
  $command = Get-Command "nvidia-smi.exe" -ErrorAction SilentlyContinue
  if ($command) {
    $exe = $command.Source
  } else {
    $candidate = Join-Path $env:ProgramFiles "NVIDIA Corporation\NVSMI\nvidia-smi.exe"
    if (Test-Path $candidate) { $exe = $candidate }
  }
  if (!$exe) { return $null }

  $previous = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    $output = & $exe --query-gpu=name,memory.total,memory.free --format=csv,noheader,nounits 2>$null
    $code = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previous
  }
  if ($code -ne 0 -or !$output) { return $null }

  $line = @($output)[0]
  $parts = $line -split ",\s*"
  if ($parts.Count -lt 3) { return $null }
  $total = 0
  $free = 0
  [void][int]::TryParse(($parts[1] -replace "[^0-9]", ""), [ref]$total)
  [void][int]::TryParse(($parts[2] -replace "[^0-9]", ""), [ref]$free)
  if ($total -le 0) { return $null }
  return [pscustomobject]@{ Name = $parts[0]; TotalMb = $total; FreeMb = $free }
}

function Get-LayerVramEstimate($layers) {
  # Measured on a 7B Q4_K_M build at 8192 context, including KV cache,
  # compute buffer and CUDA context: 29 layers ~5.1 GB, 20 ~3.8 GB,
  # 16 ~3.2 GB. Used to decide how much of the card can be committed.
  if ($layers -ge 29) { return 5900 }
  if ($layers -ge 24) { return 5000 }
  if ($layers -ge 20) { return 4450 }
  if ($layers -ge 16) { return 3850 }
  if ($layers -ge 12) { return 3350 }
  if ($layers -ge 8) { return 2950 }
  return 0
}

function Get-GpuLayerPlan($totalMb, $freeMb) {
  # Start from a sensible tier for the card, then step down until the
  # estimate fits in the memory that is actually free right now.
  $candidates = @($modelLayers, 24, 20, 16, 12, 8)
  $start = 0
  if ($totalMb -ge 7500) { $start = 0 }
  elseif ($totalMb -ge 5500) { $start = 2 }
  elseif ($totalMb -ge 4500) { $start = 3 }
  elseif ($totalMb -ge 3500) { $start = 4 }
  else { return 0 }

  for ($i = $start; $i -lt $candidates.Count; $i++) {
    $layers = $candidates[$i]
    if ($freeMb -ge (Get-LayerVramEstimate $layers)) { return $layers }
  }
  return 0
}

function Get-AttemptLayers($best) {
  $plan = New-Object System.Collections.ArrayList
  if ($best -gt 0) { [void]$plan.Add($best) }
  if ($best -gt 8) { [void]$plan.Add([math]::Max(8, $best - 8)) }
  if ($best -gt 16) { [void]$plan.Add(8) }
  [void]$plan.Add(0)
  return $plan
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
  $modelMode = "cpu"
  $modelProc = $null

  if (Test-Port 5001) {
    Write-Host "  A model server is already running on port 5001; using it."
    $modelMode = "external"
  } elseif (!(Test-Path $kobold) -or !(Test-Path $model)) {
    throw "koboldcpp.exe or the model file is missing. Run START HERE.bat again."
  } else {
    $gpu = Get-NvidiaInfo
    $best = 0
    if ($gpu) {
      $best = Get-GpuLayerPlan $gpu.TotalMb $gpu.FreeMb
      Write-Host ("  Found " + $gpu.Name + " with " + $gpu.TotalMb + " MB of video memory (" + $gpu.FreeMb + " MB free).")
      if ($best -eq 0) {
        Write-Host "  Not enough free video memory for the model; using the CPU." -ForegroundColor Yellow
      }
    } else {
      Write-Host "  No NVIDIA graphics card found; using the CPU."
    }

    if ($env:CHATPG_GPULAYERS -ne $null -and $env:CHATPG_GPULAYERS -ne "") {
      $forced = 0
      if ([int]::TryParse($env:CHATPG_GPULAYERS, [ref]$forced)) {
        if ($forced -lt 0) { $forced = 0 }
        if ($forced -gt $modelLayers) { $forced = $modelLayers }
        $best = $forced
        Write-Host "  CHATPG_GPULAYERS overrides the GPU plan: $best layers."
      }
    }
    if ($env:CHATPG_CONTEXT -ne $null -and $env:CHATPG_CONTEXT -ne "") {
      $context = 0
      if ([int]::TryParse($env:CHATPG_CONTEXT, [ref]$context) -and $context -ge 2048 -and $context -le 32768) {
        $contextSize = $context
        Write-Host "  CHATPG_CONTEXT overrides the context size: $contextSize tokens."
      }
    }

    $attempts = Get-AttemptLayers $best
    foreach ($layers in $attempts) {
      if ($layers -gt 0) {
        $label = "GPU ($layers of $modelLayers layers)"
        $timeout = 180
      } else {
        $label = "CPU"
        $timeout = 600
      }
      Write-Host "  Starting koboldcpp with Qwen2.5 7B on $label..."

      $arguments = "--model `"$model`" --port 5001 --host 127.0.0.1 --contextsize $contextSize"
      if ($layers -gt 0) {
        $arguments += " --usecublas --gpulayers $layers"
      }
      $proc = Start-Hidden "koboldcpp" $kobold $arguments $root
      if (Wait-Model $proc $timeout) {
        $modelProc = $proc
        if ($layers -gt 0) { $modelMode = "gpu-$layers" } else { $modelMode = "cpu" }
        Write-Host "  Model server ready" -ForegroundColor Green
        break
      }

      Stop-ProcessTree $proc
      Start-Sleep 2
      if ($layers -gt 0) {
        Write-Host "  That GPU attempt did not start; retrying with fewer layers." -ForegroundColor Yellow
      }
    }
    if (!$modelProc) {
      throw "The model server did not answer. See logs\koboldcpp.err.log."
    }
  }

  Write-Step "2/3  Backend"
  $env:SERVE_FRONTEND = "true"
  $env:PYTHONUNBUFFERED = "1"
  Write-Host "  Starting the app..."
  $backendProc = Start-Hidden "backend" $python "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" $backend
  if (!(Wait-Url "$url/api/health" 120)) {
    throw "The backend did not start. See logs\backend.err.log."
  }
  Write-Host "  App ready" -ForegroundColor Green

  Write-Step "3/3  Browser"
  $record = @{
    backend = $backendProc.Id
    koboldcpp = $(if ($modelProc) { $modelProc.Id } else { $null })
    model_mode = $modelMode
  }
  $record | ConvertTo-Json | Set-Content -Encoding UTF8 $pidFile

  if ($SmokeTest) {
    Write-Host "  Smoke test OK ($modelMode)" -ForegroundColor Green
    return
  }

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
