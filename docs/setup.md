# Environment setup

[Русская версия](setup.ru.md)

← [Table of contents](../README.md)

The emulator is assembled from four parts: upstream QEMU 10.2.4 + the MSYS2
toolchain + the Z50 model generator (`prepare_z50.py`) + the EG firmware.
The first two are not part of this repo — they are downloaded; the last two
are prepared in the researcher's working kit (paths — in "Provenance" at the
end of this document).

## 1. Upstream QEMU 10.2.4

- QEMU 10.2.4 source archive, SHA-256
  `821b545b92f165e57dddccac5077d76d4d436a226595b8813ad59306bbfd0746`
  (checked in [NOTICE.md](../NOTICE.md)).
- Extract the sources manually as shown in the [guide](../GUIDE.md). [fetch_packages.py](../tools/fetch_packages.py) reads a pacman package list from `package-urls.txt`. It does not fetch QEMU sources.
- libfdt comes from the qemu/dtc mirror at the exact wrap revision
  `b6910bec11614980a21e46fbccc35934b671bd81`, SHA-256
  `e115f987eec23a1ba25150a46ced1675de3716072d3b4905afb3a9cda0f007c7`.

## 2. Toolchain (Windows / MSYS2)

- MSYS2 is extracted **only** under `.toolchain`; it installs nothing into the
  system (no WSL).
- The `.toolchain/msys64` junction onto MSYS2 is **required** (otherwise
  ninja/python are not found; the trick is described in the working kit's
  README — a document not included in this repository, see "Provenance").
- For MinGW DLLs when running probes: `run_evidence.py: qemu_path()` looks for
  a folder with `libglib-2.0-0.dll` — the `Z50_MINGW_BIN` variable, the built-in
  folder, `C:/msys64/mingw64/bin` (the S167 fix; no manual PATH needed).

## 3. Python

- Python 3.12+ (in the working kit:
  `%USERPROFILE%\AppData\Local\Programs\Python\Python312`).
  Run probes as `python -I -B -X utf8`.
- Part of the harness imports the python libraries of the upstream z30 model
  (`display_session`, `rsp`) — workspace-only dependency (not included): they
  live in the working kit; the scripts in this repo's `tools/` are reference
  copies, not a self-contained package.

## 4. EG firmware (required)

- A **decoded Z50 C2.60 EG module** is required (for example, `<EG1630WO.BIN>`,
  SHA-256 starts `39cbfe04…`; the working copy lives in the working kit, see
  "Provenance"). An encrypted update package will not work.
- Nikon firmware never enters this repository — how to obtain it and why:
  [firmware-and-builds.md](firmware-and-builds.md).
- Firmware key tool: `upstream/nikon-fw-key-tool`, see
  [upstream-repos.md](upstream-repos.md).

## 5. Virtual card

- 512 MiB MBR/FAT32, created once:
  `python -I -B -X utf8 tools/create_sd.py <path>/sd-lab.img` (an existing file
  is not overwritten). The ready working image `<sd-lab.img>` is kept next to
  the stand and is not part of the repository.
- QEMU attaches it via SDHCI with `snapshot=on` — the base file stays intact,
  everything is written to a temporary copy.

## 6. NOR calibration (optional, but needed for power state 4)

- `boot_health.py --calibration-nor` reads the manifest
  [hardware-evidence/nor-s159/nor-partitions.json](../hardware-evidence/nor-s159/nor-partitions.json)
  (replicates partition `0x3b`, SHA-256 checking is built in).
- The partitions themselves (`.bin`) — a reconstruction from camera RAM — are
  not part of the repo; they live in the `hardware-inputs/nor-s159/` folder of
  the working kit (the path is in "Provenance").

## Provenance

- workspace: [`emulator`](../workspace-2026-12-16/) — the root of the emulator working kit.
- workspace: [`emulator/emulator/hardware-inputs/nor-s159`](../workspace-2026-12-16/emulator/hardware-inputs/nor-s159/) — the NOR partitions (`.bin`) for calibration.
- workspace: [`Z:\proshivka\emulator\README-RU.md`](../workspace-2026-12-16/README-RU.md) — the working kit's README (the `.toolchain/msys64` junction trick).
- workspace: `Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN` (local only) — the stock run firmware (SHA-256 `39cbfe04…`).
