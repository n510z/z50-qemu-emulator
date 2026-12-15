# Z50 open gate: archive as of 2026-11-05

[Русская версия](README.ru.md)

> Archival document. Original: emulator project root (README), 2026-11-05.

Start with [docs/EXPERIMENTS-S1-S108-RU.md](../../../workspace-2026-12-16/docs/EXPERIMENTS-S1-S108-RU.md) (summary of experiments), then [docs/TZ-S109-RU.md](../../../workspace-2026-12-16/docs/TZ-S109-RU.md) (tasks). Full chronology: [docs/AGENTS.md](../raw/AGENTS-workflow-log.md).

- docs/, docs/research/: documents
- emulator/: emulator sources and tests (QEMU is rebuilt from scratch, see [docs/emulator-README-RU.md](../../../workspace-2026-12-16/docs/emulator-README-RU.md))
- tools/: firmware builders, USB client in tools/z50_usb
- firmware-builds/: key EG builds, with manifests and INSTALL-RU.md next to them, checksums in MANIFEST.json
- hardware-evidence/: on-camera results without video

Firmware: S107 (3840×2160 + marker, cleaner file), S108 (true 3280×2160, grid present). Neither has been checked with the camera buttons.
The EG contains Nikon code: the archive is personal, do not publish it. There is no stock firmware here; builders need the original EG.
Camera: UHS-I only, bitrate no higher than the stock High.

Session S109 (2026-11-05, no camera): E1–E10 from TZ-S109 executed in the emulator
(52 new tests), live view advanced past the historical blocker (see
[docs/research/S109-SESSION-RU.md](../../../workspace-2026-12-16/docs/research/S109-SESSION-RU.md) (document not included)).
To build QEMU on a new machine: official Nikon containers → [`tools/inspect_firmware.py`](../../../workspace-2026-12-16/tools/inspect_firmware.py),
then [`emulator/build-windows.sh`](../../../workspace-2026-12-16/emulator/build-windows.sh); the `.toolchain/msys64` junction to MSYS2 is mandatory.
