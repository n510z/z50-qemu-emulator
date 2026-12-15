# Nikon Z50 documentation: index (updated 2026-11-03)

[Русская версия](INDEX.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-11-03.

## Current, 2026-11-05

- [EXPERIMENTS-S1-S108.md](EXPERIMENTS-S1-S108.md): summary of experiments S1–S108.
- [TZ-S109.md](TZ-S109.md): tasks on the firmware and the emulator.

Reading order for a new participant: this file → "Status" below →
[FIRMWARE-AND-EMULATOR.md](FIRMWARE-AND-EMULATOR.md) → [OPEN-GATE-ROADMAP.md](OPEN-GATE-ROADMAP.md) → the experiment log.
The working rules and the full chronology of builds S1…S79 — [AGENTS-docs-log.md](../raw/AGENTS-docs-log.md).

## Status as of 2026-11-03

| Area | What is confirmed | What is not confirmed |
|---|---|---|
| Best working open gate | S57: 4K 5600×3633 → 3840×2160, pasp 56:65, ~98 % of the height, verified on the camera | Square-pixel 3:2 and 100 % of the height |
| Width 3446 (S71–S79) | The resizer passes the frame at b=738 (S73–S79); IMP0 is configured 3446×2268 | Dual IMP: both IMPs give status 0x2000 after the first column of tiles (S78), IMP0 raises error 0x100, recording hangs |
| USB debugger | FEE0/FEE1/FEE2 reading in video, FEE3 — one word into the RAM substitution area, build identification from ROM | FEE0 reading hung on S76; after a recording failure the USB may disappear (S79) |
| Emulator | 261 tests, 0 skipped — both in the emulator folder and in the project after the transfer (`reports/v11-port-tests.json`, QEMU `fff22050…`); RAW-DMA, resizer 3446×2268 with b=738, native IMP ISR/callbacks | Natural StartLV, IMP pixel processing, H.264, MOV |

## Firmware and the video path

- [FIRMWARE-AND-EMULATOR.md](FIRMWARE-AND-EMULATOR.md) — the path diagram: sensor (ch8 SPI) → TG/RAW →
  resizer T1/T2 → IMP0/IMP1 → final ISP → H.264 → MOV; what is modelled.
- [`../research/Z50-FIRMWARE-MANUAL-RU.md`](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md) — the general firmware reference (document not included).
- [`../research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md) — the detailed open gate log up to S50 (document not included).
- [../emulator/OPEN-GATE-REAL-RESOLUTION.ru.md](../emulator/OPEN-GATE-REAL-RESOLUTION.md) — the places of the 3840×2160 size.
- [`../research/EG-ATLAS-RU.md`](../../../workspace-2026-12-16/docs/research/EG-ATLAS-RU.md), [`firmware-atlas/INDEX.md`](../../../workspace-2026-12-16/docs/firmware-atlas/INDEX.md) — the EG index (SQLite) (documents not included).
- [`../research/TKERNEL-S27-RU.md`](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md), [`tkernel-library/INDEX.md`](../../../workspace-2026-12-16/docs/tkernel-library/INDEX.md) — the T-Kernel ABI (documents not included).

## Open gate

- [OPEN-GATE-ROADMAP.md](OPEN-GATE-ROADMAP.md) — throughput, limitations, stages.
- [IMP-2000-INVESTIGATION.md](IMP-2000-INVESTIGATION.md) — the analysis of status 0x2000 after S78.
- [V11-CAMERA-AND-S78.md](V11-CAMERA-AND-S78.md) — the experiments of 2026-11-03 (1080p60 control, S77, S78).
- [S79-CAMERA.md](S79-CAMERA.md) — the S79 experiments: snapshot before IMP activation, +0x218…+0x224 = 0.
- `../output/open-gate-s87/INSTALL-RU.md` — **S87: block width 0x2020 (table 0x11304ec8) over USB; verification of the found discrepancy** (document not included).
- `../output/open-gate-s86/INSTALL-RU.md` — S86: S85 + reading the registers of the video path blocks over USB (search for the consumer of the width 4000) (document not included).
- `../output/open-gate-s85/INSTALL-RU.md` — S85: S84 + the number of IMP tiles over USB (check of "columns per IMP") (document not included).
- `../output/open-gate-s84/INSTALL-RU.md` — **S84: the universal build, 4K path parameters over USB without re-flashing** (client `tools/z50_usb/z50_params.py`) (document not included).
- [USB-LIVE-PARAMS-PLAN.ru.md](USB-LIVE-PARAMS-PLAN.md) — the plan of the universal build.
- `../output/open-gate-s83/INSTALL-RU.md` — S83: width 3440 (multiple of 16), a check of the divisibility hypothesis (document not included).
- `../output/open-gate-s82/INSTALL-RU.md` — S82 (3446) and S82c (4000, control): the log of all IMP events with state registers (document not included).
- `../output/open-gate-s81/INSTALL-RU.md` — S81: 3446 in a single IMP — 0x2000 at the end of the frame there too, the dual mode is not the cause (document not included).
- `../output/open-gate-s80/INSTALL-RU.md` — the control S80 (width 4000 + the same snapshot): recorded 4K; the +0x218 zeros in S79 turned out to be a consequence of the failure (the first frame received the correct addresses) (document not included).

## Emulator

- [../emulator/README.ru.md](../emulator/README.md) — the main emulator README (launch, flags).
- [EMULATOR-V11-README.md](EMULATOR-V11-README.md) — the README of the updated emulator
  (`%USERPROFILE%\Desktop\emulator`), transferred on 2026-11-03.
- [V10-INTEGRATION-REVIEW.md](V10-INTEGRATION-REVIEW.md), [VERIFICATION-LOCAL-V10.md](VERIFICATION-LOCAL-V10.md) —
  what was integrated from v10 and how it was verified.
- [../emulator/AUDIT-V8.ru.md](../emulator/AUDIT-V8.md), [`../research/EMULATOR-TZ-v10-RU.md`](../../../workspace-2026-12-16/docs/research/EMULATOR-TZ-v10-RU.md) — the technical assignment and the audit (the second document is not included).

## USB debugging

- [`../tools/z50_usb/INSTRUCTION-RU.md`](../../../workspace-2026-12-16/tools/z50_usb/INSTRUCTION-RU.md), [`../research/PTP-DEBUGGER-RU.md`](../../../workspace-2026-12-16/docs/research/PTP-DEBUGGER-RU.md) (documents not included).
- `../output/usb-debug-s70r/INSTALL-RU.md` — S70R, the base for rollback (document not included).
- Scripts: `z50_firmware_identity.py` (which build is installed — always first),
  `z50_sequence_capture.py` (snapshots before/during/after recording),
  `z50_post_hang_read.py` (read-only after a hang), `read_s77_irq.py`.

## External materials

- [DOCX-REVIEW.md](DOCX-REVIEW.md), `source-extracts/` (not included) — the analysis of two Word documents
  (the data on the Z6 and other cameras in them is not transferred to the Z50 without verification).
- `external/` (not included) — a user document on emulation (a general M10V analogy).

## Evidence rules (short)

The `S70R` protocol answer is not build identity: verify ROM.
A successful Stop answer does not prove that recording stopped. A frame passing
through the resizer, a QEMU boot, or a correct size does not prove a MOV recording.
Post-failure RAM is not substituted into the emulator as a normal start.
A failure, an unknown outcome and an emulation error are reported separately.
