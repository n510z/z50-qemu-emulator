# S167: evidence probes run again, power reaches 4, recording inhibit mask matches the camera, 2026-11-23

[Русская версия](S167-STATUS.ru.md)

> Archival document. Original: emulator project root (S167 status), 2026-11-23.

**The emulator has not been brought to 100 %.** Menu/LV/MOV recording by the firmware itself are not confirmed.

## Fixed: QEMU would not start from the Python probes

`emulator/run_evidence.py: qemu_path()` looked for the MinGW DLLs in `<workspace>\emulator\.toolchain\msys64` (folder empty)
and `C:\msys64`. Any probe with `Session` failed: "QEMU exited before opening its debugger", empty `devices.log`,
Windows code 0xC0000135 (missing DLL). Now only folders that actually contain `libglib-2.0-0.dll` are used: `Z50_MINGW_BIN`,
the built-in one, `~/Desktop/emulator/.toolchain/msys64/mingw64/bin`, `C:/msys64/mingw64/bin`. Manual PATH setup
is no longer needed.

## New: `boot_health.py --paired-tg`

Previously the paired TG events (IRQ 87, `Z50_TG_PERIODIC_TEST=1`, `Z50_TG_PAIRED_TEST=1`) were enabled only together with
`--frame-image`. Now they can be enabled separately with the `--paired-tg` flag (per [`docs/POWER-INPUT-SENSOR-RU.md`](../docs/POWER-INPUT-SENSOR.md) they
clear notification 8 — the sensor setup timeout). Pixel timing is not established by this.

## Standalone boot: all 8 stages, power 4

| Run | Power | Screen |
|---|---|---|
| `--lens-ack` ([`reports/boot-health-s160-pathfix.json`](../../../workspace-2026-12-16/reports/boot-health-s160-pathfix.json)) | 1 | stock video screen, no "Err" |
| `+ --calibration-nor --sd-image` ([`reports/boot-health-s160-sd-nor.json`](../../../reports/boot-health-s160-sd-nor.json)) | 1 | same + "Err" at the bottom |
| `+ --calibration-nor --paired-tg --sd-image` ([`reports/boot-health-s167-nor-tg-sd.json`](../../../reports/boot-health-s167-nor-tg-sd.json)) | **4** | same + "Err" |

Only in the third run did power reach 4 (as on the camera). So both notifications that returned the state machine
2→3→1 are now cleared: index 14 (calibration version) via NOR, index 8 (sensor timeout) via the paired
TG. `boot_health` passed in full (`passed: true`, unmet empty). Firmware EG1630WO (sha 39cbfe04…).

## Why recording is inhibited (mask 0xD0A4)

The video recording inhibit mask builder is `0x1034fb54` (the camera returns the same value over PTP as 0xD0A4).
Bits 0–3 — card state from `0x1038743c → 0x10256984`: byte `0xc18e70c0` (if ≠ 0, the card bits are skipped) and
word `0xc18e70c4` (slot 0). Then: 0x1000 — enlarged LV (`0x1016c2ae` byte +0x19), 0x2000 — `0x1032c2ba() == 0`,
0x4000 — not the application mode (`0x102e2648() == 0`, PTP only), 0x10000 — special mode 0x2013.

## REC button (`emulator/rec_ui_probe.py`)

The probe: boot, wait for OSD, LCD frame, read the mask (call 0x1034fb54 through the debugger, without writing to the guest),
press REC the stock MCU way (`z50_input.live_key`), another frame and mask, list of new files on a one-shot copy of the card.

| Run | Power | Mask before/after | REC | Card |
|---|---|---|---|---|
| [`reports/rec-ui-probe-s160.json`](../../../workspace-2026-12-16/reports/rec-ui-probe-s160.json) (no NOR/TG) | 1 | 0x0 / 0x0 | not started | NIKON001.DSC, DCIM, NIKON/Z_50 |
| [`reports/rec-ui-probe-s167-nor-tg.json`](../../../reports/rec-ui-probe-s167-nor-tg.json) | **4** | **0x4000 / 0x4000** | not started | same |

**0x4000 matches the camera:** a live D0A4 read on the camera in video mode = 0x4000 (S69/S70R, [AGENTS.md](../raw/AGENTS-workflow-log.md)). Bit 14
matters only for PTP-based recording and does not block the button. The mask 0 in the first run is an artifact of power 1, not "allowed".

Recording still **does not start** (rejected; this is not an emulation error): the REC icon is crossed out, the time shows "[--m--s]",
"Err" blinks at the bottom (visible on the frame before the press, gone on the frame after the press). The card is mounted the stock way: the firmware
itself created NIKON001.DSC, /DCIM, /NIKON/Z_50.

## What is next

1. Find what draws the crossed-out REC and "--m--s" at mask 0x4000. Candidates: remaining-time calculation (card
   capacity 512 MB / bitrate), missing lens data (lens ack without data — a camera without a lens also shows
   a crossed-out camera), "Err" as a frame-counter error.
2. Only after that — the REC path → video recording service → encoder → MOV (`recording_lab.py`, separate evidence).

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
