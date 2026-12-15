# Kit: Nikon Z50 emulator + documentation (for AI and the developer)

[Русская версия](README-AI.ru.md)

> Archival document. Original: emulator project root (file README-AI).

Start with **[`TZ-EMULATOR-RU.md`](TZ-EMULATOR.md)**: what works, what does not, tasks and acceptance
criteria. Then [`docs/AGENTS.md`](../raw/AGENTS-workflow-log.md) (project rules and build chronology) and
[`docs/research/Z50-FIRMWARE-MANUAL-RU.md`](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md).

| Folder | Contents |
|---|---|
| [`emulator/`](../../../workspace-2026-12-16/) | The QEMU machine generator `prepare_z50.py`, the generated `qemu/nikon-z50-*.c/h`, the build script, the Python wrapper, test stands and tests |
| `upstream/z30-qemu/` | The original Z30 model (WonderLantern) from which the Z50 is generated; needed by the generator |
| `upstream/z6-qemu/` | The Z6 model (same EXPEED 6) with continuous LV: SDES/RAW/ISP/LCD — the template for tasks T1–T4 |
| [`tools/`](../../../tools/) | Builders of experimental EG builds, decoders of camera logs, clip analysis, Ghidra export |
| [`docs/`](../../) | All documentation on the camera, firmware, T-Kernel, open gate; video path map |
| [`hardware-evidence/camera/`](../../../workspace-2026-12-16/hardware-evidence/camera/) | Decoded logs and clip analysis from the real camera |
| [`hardware-evidence/emulator/`](../../../workspace-2026-12-16/hardware-evidence/emulator/) | Reports of the latest emulator checks |
| [`MANIFEST.json`](../../../MANIFEST.json) | File list with SHA-256 |

Not included (large or third-party): QEMU 10.2.4 sources and build (downloaded,
see [`emulator/fetch_packages.py`](../../../workspace-2026-12-16/emulator/fetch_packages.py), [`emulator/build-windows.sh`](../../../workspace-2026-12-16/emulator/build-windows.sh)), SD images,
Nikon firmware and our EG builds, clips. Running it requires a decoded EG
Z50 C2.60 and the same paths as in the original project (`output/...`, `emulator/.local/...`).

Rules: never present the model as hardware; any answer given instead of the device is an option
marked as a hypothesis; outcomes are refusal / unknown / emulation error; every
firmware intended for the camera must go through [`emulator/photo_safety_probe.py`](../../../workspace-2026-12-16/emulator/photo_safety_probe.py).
