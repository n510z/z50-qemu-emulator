# Building QEMU

[Русская версия](build.ru.md)

← [Table of contents](../README.md)

## How the build works

QEMU is not edited by hand: the Z50 model is **generated**.

1. `prepare_z50.py` (117 KB, copy in [tools/](../tools)) reads the upstream z30
   model and emits the generated overlay `nikon-z50-*.c/h` (copies in
   [patches/qemu-overlay/](../patches/qemu-overlay)).
2. `build-windows.sh` (copy in [tools/](../tools)) runs:
   `prepare_z50.py` → `configure --target-list=arm-softmmu --without-default-devices
   --without-default-features --enable-tcg --enable-fdt=internal` (the full flag
   list is in the script itself) → `ninja qemu-system-arm.exe`.
3. `build_evidence.py --snapshot` before the build and `build_evidence.py`
   after it — a build manifest with hashes (it shows whether the binary matches
   the sources; a stale `z50-build.json` is reported by the stand, not
   rewritten retroactively).

Result: `emulator/.build/build/qemu-system-arm.exe`
(relative to the working kit root; not part of the repository — the path is
in "Provenance").

## Rules

- **QEMU is changed only via `prepare_z50.py` + `build-windows.sh`**
  (rule 6 of the tech spec, [archive/project/TZ-EMULATOR.md](archive/project/TZ-EMULATOR.md)).
  Hand edits of generated files are lost at the next generation.
- After the build: `capture_mmio_trace.py` on S13 without flags — 0 exceptions
  and the same 1003 writes as a **set** (the order between cores changes),
  `tg_register_probe.py`, `run_tests.py`. "A set that does not build is not
  accepted."
- In this environment a partial build is possible: the changed board object is
  compiled and the existing build is relinked (S159); the full build manifest is
  not re-declared successful in that case.

## Known pitfalls

| Symptom | Cause and fix |
|---|---|
| "QEMU exited before opening its debugger", code 0xC0000135, empty `devices.log` | MinGW DLLs missing from PATH — fixed in `run_evidence.py: qemu_path()` (S167): a folder with `libglib-2.0-0.dll` is looked up (`Z50_MINGW_BIN`, the built-in one, `C:/msys64/mingw64/bin`) |
| ninja/python not found | The `.toolchain/msys64` junction onto MSYS2 is missing |
| Slow MSYS2 package downloads | A slow package is fetched in HTTP ranges (`fetch_python_ranges.py`) and verified against pacman signatures |

## Post-build check

The minimal health check — [usage.md](usage.md), `boot_health.py`.
The report stores the hashes of the firmware and QEMU actually used.

## Provenance

- workspace: [`emulator`](../workspace-2026-12-16/) — the root of the emulator working kit.
- workspace: `Z:\proshivka\emulator\emulator\.build\build\qemu-system-arm.exe` (local only) — the built binary (not part of the repository).
- workspace: [`emulator/emulator/qemu`](../workspace-2026-12-16/emulator/qemu/) — the QEMU tree with the overlay applied (changes go through the generator only).
