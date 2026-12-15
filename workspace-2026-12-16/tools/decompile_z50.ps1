param(
    [string]$Firmware = 'firmware/extracted/z50-eg-stock.bin',
    [string]$Output = 'reports/ghidra-stock',
    [string]$Targets = ''
)
$ErrorActionPreference = 'Stop'
$nikonRoot = Split-Path -Parent $PSScriptRoot
$nikonGhidra = Join-Path $nikonRoot '.toolchain/reverse/ghidra_12.2_PUBLIC'
$nikonJdk = Get-ChildItem -LiteralPath (Join-Path $nikonRoot '.toolchain/reverse') -Directory -Filter 'jdk-25*' | Select-Object -First 1
if (!$nikonJdk -or !(Test-Path -LiteralPath "$nikonGhidra/support/analyzeHeadless.bat")) {
    throw 'Install Ghidra 12.2 and JDK 25 under .toolchain/reverse; see emulator/README-RU.md.'
}
$nikonFirmware = (Resolve-Path -LiteralPath $Firmware).Path
$nikonOutput = [IO.Path]::GetFullPath((Join-Path $nikonRoot $Output))
New-Item -ItemType Directory -Force -Path $nikonOutput | Out-Null
$nikonProjects = Join-Path $nikonRoot 'output/ghidra-projects'
New-Item -ItemType Directory -Force -Path $nikonProjects | Out-Null
$nikonHash = (Get-FileHash -LiteralPath $nikonFirmware -Algorithm SHA256).Hash.ToLowerInvariant()
$nikonProject = 'z50-' + $nikonHash.Substring(0,12) + '-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$nikonOldJava = $env:JAVA_HOME
$nikonOldOptions = $env:GHIDRA_HEADLESS_JAVA_OPTIONS
try {
    $env:JAVA_HOME = $nikonJdk.FullName
    $env:GHIDRA_HEADLESS_JAVA_OPTIONS = '-Dapplication.settingsdir="' + $nikonRoot + '\emulator\.local\ghidra-settings" -Dapplication.cachedir="' + $nikonRoot + '\emulator\.local\ghidra-cache"'
    $nikonScript = @('Z50Export.java', $nikonOutput, $nikonProject)
    if ($Targets) { $nikonScript = @('Z50Inspect.java', $nikonOutput, $nikonProject, (Resolve-Path -LiteralPath $Targets).Path) }
    & "$nikonGhidra/support/analyzeHeadless.bat" $nikonProjects $nikonProject -import $nikonFirmware -processor 'ARM:LE:32:v7' -cspec default -loader BinaryLoader -loader-baseAddr 0x10020000 -noanalysis -scriptPath "$PSScriptRoot/ghidra" -postScript @nikonScript
    if ($LASTEXITCODE -ne 0) { throw "Ghidra failed: $LASTEXITCODE" }
    if (!(Test-Path -LiteralPath "$nikonOutput/COMPLETE.txt") -or (Get-Content -Raw -LiteralPath "$nikonOutput/COMPLETE.txt") -ne $nikonProject) { throw 'Ghidra export script failed; inspect the launch log.' }
    @{firmware=$nikonFirmware; sha256=$nikonHash; ghidra='12.2'; project=$nikonProject; scope='targeted decompilation; not original source'} | ConvertTo-Json | Set-Content -LiteralPath "$nikonOutput/manifest.json" -Encoding utf8
} finally { $env:JAVA_HOME = $nikonOldJava; $env:GHIDRA_HEADLESS_JAVA_OPTIONS = $nikonOldOptions }
