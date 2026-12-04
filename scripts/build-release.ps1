# Build the Windows test release ZIP.
# Development-only: needs Node (for the frontend build) and Edge (for the PDF).
#   powershell -ExecutionPolicy Bypass -File .\scripts\build-release.ps1
param(
  [string]$Version = "0.5.0-test.1",
  [switch]$SkipFrontendBuild,
  [switch]$SkipGuide
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $root "frontend"
$buildDir = Join-Path $root "build"
$stage = Join-Path $buildDir "release\ChatPG"
$zip = Join-Path $buildDir "release\ChatPG-$Version-windows-test.zip"
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

function Write-Step($text) {
  Write-Host ""
  Write-Host "== $text ==" -ForegroundColor Cyan
}

Write-Step "Frontend build"
if (!$SkipFrontendBuild) {
  Push-Location $frontend
  try {
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed." }
  } finally {
    Pop-Location
  }
}
if (!(Test-Path (Join-Path $frontend "dist\index.html"))) {
  throw "frontend\dist\index.html is missing. Run the frontend build first."
}

Write-Step "Player guide"
if (!$SkipGuide) {
  $guideDir = Join-Path $buildDir "guide"
  & node (Join-Path $frontend "scripts\build-guide.mjs") $guideDir
  if ($LASTEXITCODE -ne 0) { throw "Guide HTML build failed." }

  if (Test-Path $edge) {
    $html = (Resolve-Path (Join-Path $guideDir "USER_GUIDE.html")).Path
    $pdf = Join-Path $guideDir "USER_GUIDE.pdf"
    $profile = Join-Path $env:TEMP "chatpg-guide-edge-release"
    & $edge --headless=new --disable-gpu --no-pdf-header-footer `
      --user-data-dir="$profile" --print-to-pdf="$pdf" (([uri]$html).AbsoluteUri) 2>$null
    if (!(Test-Path $pdf)) { throw "Edge did not produce USER_GUIDE.pdf." }
  } else {
    Write-Host "  Edge not found; the ZIP will contain only USER_GUIDE.html." -ForegroundColor Yellow
  }
}

Write-Step "Assembling $stage"
if (Test-Path (Split-Path $stage)) { Remove-Item -Recurse -Force (Split-Path $stage) }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "scripts") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "frontend") | Out-Null

Copy-Item -Recurse (Join-Path $root "backend\app") (Join-Path $stage "backend\app")
Get-ChildItem -Path (Join-Path $stage "backend\app") -Recurse -Directory -Filter "__pycache__" |
  Remove-Item -Recurse -Force
Copy-Item (Join-Path $root "backend\requirements.txt") (Join-Path $stage "backend\requirements.txt")
Copy-Item (Join-Path $root "backend\.env.example") (Join-Path $stage "backend\.env.example")

Copy-Item -Recurse (Join-Path $frontend "dist") (Join-Path $stage "frontend\dist")

Copy-Item -Recurse (Join-Path $root "examples") (Join-Path $stage "examples")
Copy-Item (Join-Path $root "scripts\release\*.ps1") (Join-Path $stage "scripts")
Copy-Item (Join-Path $root "scripts\release\*.bat") $stage
Copy-Item (Join-Path $root "scripts\release\README.txt") $stage

if (Test-Path (Join-Path $buildDir "guide\USER_GUIDE.html")) {
  Copy-Item (Join-Path $buildDir "guide\USER_GUIDE.html") $stage
}
if (Test-Path (Join-Path $buildDir "guide\USER_GUIDE.pdf")) {
  Copy-Item (Join-Path $buildDir "guide\USER_GUIDE.pdf") $stage
}

# Safety checks: never ship a database, a real .env, a virtualenv or the model.
$forbidden = Get-ChildItem -Path $stage -Recurse -File -Force |
  Where-Object { $_.Name -eq ".env" -or $_.Extension -eq ".db" -or $_.Extension -eq ".gguf" }
if ($forbidden) {
  throw "Refusing to package private/runtime files: $($forbidden.FullName -join ', ')"
}

Write-Step "ZIP"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -CompressionLevel Optimal
$sizeMb = [math]::Round((Get-Item $zip).Length / 1MB, 1)

Write-Host ""
Write-Host "  $zip" -ForegroundColor Green
Write-Host "  $sizeMb MB"
Write-Host ""
Write-Host "  The ZIP contains the app only. The first run downloads Python,"
Write-Host "  koboldcpp and the 4.5 GB model; see README.txt inside."
