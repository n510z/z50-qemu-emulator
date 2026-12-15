# tools/s157-boot-chain/ — the boot-chain probes S157–S160

[Русская версия](README.ru.md)

← [tools/](../README.md)

The diagnostic scripts of the sessions of 2026-11-18…20 (S157–S160): searching
in QEMU, with breakpoints, for what autonomous firmware boot was missing — the
MCU power-on frames, NVRAM and settings, NOR calibration, power events and the
lens channel. The probes led to the channel-4 type-3 frame (S158), the
orientation sensor model and `--lens-ack` (S159), the NOR calibration with the
SD image (S160); the series was completed by S167: paired TG, all 8 stages,
power state 4. The session rows — [docs/history.md](../../docs/history.md);
the status documents —
[S158-STATUS.md](../../docs/archive/project/S158-STATUS.md),
[S159-STATUS.md](../../docs/archive/project/S159-STATUS.md),
[S167-STATUS.md](../../docs/archive/project/S167-STATUS.md); the run reports —
[reports/](../../reports/README.md) (`boot-health-s158…s160`, `probe-s157-*`).

## Status legend

| Tag | Meaning |
|---|---|
| `[CAM]` | confirmed on the physical camera (log lines, files, photos) |
| `[QEMU]` | executed by real firmware code in QEMU |
| `[UNI]` | executed in Unicorn / on a host stand with stub services |
| `[STATIC]` | derived from image bytes / disassembly — not executed |
| `[HYP]` | hypothesis, unverified |
| `[PLANNED]` | planned, not done |

## Contents

The complete list with sizes, dates, first comments, imports and flags —
[FILES.tsv](FILES.tsv) (75 files, 2026-11-18…2026-11-20; no duplicates —
checked mechanically). Groups:

| Group | Files | What it does | Examples |
|---|---|---|---|
| `probe_*` | 52 | QEMU probes with breakpoints: the power-on startup window and screen, the MCU frames and status, NVRAM/settings, power events, the lens channel (command 0x38), the orientation sensor, APPCTL; `probe_s157*`…`probe_s160_*` are the session acceptance probes, many `probe_s159_*` are variations of one observation template (the historical record of a hypothesis sweep) | [`probe_s157.py`](probe_s157.py), [`probe_s159_lens.py`](probe_s159_lens.py), [`probe_s160_nor_load.py`](probe_s160_nor_load.py) |
| `patch_*` | 3 | idempotent patch builders of the S157 additions: the EX MCU power frames (`Z50_EXMCU_BOOT_FRAMES`) and `camera_status_env()` | [`patch_input_s157.py`](patch_input_s157.py), [`patch_prepare_s157.py`](patch_prepare_s157.py) |
| `cam_*` | 3 | read-only reads of the camera RAM and NVRAM over the USB service channel FEE0/FEE2 (S70R-class debug builds): cross-checking QEMU against the camera | [`cam_dump.py`](cam_dump.py), [`cam_nvram.py`](cam_nvram.py) |
| `z*` | 14 | static helpers over the EG image (Thumb): branches, callers, literals, constants, the property table | [`zfind.py`](zfind.py), [`zbr.py`](zbr.py), [`zprop.py`](zprop.py) |
| others | 3 | [`keybody.py`](keybody.py) (the MCU channel-2 key body), [`manual_build.py`](manual_build.py) (rebuilding `qemu-system-arm.exe` without meson), [`qemu_read.py`](qemu_read.py) (booting the camera profile + reading RAM) | [`qemu_read.py`](qemu_read.py) |

## How to run

- Interpreter: `python -I -B -X utf8 <script>`. Imports: the emulator harness
  `session_z50`, `z50_input`, `record_probe` — working-tree neighbours (copies
  of `session_z50.py` / `z50_input.py` exist in [tools/lab/](../lab/README.md));
  `unicorn` — only `keybody.py`.
- **Workspace-only dependency (not included)**: `z50_remote` — the USB client
  of the service channel, needed by `cam_*.py`; without it they do not start.
- **Workstation paths**: 74 of the 75 scripts carry hard-coded paths of the
  research workstation (the `USERPATH` flag in FILES.tsv; the only exception
  is `probe_s159_i2c.py`). Edit the paths at the top of a script before
  running it.
- **Firmware images are not part of the repository**: 68 scripts reference
  EG, NOR or SD-card images (the `FWREF` flag); names and SHA-256 — in
  [docs/firmware-and-builds.md](../../docs/firmware-and-builds.md).

## Status

One-day diagnostic probes S157–S160, the record of how the session conclusions
were obtained; not maintained. The probes work with diagnostic input to QEMU
(camera frames/status as inputs), not with a "camera model" — for the wording
of the conclusions see the chronicle. `cam_*.py` touch the physical camera:
memory reads only over the USB service channel of a debug build; the camera
handling rules — [SAFETY.md](../../SAFETY.md), installing debug builds is a
separate decision of the camera owner.

## License

Licenses — in the file headers, where present (no headers were added or
removed). The repository license is GNU GPL v2.0 or later (the
[COPYING](../../COPYING) file in the repository root; details — in the root
[README.md](../../README.md), section "License and rights").

## Provenance

- workspace: [`emulator/emulator`](../../workspace-2026-12-16/emulator/) — the originals of the probes
  and patch builders of this folder (FILES.tsv: dates 2026-11-18…2026-11-20).
