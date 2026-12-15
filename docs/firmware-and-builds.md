# Firmware and EG builds: repository policy

[Русская версия](firmware-and-builds.ru.md)

← [Table of contents](../README.md)

**No firmware, EG image or card image is distributed in this repository.**
This is a deliberate decision: an EG module contains Nikon code ("the archive
is private, do not publish" — a rule of the working kit, see "Provenance"),
and a GitHub repo is a publication. This document says what lives where in
the working kit and how to identify it.

## The map of "firmware" property in the workspace

| Directory | Contents | Into the repo? |
|---|---|---|
| `emulator/firmware/` | stock firmware images (encrypted packages, extracted EG, Z30/Z50) | **never** — Nikon stock |
| `emulator/firmware-builds/` | **our** patched EG builds: `install-safe/` (S0–S14), `open-gate-s40…s108/`, `usb-debug-s70r/` — each with an `INSTALL-RU.md` and a JSON manifest | **no** — Nikon code inside; see the sha256 list below |
| `emulator/output/` | about 170 more builds and diagnostic runs (`open-gate-sXX`, `diag-sXX`, `video-vX`) | **no** |
| `emulator/emulator/.local/` | card images (`sd-lab.img` and others), QEMU sessions | **no** (recreated by `create_sd.py` in a minute) |
| [`emulator/emulator/hardware-inputs/nor-s159/`](../workspace-2026-12-16/emulator/hardware-inputs/nor-s159/) | NOR partition reconstruction from camera RAM (`.bin`) + a hashed manifest | the manifest — **yes** ([hardware-evidence/nor-s159/](../hardware-evidence/nor-s159/nor-partitions.json)); the `.bin` files — no (hardware-derived data) |
| `emulator/backups/`, `.tmp/`, `dist/` | backups, temp files, executor kits | no (mentioned for completeness) |

## Key EG builds and their SHA-256

The full list — `MANIFEST.json` at the root of this repository: it is a
manifest of the working kit's artifacts with SHA-256 (**not** a list of this
repository's files); JSON manifests sit next to each build in the working
kit. The most important:

| Build | File / sha256 (prefix) | Status |
|---|---|---|
| S8 | EG1630S8… `a5c5a819251ee87a…` | 4K NORMAL does not record on it either |
| S10 | `EG1630SA.BIN` `03eef9b5…` | 4K NORMAL rejected ("Запись отменена") |
| S11 | `EG1630SB.BIN` | **camera-verified 2026-10-30**: 4K NORMAL 134.5 / HIGH 167.3 Mbit/s |
| S13 | `EG1630SD.BIN` `b3cb6829…` | **camera-verified**: three-row quality menu, all values record |
| S14 | `EG1630SE.BIN` `44bd4e23…` | **rejected by the camera** (1080p blinks) |
| S16-r1 | `EG1630SG.BIN` `aeb9739c…` | rejected, like S14 |
| K1 / K1b | boot-tested open-gate modules, [`isledovania/2026-12-03-round2-lut-opengate/b4q-og-qemu/out/patch/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-03-round2-lut-opengate/b4q-og-qemu/out/patch) | differ from stock by exactly the 2 bytes of rows 20/21 + CRC; GOP N=15 |
| [WO/S156](https://github.com/n510z/z50-sd-mods/blob/main/docs/20-Z50-SD-MENU-WS-HANDOFF-RU.md) | `mv10/apps/out/usbw/EG1630WO.BIN` `39cbfe04…` | the default run firmware |

Integrity control: the builders (`build_safe.py` and the family) check the
stock SHA and the tables before editing; `boot_health.py` stores the hashes of
the firmware actually used in every report.

The camera-side results of the open-gate S96–S108 line (the sensor-width, grid
and encoder sweeps, the preview comparisons) are dissected in
[open-gate-compare.md](open-gate-compare.md) — these are camera-behaviour
evidence, not emulator results.

## How to obtain firmware for the emulator

1. A decoded Z50 C2.60 EG (not an encrypted update package) — prepared from
   one's own camera update package; the key tool is
   `upstream/nikon-fw-key-tool`.
2. A virtual card — `tools/create_sd.py` (see [setup.md](setup.md), §5).
3. The NOR partitions — in the `hardware-inputs/nor-s159/` folder of the
   working kit (the path is in "Provenance"); `boot_health.py
   --calibration-nor` checks them against the manifest.

## Why "curate with sha256" was not done by copying

The curator's instruction assumed selective copying of the smaller patched
builds. All EG builds are ~30 MiB containers with Nikon-derived code; the
project rule "do not publish EG" takes precedence. The compromise: the names,
hashes, statuses and manifests are published here; the binaries stay in the
working kit.

## Provenance

- workspace: [`emulator`](../workspace-2026-12-16/) — the emulator working kit (the `firmware/`, `firmware-builds/`, `output/` directories from the table above).
- workspace: [`Z:\proshivka\emulator\README-RU.md`](../workspace-2026-12-16/README-RU.md) — the working rule "the archive is private, do not publish".
- workspace: [`emulator/emulator/hardware-inputs/nor-s159`](../workspace-2026-12-16/emulator/hardware-inputs/nor-s159/) — the NOR partitions (`.bin`, not part of the repository).
- workspace: `Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN` (local only) — the WO/S156 test build (SHA-256 `39cbfe04…`).
