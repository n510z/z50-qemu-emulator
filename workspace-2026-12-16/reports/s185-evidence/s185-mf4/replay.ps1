# Run the original S185 delayed-lens test from any working directory.
# Set TEST_FFMPEG or put ffmpeg on PATH before starting.
$ErrorActionPreference = 'Stop'
$tools = Join-Path $PSScriptRoot '..\..\..\..\open+lut\s174-tools'
$card = Join-Path $env:TEMP 's174\s179-32k.img'
$out = Join-Path $env:TEMP ('s174\mf4-' + (Get-Date -Format yyyyMMdd-HHmmss))
$oldQuiet = $env:Z50_MMIO_QUIET
try {
    $env:Z50_MMIO_QUIET = '1'
    $options = @'
--compact
--lv-diagnostics
--device Z50_PPC_FRAME_EDGE=1
--virtual-lens
--mode-dial M
--attach-ms 600000
--device Z50_MVD_MODEL=1
--device Z50_PPC_DRAIN_MODEL=1
--device Z50_PPC_PAIR_TG=1
--device Z50_PPC_STREAM_PERIOD_NS=66666668
--device Z50_IIP_FE_SYNC=1
--device Z50_EXMCU_HOLD_MS=250
--wi
--device Z50_LENS_PROFILE=ftz
--device Z50_IMP_STREAM=1
--device Z50_IIP_CH1_LATENCY=1
--iip-jobs
--sd-copy
--initial-key-ms 1900
--icount-shift 5
--device Z50_IDMAC_ERROR_IRQ=1
--ready-sequence 40
--require-card
--boot-timeout 75
--ready-point 0x102ffc28
--point 0x101bada4
--ready-point 0x1013bc82
--ready-point 0x1013bfde
--ready-point 0x10255c44
--ready-point 0x10368c36
--ready-point 0x10255c82
--ready-point 0x1026e104
--ready-point 0x10276caa
--ready-point 0x102f17d0
--ready-point 0x1026cf3e
--ready-point 0x102772ee
--ready-point 0x104d60aa
--ready-point 0x10256f12
--ready-point 0x10294f34
--rtc 2026-12-12T12:34:56
--ready-point 0x104d6062
--ready-point 0x1026cf94
--ready-point 0x1026cf9e
--ready-point 0x1026cfb6
--ready-point 0x102ffcc6
--ready-point 0x1014909c
--ready-point 0x1026e27c
--ready-key rec
--ready-point 0x10148464
--ready-point 0x10204474
--ready-point 0x101fd3b2
--ready-point 0x10202702
--ready-point 0x101448d2
--ready-point 0x1040d03a
--ready-point 0x10277354
--ready-point 0x104d60ba
--ready-point 0x102bed12
--ready-point 0x104d57c8
--ready-point 0x10277360
--device Z50_CAPTURE_OBSERVE=h264
--device Z50_AUDIO_DMA=1
--ready-key rec
--record-seconds 10
--point 0x101f3aec
--point 0x10242d66
--point 0x10242d9e
--point 0x100b1fa8
--point 0x102098b8
--device Z50_H264_STREAM=1
--device Z50_H264_FPS=15
--device Z50_H264_PREVIEW=1
'@
    $arguments = $options -split '\s+'
    python -B -u (Join-Path $tools 's174_trace.py') $card $out --seconds 260 @arguments
    if ($LASTEXITCODE) { throw "Trace failed. See $out" }
    python -B (Join-Path $tools 's185_movie.py') $out
    if ($LASTEXITCODE) { throw "Missing or undecodable video. See $out" }
    Write-Output $out
} finally {
    $env:Z50_MMIO_QUIET = $oldQuiet
}
