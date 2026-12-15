# SPDX-License-Identifier: GPL-2.0-or-later
<#
.SYNOPSIS
    Launch the Nikon Z50 visual Live-LCD emulator with moving video, H.264 encoder,
    normal monitor orientation (TFTTILT), 4-bar AC battery, and EXPEED 6 View-LUT.

.EXAMPLE
    .\run-live-camera.ps1 -EncodeInput -VideoFile C:\Videos\frames
    Experimental WI IIP and x264. Supply a frame directory or a movie via FFmpeg.

.EXAMPLE
    .\run-live-camera.ps1 -PacedFtz
    S188 experimental FTZ stream. Slow video preparation only and check H.264 input banks.

.EXAMPLE
    .\run-live-camera.ps1 -FtzStream -SaveCard C:\tmp\z50-new.img
    Experimental S185 WI + FTZ, host clock, synthetic video preview and silent audio.
    Use a new output path. Wait for Ready 3, Lock 0 and SD OK before REC.
    Wait for Prep 3 before REC again and for Prep 0 before closing the window.

.EXAMPLE
    .\run-live-camera.ps1 -FtzLiveView
    Experimental WI + FTZ profile, disposable FAT32 copy and S182 IIP timing.
    Use MENU after Ready 3, Lock 0 and SD OK. Video recording is unverified.

.EXAMPLE
    .\run-live-camera.ps1 -LiveView
    Uses the experimental S179 Live View timing and virtual 50 mm lens. Wait for Ready 3 and Lock 0.

.EXAMPLE
    .\run-live-camera.ps1
    Launches EG1630WO with the built-in animated 3:2/16:9 Open Gate test chart.

.EXAMPLE
    .\run-live-camera.ps1 -VideoFile "C:\Videos\sample.mp4"
    Streams a real MP4/MOV video file through the virtual sensor into the Nikon Z50 LCD.

.EXAMPLE
    .\run-live-camera.ps1 -Firmware "Z:\proshivka\emulator\output\open-gate-s144\EG1630WE.BIN"
    Boots an Open Gate firmware build in the visual emulator.
#>
param(
    [string]$Firmware = (Join-Path $PSScriptRoot "..\mv10\apps\out\usbw\EG1630WO.BIN"),
    [string]$VideoFile = "synthetic",
    [string]$SdImage = "C:\tmp\sd-4gb.img",
    [string]$SaveCard = "",
    [string]$LutFile = "",
    [switch]$AllIntra,
    [switch]$NoLiveBridge,
    [switch]$NoDispLut,
    [switch]$UsbIdle,
    [switch]$Spi3Idle,
    [switch]$VirtualLens,
    [switch]$Ftz,
    [switch]$LvDiagnostics,
    [switch]$LiveView,
    [switch]$FtzLiveView,
    [switch]$FtzStream,
    [switch]$PacedFtz,
    [switch]$EncodeInput,
    [switch]$IipGrid,
    [ValidateSet('movie','photo')][string]$Selector = 'movie',
    [ValidateSet(0,1,2,3,10)][int]$KeyWord8 = 3,
    [ValidateSet('P','S','A','M','AUTO')][string]$ModeDial,
    [ValidateRange(0,6)][int]$IcountShift = 6
)

$ErrorActionPreference = "Stop"
if ($ModeDial -and $PSBoundParameters.ContainsKey('KeyWord8')) {
    throw "Choose either -ModeDial or -KeyWord8"
}

if ($IipGrid) { $EncodeInput = $true }
if ($EncodeInput) { $PacedFtz = $true }
if ($EncodeInput -and -not $env:TEST_FFMPEG -and -not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    $ff = 'C:\tmp\z50-r76-build\r96-test-tools\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
    if (Test-Path -LiteralPath $ff) { $env:TEST_FFMPEG = $ff }
}
if ($PacedFtz) { $FtzStream = $true }
if ($FtzStream -and $FtzLiveView) { throw "Choose either a stream preset or -FtzLiveView" }
if ($FtzStream -and -not $PSBoundParameters.ContainsKey('IcountShift')) { $IcountShift = 5 }
if ($FtzLiveView -or $FtzStream) {
    if ($VirtualLens -or $Spi3Idle) { throw "This Live View preset requires the FTZ profile" }
    $LiveView = $true
    $Ftz = $true
    $NoDispLut = $true
    if (-not $PSBoundParameters.ContainsKey('Firmware')) {
        $Firmware = Join-Path $PSScriptRoot "..\mv10\apps\out\usbw\EG1630WI.BIN"
    }
    if (-not $PSBoundParameters.ContainsKey('ModeDial') -and -not $PSBoundParameters.ContainsKey('KeyWord8')) {
        $ModeDial = 'M'
    }
}

# Resolve Python before adding MinGW, which also ships a Python without the camera libraries.
$python = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    $python = (Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
}
$extraPaths = @(
    "$env:LOCALAPPDATA\Programs\Python\Python312",
    "$env:LOCALAPPDATA\Programs\Python\Python312\Scripts",
    "C:\msys64\mingw64\bin",
    "C:\msys64\usr\bin",
    "$env:LOCALAPPDATA\Microsoft\WinGet\Links"
)
$env:PATH = ($extraPaths -join ";") + ";" + $env:PATH

# Store session scratch/frames on fast local disk (avoids slow shared-folder I/O)
if (-not $env:Z50_SESSION_DIR) {
    $env:Z50_SESSION_DIR = "C:\tmp\z50-sessions"
}
New-Item -ItemType Directory -Force -Path $env:Z50_SESSION_DIR | Out-Null

# Auto-create fast local 4 GiB FAT32 SDHC image if missing
$clusterKiB = 4
if ($LiveView) {
    $clusterKiB = 32
    if (-not $PSBoundParameters.ContainsKey('SdImage')) {
        $SdImage = Join-Path $env:TEMP "s174\s179-32k.img"
    }
}
if (-not (Test-Path -LiteralPath $SdImage)) {
    Write-Host "Creating 4 GiB FAT32 SDHC image at $SdImage ..."
    New-Item -ItemType Directory -Force -Path (Split-Path $SdImage) | Out-Null
    & $python (Join-Path $PSScriptRoot "emulator\create_sd.py") --size-mb 4096 --cluster-kib $clusterKiB $SdImage
    if ($LASTEXITCODE -ne 0) { throw "Failed to create SD image" }
}

$argsList = @(
    (Join-Path $PSScriptRoot "emulator\live_camera.py"),
    "--selector", $Selector.ToLowerInvariant(),
    "--icount-shift", "$IcountShift",
    "--firmware", $Firmware,
    "--sd-image", $SdImage,
    "--frame-video", $VideoFile,
    "--h264-model",
    "--copy-fill-model"
)
if ($ModeDial) { $argsList += @("--mode-dial", $ModeDial.ToUpperInvariant()) }
else { $argsList += @("--key-word8", "$KeyWord8") }
if (-not $NoLiveBridge) { $argsList += "--lcd-live-bridge" }
if (-not $NoDispLut)    { $argsList += "--disp-lut-model" }
if ($LiveView)         { $argsList += "--live-view" }
if ($FtzLiveView)      { $argsList += "--iip-row-input" }
if ($FtzStream)        { $argsList += "--iip-stream" }
if ($PacedFtz)         { $argsList += "--paced-ftz" }
if ($EncodeInput)      { $argsList += "--encode-input" }
if ($IipGrid)          { $argsList += "--iip-grid" }
if ($LvDiagnostics)    { $argsList += "--lv-diagnostics" }
if ($UsbIdle)          { $argsList += "--usb-idle" }
if ($VirtualLens)      { $argsList += "--virtual-lens" }
if ($Ftz)              { $argsList += "--ftz" }
if ($Spi3Idle)         { $argsList += "--spi3-idle" }
if ($AllIntra)          { $argsList += "--h264-all-intra" }
if ($SaveCard)          { $argsList += @("--save-card", $SaveCard) }
if ($LutFile)           { $argsList += @("--mipu-lut-model", "--mipu-lut-file", $LutFile) }

Write-Host "Launching Nikon Z50 Live Emulator..."
Write-Host "  Firmware : $Firmware"
Write-Host "  Video    : $VideoFile"
Write-Host "  SD Card  : $SdImage"
Write-Host "  Sessions : $env:Z50_SESSION_DIR"
& $python @argsList
if ($LASTEXITCODE -ne 0) { throw "Live camera failed ($LASTEXITCODE)" }
