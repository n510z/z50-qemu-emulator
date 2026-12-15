# hardware-evidence/ — model inputs captured from the camera

[Русская версия](README.ru.md)

← [Root](../README.md)

Small JSON snapshots of the real camera's RAM (read via the FEE2 USB debugger,
no writes) — **inputs** of the emulator models, not expected results
(rule 1 of the tech spec). The full snapshot tree — in the working kit (see
"Provenance" at the end).

| File | What it is | Who uses it |
|---|---|---|
| [`s158-battery-info.json`](s158-battery-info.json) | three 72-byte battery blocks (matching `0xc2554458`, `0xc1d896d4`, `0xc2358338`); the channel-4 frame was reconstructed from the decoder output | the MCU model, `test_boot_battery.py` (S158) |
| [`s158-orientation.json`](s158-orientation.json), [`s158-orientation-descriptor.json`](s158-orientation-descriptor.json) | the orientation sensor GPIO descriptor (resource 0x77, bit 10) | the `Z50_ORIENTATION_VARIANT=1` variant (S158) |
| [`s159-lens-replies.json`](s159-lens-replies.json) | the MCU channel-13 lens replies (a decoded snapshot) | `--lens-ack` (S159) |
| [`s160-calibration-version.json`](s160-calibration-version.json) | the calibration version from NOR | `--calibration-nor` (S160) |
| [`nor-s159/nor-partitions.json`](nor-s159/nor-partitions.json) | the NOR partition manifest (bases, sizes, SHA-256) | `boot_health.calibration_nor()`; the `.bin` files themselves are not part of the repo |

The boundary: camera data is never fed into the models as an "expected
result"; a failing hardware check is not refuted by a green stand test
([AGENTS.md](../AGENTS.md)).

## Provenance

- workspace: [`emulator/hardware-evidence`](../workspace-2026-12-16/hardware-evidence/) — the full tree of camera RAM snapshots these files were curated from.
