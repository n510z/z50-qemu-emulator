# tools/ — reference copies of the scripts

[Русская версия](README.ru.md)

← [Root](../README.md)

These are **copies** of the working scripts for reading and porting, not a
self-contained package. Run as `python -I -B -X utf8`. The purpose of this
folder — to show exactly the scripts that produced the
[reports/](../reports/README.md) and the
[patches/qemu-overlay/](../patches/README.md) overlay.

## Run drivers

| Script | Origin (working kit) | Purpose |
|---|---|---|
| [`boot_health.py`](boot_health.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | the autonomous boot check: checkpoint `0x10035708`, samples every N seconds, honest milestones, firmware/QEMU hashes in the report |
| [`boot_z50.py`](boot_z50.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | launching QEMU with the camera profile (IMAGES, sd_arguments, make_output); dependencies: session_z50, run_evidence, z50_addresses |
| [`session_z50.py`](session_z50.py), [`z50_input.py`](z50_input.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | the session harness (the QEMU window, audit, the card copy) and the native MCU input (keys, power_state, lcd) |
| [`bootlog_qemu.py`](bootlog_qemu.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | QEMU log parsing |
| [`emu_watch.py`](emu_watch.py) | [`isledovania/2026-11-24-socionext-lcd/a2-emulator/src/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a2-emulator/src) | the working driver of the latest research series (November–December 2026): lens-ack + NOR + paired TG + card `snapshot=on`, LCD frames to PPM, a scheduled key press, the recorder |
| [`emurec.py`](emurec.py) | [`isledovania/2026-11-24-socionext-lcd/main/emu-video/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/main/emu-video) | the PPM→MP4 recorder (`--watch gui-latest.ppm`, segments, `--idle`); do not kill it — the moov atom is lost |
| [`create_sd.py`](create_sd.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | a 512 MiB MBR/FAT32 card (does not overwrite an existing file) |
| [`fetch_packages.py`](fetch_packages.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | downloading QEMU 10.2.4 / dependencies with hash checks |

## Building QEMU and EG

| Script | Origin (working kit) | Purpose |
|---|---|---|
| [`prepare_z50.py`](prepare_z50.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | **the Z50 model generator**: emits the [patches/qemu-overlay/](../patches/qemu-overlay) overlay from the upstream z30; all model changes go here only |
| [`build-windows.sh`](build-windows.sh) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | configure + ninja → `qemu-system-arm.exe` ([docs/build.md](../docs/build.md)) |
| [`build_safe.py`](build_safe.py) | [`emulator/tools/`](../workspace-2026-12-16/tools/) | the "safe ladder" of EG builds S0–S14 (table data only, step by step; CRC and reversibility checks; camera-verified S5/S11/S13) |
| [`build_z50.py`](build_z50.py), [`build_video_v2.py`](build_video_v2.py), [`build_video_v7.py`](build_video_v7.py) | [`emulator/tools/`](../workspace-2026-12-16/tools/) | dependencies of [`build_safe.py`](build_safe.py): the EG base, video mode tables, rules/gates |

## Dependencies

- **Workspace-only dependency (not included)**: the python libraries of the
  upstream z30 model, `display_session` and `rsp`; the harness modules
  `run_evidence`, `z50_addresses`, `session_z50` of the working tree (a copy
  of `session_z50.py` is here, but it expects its tree neighbours). Without
  them the scripts do not start at the import stage.
- `emu_watch.py` points at the working kit paths by default
  (`--emulator-dir`, `--firmware`) — overridden by arguments; the session
  directory defaults to `%LOCALAPPDATA%`.
- `bootlog_qemu.py` contains a hard-coded `sys.path.insert(0, …)` pointing to
  the USB-apps folder of the workspace (the exact path — in "Provenance") —
  the behaviour was not changed; outside the working kit the script will not
  run without an edit.
- Required but not part of the repository: a decoded EG firmware
  (`<EG1630WO.BIN>`), a card image (`<sd-lab.img>`), a built
  `qemu-system-arm.exe` — see [docs/setup.md](../docs/setup.md).

Firmware safety rule: any build intended for the camera first goes through
`photo_safety_probe.py` (in the working kit); installing it on the camera is
a separate decision of the camera owner (see [../SAFETY.md](../SAFETY.md)).

## Laboratories and tests of the research series: [lab/](lab/README.md)

290 files — the laboratories, probes and acceptance tests of the series
S13…S167 (the `test_*`, `lv_stepNN_*`, `*_probe.py`, `*_lab.py` … groups) and
the [emulator-tools/s164-exmcu/](lab/emulator-tools/s164-exmcu/README.md)
sub-folder (the bridge and probes of the EX MCU STM32F407 co-simulation,
S164–S165). Details, groupings and counters — in
[lab/README.md](lab/README.md). The "check before flashing"
`photo_safety_probe.py` from that folder is now in the repository too.

## The boot chain S157–S160: [s157-boot-chain/](s157-boot-chain/README.md)

75 files — QEMU probes with breakpoints (the startup window, MCU frames,
NVRAM, power events, the lens channel), the idempotent S157 patch builders,
the camera readers `cam_*.py` (USB FEE0/FEE2) and the static `z*` helpers.
Details — in [s157-boot-chain/README.md](s157-boot-chain/README.md).

## What is not here

The `.build/` directories and the upstream libraries themselves were not
copied: the probes and tests of [lab/](lab/README.md) form a single tree with
them, and outside the working tree part of the scripts does not start (see
"Workspace-only dependency" in the folder READMEs). The key names are in
[docs/usage.md](../docs/usage.md) and
[docs/capabilities-limits.md](../docs/capabilities-limits.md).

## Origin

The copies were taken from the emulator working kit (November–December 2026);
files are considered in sync as of the latest S167 report (2026-11-23) unless
a report says otherwise. Script licenses — in the file headers (part —
GPL-2.0-or-later, six builders — GPL-3.0-or-later; the headers are preserved).

## Provenance

- workspace: [`emulator/emulator`](../workspace-2026-12-16/emulator/) — the originals of the run drivers and the generator.
- workspace: [`emulator/tools`](../workspace-2026-12-16/tools/) — the originals of the EG builders.
- workspace: [`isledovania/2026-11-24-socionext-lcd`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/README.md) — the originals of `emu_watch.py` and `emurec.py`.
- workspace: [`mv10/apps/usb`](https://github.com/n510z/z50-firmware-re/tree/main/mv10-workspace/apps/usb) — the folder hard-coded into `bootlog_qemu.py` (`sys.path.insert`).
- workspace: [`emulator/emulator`](../workspace-2026-12-16/emulator/) — the originals of the laboratories, probes and tests of [lab/](lab/README.md) and [s157-boot-chain/](s157-boot-chain/README.md) (2026-11-05…2026-11-23).
- workspace: [`emulator/emulator/tools/s164-exmcu`](../workspace-2026-12-16/emulator/tools/s164-exmcu/) — the original of the S164–S165 co-simulation sub-folder (2026-11-20).
