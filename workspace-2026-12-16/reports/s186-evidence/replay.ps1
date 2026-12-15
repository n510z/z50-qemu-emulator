param(
    [string]$Card = "$env:TEMP\s174\s179-32k.img",
    [string]$Out = (Join-Path $env:TEMP ("s174\s186-" + [guid]::NewGuid().ToString('N'))),
    [string]$FFmpeg = $env:TEST_FFMPEG,
    [switch]$Ftz,
    [switch]$PacedFtz
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\..')).ProviderPath
$tools = Join-Path $root 'open+lut\s174-tools'
if (-not $FFmpeg) {
    $FFmpeg = 'C:\tmp\z50-r76-build\r96-test-tools\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
    if (-not (Test-Path -LiteralPath $FFmpeg)) {
        $FFmpeg = (Get-Command ffmpeg -CommandType Application).Source
    }
}
$options = @($Card, $Out, '--ffmpeg', $FFmpeg, '--stop-irq', '12')
if ($PacedFtz) { $options += '--paced-ftz' }
elseif ($Ftz) { $options += '--ftz' }
python -B -u (Join-Path $tools 's185_record.py') @options
exit $LASTEXITCODE
