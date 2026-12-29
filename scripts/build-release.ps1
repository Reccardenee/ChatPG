# Build the Windows test release ZIP.
# Development-only: needs Node (for the frontend build) and Edge (for the PDF).
#   powershell -ExecutionPolicy Bypass -File .\scripts\build-release.ps1
param(
  [ValidatePattern('^[0-9A-Za-z][0-9A-Za-z.-]*$')]
  [string]$Version = "0.5.0-test.1",
  [switch]$SkipFrontendBuild,
  [switch]$SkipGuide
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $root "frontend"
$buildDir = Join-Path $root "build"
$releaseDir = Join-Path $buildDir "release"
$stage = Join-Path $releaseDir ("stage-" + [guid]::NewGuid().ToString("N"))
$zip = Join-Path $releaseDir "ChatPG-$Version-windows-test.zip"
$edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

function Write-Step($text) {
  Write-Host ""
  Write-Host "== $text ==" -ForegroundColor Cyan
}

if (Test-Path -LiteralPath $zip) {
  throw "Release ZIP already exists. Choose a new version or move the existing ZIP: $zip"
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
  $guideDir = Join-Path $buildDir ("guide-" + [guid]::NewGuid().ToString("N"))
  & node (Join-Path $frontend "scripts\build-guide.mjs") $guideDir
  if ($LASTEXITCODE -ne 0) { throw "Guide HTML build failed." }

  if (Test-Path $edge) {
    $html = (Resolve-Path (Join-Path $guideDir "USER_GUIDE.html")).Path
    $pdf = Join-Path $guideDir "USER_GUIDE.pdf"
    $profile = Join-Path $guideDir "edge-profile"
    $edgeArgs = @(
      "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
      ('--user-data-dir="{0}"' -f $profile), ('--print-to-pdf="{0}"' -f $pdf),
      ([uri]$html).AbsoluteUri
    )
    $edgeProcess = Start-Process -FilePath $edge -ArgumentList $edgeArgs -PassThru -WindowStyle Hidden
    if (!$edgeProcess.WaitForExit(45000)) {
      Stop-Process -Id $edgeProcess.Id -ErrorAction SilentlyContinue
    }
    if (!(Test-Path -LiteralPath $pdf)) {
      Write-Warning "Edge did not produce USER_GUIDE.pdf. The ZIP will include the HTML guide."
    }
  } else {
    Write-Host "  Edge not found; the ZIP will contain only USER_GUIDE.html." -ForegroundColor Yellow
  }
}

Write-Step "Assembling $stage"
try {
New-Item -ItemType Directory -Force -Path $stage | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "scripts") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "frontend") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "backend") | Out-Null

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
Copy-Item (Join-Path $root "LICENSE") $stage
Copy-Item (Join-Path $root "THIRD_PARTY.md") $stage
& node (Join-Path $frontend "scripts\build-notices.mjs") (Join-Path $stage "FRONTEND_NOTICES.txt")
if ($LASTEXITCODE -ne 0) { throw "Frontend notices build failed." }

if (!$SkipGuide -and (Test-Path (Join-Path $guideDir "USER_GUIDE.html"))) {
  Copy-Item (Join-Path $guideDir "USER_GUIDE.html") $stage
}
if (!$SkipGuide -and (Test-Path (Join-Path $guideDir "USER_GUIDE.pdf"))) {
  Copy-Item (Join-Path $guideDir "USER_GUIDE.pdf") $stage
}

# Keep user data, local configuration, and model downloads out of the ZIP.
$forbidden = Get-ChildItem -LiteralPath $stage -Recurse -Force |
  Where-Object {
    $_.Name -in @(".venv", "node_modules", ".git") -or
    ($_.Name -like ".env*" -and $_.Name -ne ".env.example") -or
    $_.Name -match '\.(?:db(?:-wal|-shm|-journal)?|sqlite3?|gguf|onnx(?:\.json)?)$'
  }
if ($forbidden) {
  throw "Refusing to package private/runtime files: $($forbidden.FullName -join ', ')"
}

Write-Step "ZIP"
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -CompressionLevel Optimal
} finally {
  if (Test-Path -LiteralPath $stage) {
    $resolvedStage = (Resolve-Path -LiteralPath $stage).Path
    $resolvedReleaseDir = (Resolve-Path -LiteralPath $releaseDir).Path
    if ((Split-Path -Parent $resolvedStage) -ne $resolvedReleaseDir) {
      throw "Refusing to remove a staging folder outside the release directory."
    }
    Remove-Item -LiteralPath $resolvedStage -Recurse -Force
  }
}
$sizeMb = [math]::Round((Get-Item $zip).Length / 1MB, 1)

Write-Host ""
Write-Host "  $zip" -ForegroundColor Green
Write-Host "  $sizeMb MB"
Write-Host ""
Write-Host "  The ZIP contains the app only. The first run downloads Python,"
Write-Host "  koboldcpp and the 4.5 GB model; see README.txt inside."
