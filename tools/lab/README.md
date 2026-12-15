# tools/lab/ — laboratories, probes and tests of the emulator research series (S13…S167)

[Русская версия](README.ru.md)

← [tools/](../README.md)

The working scripts of the Z50 emulator research series: bounded Unicorn and
QEMU laboratories, one-off probes of the boot and live-view chains, acceptance
and regression tests of the EG builds and of the device model. This folder is
the historical record of "how each result was obtained" across the series
S13…S167; it is not maintained and not a self-contained package. The chronicle
of the results — [docs/history.md](../../docs/history.md); the session reports
— [docs/archive/research/README.md](../../docs/archive/research/README.md)
(S110…S136); the run reports — [reports/](../../reports/README.md)
(S157…S167); the outcome of the series —
[S167-STATUS.md](../../docs/archive/project/S167-STATUS.md).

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
[FILES.tsv](FILES.tsv) (290 files: 244 in this folder + 46 in
[`emulator-tools/s164-exmcu/`](emulator-tools/s164-exmcu/); no duplicates — checked mechanically). Groups by
name pattern:

| Group | Files | What it does | Examples |
|---|---|---|---|
| `test_*` | 124 | acceptance and regression, "the build is fit before flashing": inside, 62 `test_open_gate_s*` (EG builds S15…S143), 10 `test_diag_s*` (logger builds S20…S58), 4 `test_usb_*` (the S69/S70R debug channel), 4 `test_boot_*` (battery, calibration, lens), 3 `test_apps_s*` (NES.NKA, S140…S145), 2 `test_ptp_*` (S110–S111); the rest are model units ([`test_2016_model.py`](test_2016_model.py), [`test_frame_device.py`](test_frame_device.py), [`test_lcd_camera_layout.py`](test_lcd_camera_layout.py), `test_orientation_*.py`) | [`test_open_gate_s120.py`](test_open_gate_s120.py), [`test_diag_s28.py`](test_diag_s28.py), [`test_usb_debug_s70r.py`](test_usb_debug_s70r.py) |
| `lv_stepNN_*` | 48 | runners and probes of the live-view startup chain, steps 22–46 (sessions S110–S113): who writes the pool tables, the mode gate, the TG poll, the producer of the StartLV error 5 | [`lv_step39_runner.py`](lv_step39_runner.py), [`lv_step45_probe.py`](lv_step45_probe.py), [`lv_step46_runner.py`](lv_step46_runner.py) |
| `*_probe.py` | 19 | one-off probes in full QEMU or Unicorn: the record path, storage, watchpoints, MMIO traces | [`record_probe.py`](record_probe.py), [`storage_probe.py`](storage_probe.py), [`watch_probe.py`](watch_probe.py) |
| `s<NN>_*` | 8 | single-session probes: the RAW hook (S36/S37), the sensor window (S49), pasp (S57), the native S69/S70R table, the filter sweep (S111) | [`s36_hook_probe.py`](s36_hook_probe.py), [`s69_native_probe.py`](s69_native_probe.py), [`s111_filter_b_sweep.py`](s111_filter_b_sweep.py) |
| `*_lab.py` | 12 | bounded computational laboratories: native helpers without a full boot — geometry contracts, pipeline consistency, the sensor window rule | [`pipeline_consistency_lab.py`](pipeline_consistency_lab.py), [`recording_lab.py`](recording_lab.py), [`window_rule_lab.py`](window_rule_lab.py) |
| `*_evidence.py` | 3 | parsing of passive evidence: build identity, guest exceptions, ordered MMIO transactions | [`build_evidence.py`](build_evidence.py), [`guest_evidence.py`](guest_evidence.py), [`mmio_evidence.py`](mmio_evidence.py) |
| `run_*` | 5 | runners: [`run_evidence.py`](run_evidence.py), [`run_tests.py`](run_tests.py) and three wrappers `run_photo_safety_s12*.py` that drive [`photo_safety_probe.py`](photo_safety_probe.py) for S122–S124 without editing the tree | [`run_tests.py`](run_tests.py), [`run_photo_safety_s122.py`](run_photo_safety_s122.py) |
| others | 25 | infrastructure and models: the generator [`prepare_z50.py`](prepare_z50.py), the launcher [`boot_z50.py`](boot_z50.py), the harness [`session_z50.py`](session_z50.py) / [`z50_input.py`](z50_input.py) / [`z50_addresses.py`](z50_addresses.py), the console and live screen [`camera_console.py`](camera_console.py) / [`live_camera.py`](live_camera.py) / [`control_z50.py`](control_z50.py) (S110, S154), the virtual PTP [`ptp_socket_server.py`](ptp_socket_server.py) / [`ptp_virtual_session.py`](ptp_virtual_session.py) (S110–S111), the ARM926 gamepad model [`arm926_hidh_model.py`](arm926_hidh_model.py) (S145), utility scripts ([`fat_list.py`](fat_list.py), [`soak_boot.py`](soak_boot.py), [`slow_host.py`](slow_host.py), [`task_stacks.py`](task_stacks.py), [`verify_boot_pair.py`](verify_boot_pair.py), [`capture_mmio_trace.py`](capture_mmio_trace.py), [`sensor_source.py`](sensor_source.py), [`pipeline_v9.py`](pipeline_v9.py), [`pyramid_contract.py`](pyramid_contract.py), [`sensor_capture_contracts.py`](sensor_capture_contracts.py), [`final_scaler_model.py`](final_scaler_model.py), [`nes_cost_probe_s142.py`](nes_cost_probe_s142.py), [`extract_resizer_inputs.py`](extract_resizer_inputs.py), [`fetch_python_ranges.py`](fetch_python_ranges.py)) | [`prepare_z50.py`](prepare_z50.py), [`boot_z50.py`](boot_z50.py), [`camera_console.py`](camera_console.py) |
| [`emulator-tools/s164-exmcu/`](emulator-tools/s164-exmcu/) | 46 | the bridge and probes of the EX MCU STM32F407 co-simulation (S164–S165) — details in the [sub-folder README](emulator-tools/s164-exmcu/README.md) | [`ex_mcu.py`](emulator-tools/s164-exmcu/ex_mcu.py), [`bridge.py`](emulator-tools/s164-exmcu/bridge.py), [`run_cosim.sh`](emulator-tools/s164-exmcu/run_cosim.sh) |

## How to run

- Interpreter: `python -I -B -X utf8 <script>` (as for the other scripts of
  [tools/](../README.md)). Dependencies — from the imports column of
  FILES.tsv: `unicorn` and `capstone` (executing native blocks, disassembly),
  `numpy` / `PIL` (frame and pixel probes), `ctypes` (C models).
- **Workspace-only dependency (not included)**: the working-tree modules the
  imports point to — `build_z50`, `z50_native`, `z50_params`,
  `build_open_gate_s*`, `build_diag_s*`, `build_usb_debug_s*`, `read_diag_s*`,
  `display_session`, `rsp` and others. Without the working-tree neighbours
  (`.build/`, the upstream libraries) the scripts do not start at these
  imports.
- **Workstation paths**: 7 of the 244 scripts of this folder and 20 of the 46
  scripts of [`emulator-tools/s164-exmcu/`](emulator-tools/s164-exmcu/) carry hard-coded paths of the
  research workstation (the `USERPATH` flag in FILES.tsv). Edit the paths at
  the top of a script before running it.
- **Firmware images are not part of the repository**: 129 scripts reference
  EG, NOR or card images (the `FWREF` flag). Names and SHA-256 — in
  [docs/firmware-and-builds.md](../../docs/firmware-and-builds.md).

## Status

Historical research scripts of the series S13…S167 (November 2026): the record
of how each result was obtained. Not maintained; part of them expects the
working tree and will not run outside it. A passing `test_*` is an acceptance
run on the model, in Unicorn or QEMU, not a camera check: the evidence classes
`[CAM]` / `[QEMU]` / `[UNI]` / `[STATIC]` are recorded in the linked
documentation, not in the tests.

Safety: run any build intended for the camera through `photo_safety_probe.py`
(a copy is here) first; installing it on the camera is a separate decision of
the camera owner, the rules — [SAFETY.md](../../SAFETY.md).

## License

Script licenses — in the file headers (99 files carry
`SPDX-License-Identifier: GPL-2.0-or-later`, 85 files `GPL-3.0-or-later`; the headers are kept
as they are, nothing was added or removed). The repository license is GNU GPL v2.0 or later (the
[COPYING](../../COPYING) file in the repository root; details — in the root
[README.md](../../README.md), section "License and rights").

## Provenance

- workspace: [`emulator/emulator`](../../workspace-2026-12-16/emulator/) — the originals of the
  laboratories, probes and tests of this folder (FILES.tsv: dates
  2026-11-05…2026-11-23).
- workspace: [`emulator/emulator/tools/s164-exmcu`](../../workspace-2026-12-16/emulator/tools/s164-exmcu/) — the original
  of the S164–S165 co-simulation sub-folder (files of 2026-11-20).
