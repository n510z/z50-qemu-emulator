# The `Z:\proshivka` workspace map

[Русская версия](workspace-map.ru.md)

← [Table of contents](../README.md)

This repo showcases part of a larger workspace. The map helps to find the
originals and to understand what was not included. Z: is a network drive:
recursive `find`/`grep`/`du` on it is forbidden (it hangs); only per-directory
`ls`.

## The emulator (the source of this repo)

| Path | Contents |
|---|---|
| [`emulator/`](archive/emulator/) | the kit root: [AGENTS.md](../AGENTS.md) (the policy), MANIFEST.json, the tech spec and S158–S167 statuses, docs/, tools/, reports/, hardware-evidence/, firmware*, upstream/, output/ |
| [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | the working directory: `prepare_z50.py` (the generator), `qemu/nikon-z50-*` (the generated overlay), 264 harness/probe/test files, `.build/` (the build), `.local/` (cards, sessions) |
| `emulator/emulator/.build/build/qemu-system-arm.exe` | the built QEMU (not part of the repo) |
| [`emulator/reports/`](../workspace-2026-12-16/reports/) | 426 run reports (boot-health, tests, probe); samples curated into [reports/](../reports) |
| [`isledovania/2026-11-24-socionext-lcd/a2-emulator/src/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a2-emulator/src) | [`emu_watch.py`](../tools/emu_watch.py) (the working driver), `encmodel.h/encmodel_test.c` (an encoder model), `mkscene.py`, `mp4build.py` |
| [`isledovania/2026-11-24-socionext-lcd/main/emu-video/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/main/emu-video) | [`emurec.py`](../tools/emurec.py) (the PPM→MP4 recorder), tests |
| [`isledovania/2026-12-04-emu-sources/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources) | the E1–E4 sources-audit reports (copied into [docs/sources-audit/](sources-audit)) |
| [`isledovania/2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md) | the audit final report (copied) |

## Neighbouring topics (separate repos in the series)

| Topic | Where in the workspace | Repo |
|---|---|---|
| Open gate 3840×2560 | [`isledovania/2026-12-03-round2-lut-opengate/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-03-round2-lut-opengate), [`mv10/docs/`](https://github.com/n510z/z50-firmware-re/tree/main/mv10-workspace/docs) | [z50-open-gate](https://github.com/n510z/z50-open-gate/blob/main/README.md) |
| Linux kernel / the kernel qemu VM | [`линукс/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/linux-r1-r102) (incl. `run-qemu.ps1`) | [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md) |
| SAPP / apps from card | — | [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.md), [z50-apps-menu](https://github.com/n510z/z50-apps-menu/blob/main/README.md) |
| Firmware reverse engineering | [`firewere/`](https://github.com/n510z/z50-firmware-reconstruction/blob/main/README.md) (decompilation; grep forbidden — look up via `firmware/INDEX.csv`), [`mv10/sources/`](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.md) | [z50-firmware-re](https://github.com/n510z/z50-firmware-re/blob/main/README.md) |
| Ghidra: dependencies and the search method | — | [z50-ghidra](https://github.com/n510z/z50-firmware-re/blob/main/z50-ghidra/README.md) |
| H.264 codec | [`isledovania/`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/README.md) + `mv10/sources/abaeyens_qemu-expeed` | [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.md) |
| CPU / performance | [`isledovania/2026-12-04-cpu-fpu-clock/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock) | [z50-cpu-perf](https://github.com/n510z/z50-cpu-perf/blob/main/README.md) |
| Overview of all directions | — | [nikon-research-landscape](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/README.md) |

[`линукс/run-qemu.ps1`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/run-qemu.ps1) launches the kernel qemu VM; the executable name is the
same (`qemu-system-arm.exe`) — see the tell-them-apart rule in
[usage.md](usage.md), "Before launching".

## Emulator copies in the workspace (not duplicated)

| Path | Verdict |
|---|---|
| `from-c-desktop/emulator/` | **a stale partial snapshot** (files of Nov 07–08, pre-S159: `qemu/` and [`models/`](../workspace-2026-12-16/emulator/models/) lack `nikon-z50-orientation.h`; 14 files vs 264). Not copied; no unique files |
| `git/src/emulator/` | an older snapshot (Nov 05–17); the only difference is the `qemu-models/hw/` directory (an older layout of the generated models). Not copied |

The working copy is [`emulator/emulator/`](../workspace-2026-12-16/emulator/) — every recipe path refers to it.

## What was not included and why (summary)

| Excluded | Reason |
|---|---|
| [`emulator/upstream/`](upstream-repos.md) | third-party clones; the list and how to obtain — [upstream-repos.md](upstream-repos.md) |
| `emulator/emulator/.build/`, `.local/`, `dist/`, `.tmp/`, `backups/` | build, sessions, kits, backups |
| `emulator/firmware/`, `firmware-builds/`, `output/` (binaries) | Nikon firmware and EG builds — never published ([firmware-and-builds.md](firmware-and-builds.md)) |
| NOR partitions `.bin` | hardware-derived camera data; the hashed manifest is published |
| `emulator/docs/research|reports|tkernel-library|source-extracts|server-research|firmware-atlas|external/` | deep history trees (119 files) — left in the workspace; the index is [docs/archive/docs/INDEX.md](archive/docs/INDEX.md) |
