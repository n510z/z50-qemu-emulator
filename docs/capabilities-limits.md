# Emulator capabilities and limits

[Русская версия](capabilities-limits.ru.md)

← [Table of contents](../README.md)

State as of S167 (2026-11-23) + the decisions of the 2026-12-04 series. The
honesty principle — [AGENTS.md](../AGENTS.md): an answer instead of a device is
only an option marked as a hypothesis; the outcome is rejected / unknown /
emulation error; an unmodeled stage never becomes a "success".

## What the emulator is good for right now

1. **Boot survival of builds.** "The firmware booted / hung / crashed" is the
   main question before flashing a camera. Example: the WO-A1 candidate
   (menu from card) — clean QEMU boot and the slot filled (series of 2026-12-04).
2. **Video mode selector logic.** The table `0x106459CC` (30 × 0x1C), the
   selector `0x103542DC`, rows 20–23 (unused 720p rows).
3. **Encoder configuration.** The firmware configures the `0x24070000` window —
   the accesses are visible, the protocol is checked against the abaeyens
   model (see [sources-audit.md](sources-audit.md), §3: IRQ 110, the handler
   `0x102bed12`, the mask `0x1ffeb0`, NAL rings — all match).
4. **Memory contracts.** The consumers of T1/T2 buffers, the IMP rectangle,
   the downscaled copies — `downstream_contract_lab.py` executes the real code;
   "no conflicts" = `recording_outcome=unknown`, not "recording works".
5. **The loader tripwire.** Modules with patched code in `0x103542DC..+0xE8`
   (the selector lives there) are rejected by the loader — a trust-patch flag
   is needed. An important check for open-gate builds (K1/K1b).
6. **Reading what the firmware writes.** TG/RAW registers, the MMIO observer
   (`Z50_CAPTURE_OBSERVE=1`), FAT on the virtual card.

## What the emulator does NOT do (and what to use instead)

| Does not do | Why | What to check with instead |
|---|---|---|
| MOV recording | No sensor → ISP → encoder → MOV path; REC is rejected by the firmware (mask 0xD0A4; bit 0x4000 matches the camera) | Unicorn stands (`recording_lab.py`) execute the real start-check code; on camera — the camera owner only |
| A live image from the sensor | No sensor driver data (blobs in NOR, not in EG), no TG/RAW-DMA frame generator | A synthetic scene (`mkscene.py`, `--frame-image`) — for DMA mechanics only |
| Menus | The firmware sits in the "Err" error state; menu keys do nothing | Diagnosing the error cause is step 0 of the plan (see [sources-audit.md](sources-audit.md), §7) |
| A real encoder | No public source has the EXPEED encoder algorithms | A host codec (x264) following the WonderLantern EXPEED 7 architecture — bitrate and limits (≈1.28–1.31 M macroblocks/s) are not reproduced |
| Screen timing | `Z50_LCD_SCANOUT_TEST` is a scanout hypothesis; a previously recorded fact: do not set the flag | Screen frames are a "functional hypothesis" (display.c:3374–3377) |

## Known states

- Power: 0 → 1 → 2 → 3 → 4. The 2→3→1 bounce was caused by two notifications:
  index 14 (calibration version — closed by the NOR partition `0x3b`) and
  index 8 (sensor timeout — closed by paired TG). Power state 4 is now reached
  autonomously (S167).
- Readiness mask: bits 4 and 1 are cleared (MCU channel 4 with the battery;
  the orientation sensor, an MMA8452Q-compatible model), bits 2 and 8 are
  historical — see S158.
- Card: mounts natively, the firmware creates `NIKON001.DSC`, `/DCIM`,
  `/NIKON/Z_50`; file writing works, MOV does not.

## What is missing for "recording a movie" (the E1–E4 audit plan)

0. Clear the QEMU error state (REC rejected, menus do not open).
1. A Unicorn stand with the real encoder-driver code against the ported model
   (the first-frame questions, `0x4FC`, status bits 16/17).
2. The encoder model port: `nikon-z50-h264.h`, a hook in `z50_v6_h264_access`,
   **IRQ 110** (the hook in `nikon-z50-display.c` currently raises 106 — dead
   code), the frame from the resizer.
3. (optional) A real encoder from OpenIPC/qemu-bench instead of a frame copy.
4. (optional) Playback of what was recorded (the `nikon-wave5-decode.h` sample
   in z8).

The decisions about direct edits of the working QEMU tree and about
downloading qemu-bench are still open (as of 2026-12-04: not granted; the
tree path is in "Provenance").

## Provenance

- workspace: [`emulator/emulator/qemu`](../workspace-2026-12-16/emulator/qemu/) — the working QEMU tree with the overlay (direct edits not granted as of 2026-12-04).
- workspace: [`emulator/emulator`](../workspace-2026-12-16/emulator/) — the working stand probes (`recording_lab.py`, `downstream_contract_lab.py`, `mkscene.py`).
