param(
    [string]$Card = "$env:TEMP\s174\s179-32k.img",
    [string]$Out = (Join-Path $env:TEMP ("s174\s189-" + [guid]::NewGuid().ToString('N'))),
    [string]$FFmpeg = $env:TEST_FFMPEG,
    [string]$Video = (Join-Path $PSScriptRoot 'source.mp4'),
    [ValidateRange(1,600)][int]$StopIrq = 72,
    [ValidateRange(0,100000)][int]$SdBusyUs,
    [switch]$QueueProbe,
    [switch]$NoM3,
    [switch]$UnpacedAudio,
    [switch]$Grid,
    [switch]$Chart
)
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot '..\..\..\open+lut\s174-tools\s185_record.py'
if (-not $FFmpeg) {
    $FFmpeg = 'C:\tmp\z50-r76-build\r96-test-tools\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
    if (-not (Test-Path -LiteralPath $FFmpeg)) {
        $FFmpeg = (Get-Command ffmpeg -CommandType Application).Source
    }
}
$options = @($Card, $Out, '--ffmpeg', $FFmpeg, '--stop-irq', "$StopIrq", '--encode-input')
if ($Chart) { $options += '--og-chart' } else { $options += @('--video', $Video) }
if ($PSBoundParameters.ContainsKey('SdBusyUs')) { $options += @('--sd-busy-us', "$SdBusyUs") }
if ($QueueProbe) { $options += '--record-queue-probe' }
if ($NoM3) { $options += '--no-m3' }
if ($UnpacedAudio) { $options += '--unpaced-audio' }
if ($Grid) { $options += '--iip-grid' }
python -B -u $runner @options
exit $LASTEXITCODE
