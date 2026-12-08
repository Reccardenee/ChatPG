# ChatPG - check whether this PC is ready for the Windows test build.
# Run it through "Check My PC.bat". It only reads information and writes a
# small pc-specs.txt next to the ChatPG folder. It changes nothing.
param(
  [switch]$NoPause
)

$ErrorActionPreference = "Continue"

$root = Split-Path -Parent $PSScriptRoot
if ((Split-Path -Leaf $PSScriptRoot) -eq "release") {
  # Running from the repository rather than an extracted release folder.
  $root = Split-Path -Parent $root
}
$report = Join-Path $root "pc-specs.txt"
$lines = New-Object System.Collections.ArrayList
[void]$lines.Add("ChatPG PC check")
[void]$lines.Add("===============")
[void]$lines.Add("")

function Add-Line($text) {
  [void]$lines.Add([string]$text)
}

function Get-Gb($bytes) {
  if (!$bytes) { return 0 }
  return [math]::Round($bytes / 1GB, 1)
}

function Get-Item-Or-Null($scriptBlock) {
  try { return & $scriptBlock } catch { return $null }
}

$os = Get-Item-Or-Null { Get-CimInstance Win32_OperatingSystem -ErrorAction Stop }
$cs = Get-Item-Or-Null { Get-CimInstance Win32_ComputerSystem -ErrorAction Stop }
$cpu = Get-Item-Or-Null { Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object -First 1 }
$gpus = @(Get-Item-Or-Null { Get-CimInstance Win32_VideoController -ErrorAction Stop })

$drive = ""
try {
  $drive = [System.IO.Path]::GetPathRoot($root)
  if ($drive) { $drive = $drive.TrimEnd("\") }
} catch { $drive = "" }

$disk = $null
if ($drive -match "^[A-Za-z]:$") {
  $disk = Get-Item-Or-Null { Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$drive'" -ErrorAction Stop }
}

$ramGb = 0
if ($cs -and $cs.TotalPhysicalMemory) { $ramGb = Get-Gb $cs.TotalPhysicalMemory }
$diskGb = 0
if ($disk -and $disk.FreeSpace) { $diskGb = Get-Gb $disk.FreeSpace }

$osName = "Unknown Windows version"
$osBits = ""
if ($os) {
  $osName = $os.Caption
  $osBits = $os.OSArchitecture
}

$cpuName = "Unknown processor"
$cpuCores = ""
if ($cpu) {
  $cpuName = $cpu.Name
  if ($cpu.NumberOfCores) { $cpuCores = "$($cpu.NumberOfCores) cores" }
}

$gpuNames = @()
foreach ($gpu in $gpus) {
  if ($gpu -and $gpu.Name) { $gpuNames += [string]$gpu.Name }
}

$hasNvidia = $false
foreach ($name in $gpuNames) {
  if ($name -match "NVIDIA") { $hasNvidia = $true }
}

$vramNote = ""
if ($hasNvidia) {
  $smi = Get-Command "nvidia-smi.exe" -ErrorAction SilentlyContinue
  if ($smi) {
    try {
      $line = & $smi.Source --query-gpu=memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1
      if ($line) { $vramNote = " (" + ([string]$line).Trim() + " MB VRAM)" }
    } catch {}
  }
}

$problems = New-Object System.Collections.ArrayList
$notes = New-Object System.Collections.ArrayList

if ($osBits -and $osBits -notmatch "64") {
  [void]$problems.Add("This is a 32-bit version of Windows. ChatPG needs 64-bit Windows 10 or 11.")
}
if ($osName -and $osName -notmatch "Windows 10|Windows 11") {
  [void]$notes.Add("ChatPG is tested on Windows 10 and 11. Your version may still work, but it is not supported.")
}
if ($ramGb -gt 0 -and $ramGb -lt 8) {
  [void]$problems.Add("Only $ramGb GB of memory. ChatPG needs at least 8 GB and recommends 16 GB.")
}
if ($ramGb -ge 8 -and $ramGb -lt 16) {
  [void]$notes.Add("$ramGb GB of memory is enough to start, but 16 GB is recommended for the 7B model in this build.")
}
if ($diskGb -gt 0 -and $diskGb -lt 10) {
  [void]$problems.Add("Only $diskGb GB free on drive $drive. Setup needs at least 10 GB.")
}
if ($diskGb -ge 10 -and $diskGb -lt 15) {
  [void]$notes.Add("$diskGb GB free on $drive is just enough. 15 GB or more leaves room for voice and speech models.")
}
if ($root -match "OneDrive") {
  [void]$notes.Add("This folder is inside OneDrive. Move it to a normal folder such as C:\ChatPG; syncing breaks the database.")
}
if ($root -match "Program Files") {
  [void]$notes.Add("This folder is inside Program Files. Move it to a normal folder such as C:\ChatPG; Windows protects that area.")
}

$verdict = ""
$verdictColor = "Green"
if ($problems.Count -gt 0) {
  $verdict = "This PC does not meet the requirements yet."
  $verdictColor = "Red"
} elseif ($notes.Count -gt 0) {
  $verdict = "This PC should run ChatPG, with a few things to know."
  $verdictColor = "Yellow"
} else {
  $verdict = "This PC can run ChatPG."
}

$setupDone = Test-Path (Join-Path $root "backend\.venv\Scripts\python.exe")

function Show-Line($text, $color) {
  if ($color) {
    Write-Host $text -ForegroundColor $color
  } else {
    Write-Host $text
  }
  Add-Line $text
}

Write-Host ""
Write-Host "  ChatPG - can this PC run it?" -ForegroundColor White
Write-Host "  ============================"
Write-Host ""
Show-Line ("  Windows    : " + $osName + $(if ($osBits) { " ($osBits)" } else { "" }))
Show-Line ("  Processor  : " + $cpuName + $(if ($cpuCores) { " ($cpuCores)" } else { "" }))
if ($ramGb -gt 0) {
  Show-Line ("  Memory     : " + $ramGb + " GB")
} else {
  Show-Line "  Memory     : could not be read"
}
if ($diskGb -gt 0) {
  Show-Line ("  Free disk  : " + $diskGb + " GB on " + $drive)
} else {
  Show-Line "  Free disk  : could not be read"
}
$gpuDisplay = @()
foreach ($name in $gpuNames) {
  if ($name -match "NVIDIA" -and $vramNote) {
    $gpuDisplay += ($name + $vramNote)
  } else {
    $gpuDisplay += $name
  }
}

if ($gpuDisplay.Count -gt 0) {
  Show-Line ("  Graphics   : " + ($gpuDisplay -join "; "))
} else {
  Show-Line "  Graphics   : could not be read"
}
Show-Line ("  Folder     : " + $root)
if ($setupDone) {
  Show-Line "  Setup      : already installed in this folder"
}
Show-Line ""
Show-Line ("  " + $verdict) $verdictColor

foreach ($note in $notes) {
  Show-Line ("  - " + $note) "Yellow"
}
foreach ($problem in $problems) {
  Show-Line ("  - " + $problem) "Red"
}

if ($hasNvidia) {
  Show-Line "  An NVIDIA graphics card was found, so replies should be fast." "Green"
} else {
  Show-Line "  No NVIDIA graphics card was found. ChatPG still works; replies are just slower." "Yellow"
}

if (!$setupDone) {
  Show-Line "  Next step: double-click START HERE.bat (needs internet and at least 10 GB)."
}

Add-Line ""
Add-Line ("  Checked on " + (Get-Date -Format "yyyy-MM-dd HH:mm"))

try {
  [System.IO.File]::WriteAllLines($report, $lines)
  Write-Host ""
  Write-Host "  A copy was saved to:" -ForegroundColor White
  Write-Host "  $report"
  Write-Host "  If you need help, send that file to whoever gave you ChatPG."
} catch {
  Write-Host ""
  Write-Host "  Could not save pc-specs.txt: $($_.Exception.Message)" -ForegroundColor Yellow
  Write-Host "  Take a photo of this window instead."
}

Write-Host ""
if (!$NoPause) {
  Read-Host "  Press Enter to close"
}
