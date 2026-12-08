# ChatPG - one-time setup for the Windows test build.
# Installs a private Python runtime with uv, the backend dependencies, a pinned
# koboldcpp build and the Qwen2.5 7B model. Nothing is installed system-wide.
#
# Run this through START HERE.bat, not by double-clicking the .ps1.
param(
  [switch]$Force
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontendDist = Join-Path $root "frontend\dist"
$tools = Join-Path $root "tools"
$models = Join-Path $root "models"
$venv = Join-Path $backend ".venv"
$python = Join-Path $venv "Scripts\python.exe"
$uv = Join-Path $tools "uv.exe"
$kobold = Join-Path $root "koboldcpp.exe"
$model = Join-Path $models "Qwen2.5-7B-Instruct-Q4_K_M.gguf"
$modelUrl = if ($env:CHATPG_MODEL_URL) {
  $env:CHATPG_MODEL_URL
} else {
  "https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf"
}
$uvUrl = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
# Pinned on purpose: the launcher relies on this build's command line flags.
# Bump both the version and the checksum together, and test the GPU start first.
$koboldVersion = "1.126.2"
$koboldUrl = "https://github.com/LostRuins/koboldcpp/releases/download/v$koboldVersion/koboldcpp.exe"
$koboldSha256 = "2307290B5DD7D8A2C37975344627A10AF892393C8DCF9A565EBE49B3E4406847"

function Write-Step($text) {
  Write-Host ""
  Write-Host "== $text ==" -ForegroundColor Cyan
}

function Invoke-Native($file, [string[]]$arguments, [string]$label) {
  # Windows PowerShell 5.1 turns any stderr byte from a native program into a
  # terminating error while ErrorActionPreference is Stop. uv and curl write
  # progress and notices to stderr, so run them with Continue and judge by the
  # exit code instead.
  $previous = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    & $file @arguments
    $code = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previous
  }
  if ($code -ne 0) {
    throw "$label failed (exit code $code)."
  }
}

function Get-RemoteFile($url, $destination, $label) {
  if ((Test-Path $destination) -and -not $Force) {
    Write-Host "  $label already present"
    return
  }
  New-Item -ItemType Directory -Force -Path (Split-Path $destination) | Out-Null
  $part = "$destination.part"
  Write-Host "  Downloading $label (this can take a while)..."
  $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
  if ($curl) {
    # -sS hides the progress meter but still reports real errors.
    # -C - resumes a partial download from an interrupted run.
    Invoke-Native "curl.exe" @(
      "-L", "--fail", "--silent", "--show-error", "--retry", "3",
      "--retry-delay", "3", "-C", "-", "-o", $part, $url
    ) "Downloading $label"
  } else {
    Invoke-WebRequest -Uri $url -OutFile $part -UseBasicParsing
  }
  Move-Item -Force $part $destination
}

function Get-Sha256($path) {
  return (Get-FileHash -Path $path -Algorithm SHA256).Hash
}

function Test-Downloaded($path, $label) {
  if (!(Test-Path $path)) {
    throw "$label is missing after setup: $path"
  }
  $size = (Get-Item $path).Length
  if ($size -lt 1024) {
    throw "$label looks incomplete ($size bytes): $path"
  }
}

try {
  Write-Host ""
  Write-Host "  ChatPG - first-time setup" -ForegroundColor White
  Write-Host "  This installs everything inside: $root"
  Write-Host ""

  if (!(Test-Path (Join-Path $backend "app\main.py"))) {
    throw "backend\app\main.py not found. Extract the whole ZIP, then run START HERE.bat again."
  }
  if (!(Test-Path (Join-Path $frontendDist "index.html"))) {
    throw "frontend\dist is missing from this build. Re-download the release ZIP."
  }
  if ($env:PROCESSOR_ARCHITECTURE -ne "AMD64") {
    Write-Host "  Warning: this build targets 64-bit Windows." -ForegroundColor Yellow
  }

  Write-Step "1/5  Python runtime (uv)"
  if (!(Test-Path $uv)) {
    $zip = Join-Path $env:TEMP "chatpg-uv.zip"
    Get-RemoteFile $uvUrl $zip "uv"
    New-Item -ItemType Directory -Force -Path $tools | Out-Null
    Expand-Archive -Force $zip $tools
    Remove-Item $zip -Force
  }
  Test-Downloaded $uv "uv"

  if (!(Test-Path $python) -or $Force) {
    Write-Host "  Installing Python 3.12..."
    Invoke-Native $uv @("python", "install", "3.12", "-q") "Installing Python 3.12"
    if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
    Invoke-Native $uv @("venv", "--python", "3.12", "-q", $venv) "Creating the virtual environment"
  }
  Test-Downloaded $python "Python"

  Write-Step "2/5  Python packages"
  Invoke-Native $uv @(
    "pip", "install", "-q", "--python", $python,
    "-r", (Join-Path $backend "requirements.txt")
  ) "Installing the Python packages"

  Write-Step "3/5  Language model server"
  Get-RemoteFile $koboldUrl $kobold "koboldcpp $koboldVersion"
  if ((Get-Sha256 $kobold) -ne $koboldSha256) {
    Write-Host "  Checksum mismatch; downloading koboldcpp again..." -ForegroundColor Yellow
    Remove-Item $kobold -Force
    Get-RemoteFile $koboldUrl $kobold "koboldcpp $koboldVersion"
  }
  $actualSha = Get-Sha256 $kobold
  if ($actualSha -ne $koboldSha256) {
    throw "koboldcpp.exe failed its checksum. Expected $koboldSha256, got $actualSha."
  }
  Test-Downloaded $kobold "koboldcpp.exe"

  Write-Step "4/5  Language model (about 4.5 GB)"
  Get-RemoteFile $modelUrl $model "Qwen2.5 7B Instruct"
  Test-Downloaded $model "The language model"

  Write-Step "5/5  Settings"
  $envFile = Join-Path $backend ".env"
  if (!(Test-Path $envFile) -or $Force) {
    $content = @"
# Generated by START HERE.bat. Safe to edit; back up backend\are.db first.
DATABASE_URL=sqlite:///./are.db
LLM_PROVIDER=koboldcpp
KOBOLDCPP_BASE_URL=http://127.0.0.1:5001
SERVE_FRONTEND=true
FRONTEND_DIST=../frontend/dist
"@
    [System.IO.File]::WriteAllText($envFile, $content, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "  Wrote backend\.env"
  } else {
    Write-Host "  backend\.env already exists; left unchanged"
  }

  Write-Host ""
  Write-Host "  Setup complete." -ForegroundColor Green
  Write-Host "  Double-click 'Start ChatPG.bat' to play."
  Write-Host ""
} catch {
  Write-Host ""
  Write-Host "  SETUP FAILED" -ForegroundColor Red
  Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
  Write-Host ""
  Write-Host "  Nothing system-wide was changed. Fix the problem and run"
  Write-Host "  START HERE.bat again; finished downloads are kept."
  exit 1
}
