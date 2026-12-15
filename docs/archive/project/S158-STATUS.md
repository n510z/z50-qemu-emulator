# S158: standalone boot of the Z50, 2026-11-18

[Русская версия](S158-STATUS.ru.md)

> Archival document. Original: %USERPROFILE%\Desktop\emulator, 2026-11-18.

**The emulator has not been brought to 100 %.** The cause of the boot-window wait is fixed,
but power still stays in state 0, the readiness mask is 0xA, LCD is not configured.
Green tests of individual functions do not mean a working interface or MOV recording.

## Fixed

In [`emulator/z50_input.py`](../../../workspace-2026-12-16/emulator/z50_input.py) a channel-4 frame of type 3, 40 bytes long, was added.
It is sent by the stock MCU model after the first 0x13 frame. The end of the entire
startup sequence is saved at 3000 ms of virtual time.
The existing QEMU build already knows how to send such frames: no rebuild is needed for this
profile edit. Without `camera_status_env()` the behaviour is unchanged.

Data source: reading the connected camera via FEE2, no writing,
`hardware-evidence/camera/s158-battery-info.json` (a copy of the original
`reports/camera-battery-s158.json`). Three 72-byte blocks matched:
`0xc2554458`, `0xc1d896d4`, `0xc2358338`. The frame is **reconstructed from the
decoder output**, it is not a captured raw packet. The frame's reserved bytes are zeroed.
The decoder `0x102428e2` moves body[8] into output[7], body[0x25] into output[0x45]
and sets output[0] = 1 for length 40; the other observed fields are zero.

The chain confirmed by firmware execution:

1. MCU channel 4, wire type 3 → dispatcher `0x102427e4` → `0x102428e2`.
2. Decoded message of type 0x0C → `0x10058978`, event `0x43090001`.
3. `0x101c39d2` → flag 0x10 of task `0x101c3882` → event `0x43090010`.
4. `0x101f93de` copies the block and sets flag 0x10 of the battery service.
5. `0x101f8b28` → result `0xc18bd0e0 = 1` → closing of the window `0x1027a5ce`.
6. The startup screen itself writes `0xc181d765 = 2`, sends `0x05040016`.

The previous hypothesis "the first/periodic 0x13 messages are enough" was not confirmed:
exactly the separate type-3 block was missing. This is not a firmware fix and not a
forced call of internal functions. The probes use only observation,
breakpoints and the model of the external MCU.

`test_boot_battery.py` executes the original dispatcher and decoder in Unicorn and
compares the result with the saved camera data. `test_boot_health.py` checks
that missing data, a battery error and a partial boot are not counted as success.

The launch of `test_camera_console.py` on Windows is fixed: the external `rm` call removed.
`Session.make_output()` already creates a unique directory for each run;
previous logs are preserved. Four console checks after the fix passed.

## Reproducible boot check

The new [`emulator/boot_health.py`](../../../workspace-2026-12-16/emulator/boot_health.py) runs the camera profile, waits for the kernel and reads
the boot metrics every 5 seconds. It does not call `force_power_on`, does not write
to guest RAM, does not call internal firmware functions. Example from the project root:

```powershell
$env:PYTHONPATH='%USERPROFILE%\Desktop\emulator\python-libs;<workspace>\emulator\emulator;<workspace>\emulator\tools'
$env:PATH='%USERPROFILE%\Desktop\emulator\.toolchain\msys64\mingw64\bin;'+$env:PATH
& '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' emulator/boot_health.py --firmware <workspace>/mv10/apps/out/usbw/EG1630WO.BIN --seconds 60 --output reports/boot-health.json
```

Return code 1 with `outcome=boot_incomplete` is the correct result for the current model.
An execution error is separately reported as `emulation_error`.
Even completing all stages of this stand does not prove a working menu, LV or MOV.
The hashes of the firmware/QEMU actually used and the device parameters are saved.
The old `z50-build.json` does not match the current binary/sources; the stand
shows this instead of rewriting the manifest retroactively.

## Next confirmed barrier

Readiness is cleared by bits 4 (`0x10084bca`) and 1 (`0x10201318`); **2 and 8** remain.
Reports: `reports/probe-s158-readiness.json`, `reports/probe-s158-orientation.json`.

Bit 8: `0x101fbc1e` → `0x1016639e` → `0x101660f4(8)`.
The source is the orientation event `0x42051201` from `0x101b08fe`.
The subscription `0x101b055c` exists in QEMU, the notification is not there yet. Initialization of the service
`0x101afeec` reached a register write of 0x11 to an I²C device with address 0x68
(handle 0x00020020, call `0x10118a60` from `0x101afbef`).
`z50_i2c_complete`/`z50_i2c_access` in the generated QEMU describe empty buses
and return NACK; there is no working sensor model. One cannot simply replace NACK with
success: the registers, protocol, data and behaviour of the specific device are needed.
The claim that all remaining bits will be fixed by MCU frames is not proven.

Bit 2 is cleared in `0x1006440e`, `0x10064502`, `0x10064622`.
Those paths were not reached in the executed probes; the cause is not established yet.

After them it is still required to confirm mode 2, 0x1A0C=1, the power transition 0→1→2→4,
opening of the LCD layers and menu control. Then — full I²C devices,
an NVRAM carrier, the sensor and calibration, the continuous video path, the codec and MOV
recording by the firmware itself. Standalone stands of these blocks do not replace integration.

## Regressions

Full run: `reports/tests-s158.json`, details in `reports/tests-s158.log`.
It was interrupted by `OSError(22, 'Invalid argument')` after 1020 seconds; there is no final
test count. This is an unfinished run, not a successful full check.
Targeted run: `reports/tests-s158-targeted.log`.
New tests were added after the discovery of the full run and are checked separately.

In the preserved experimental S130 a separate old defect was reproduced:
H1 jumps to `0x121e6118` instead of `0x101e6118` (LR `0x11e15ffd`),
which gives `UC_ERR_FETCH_UNMAPPED`. A direct Thumb BL from the added code goes
beyond the allowed range. Three H1 tests and one H3 test of that build fail.
The original historical firmware/builder were not changed, these errors are not hidden.

## Continuation: hardware variant of the orientation sensor

The camera RAM read is saved in `hardware-evidence/camera/s158-orientation.json`
and `s158-orientation-descriptor.json`. The context `0xc1808efc[0]` equals 1.
The GPIO descriptor `0xc1803d14`: resource `0x77`, bit 10, input `0x0428201c`.
The stock code `0x101b04f8` calls the GPIO reader `0x101af0fa` and saves
the result into that byte. Therefore, on the measured camera bit 10 is set.
This is a conclusion from RAM and code, not a direct MMIO read of the camera.

In `prepare_z50.py` a `Z50_ORIENTATION_VARIANT=1` was added: it sets that
input and preserves an independent bootloader-mode bit 9. `camera_status_env()`
enables variant 1. Without the profile the old behaviour is preserved. The check
`test_orientation_variant.py` executes the stock GPIO read function for
four combinations of bits 9/10 and compares the result with the camera.

QEMU was rebuilt (the `nikon-z50-display.c` object and linking); the previous executable
was preserved as `.build/build/qemu-system-arm-s158-before-strap.exe`.
The full build manifest is not re-declared successful: the remaining objects are inherited.

`reports/probe-s158-orientation-variant1.json` confirms the usual boot:
init `0x101b0a42` was called, register write `0x2a=1`, I²C address `0x1d`,
channel 2. Earlier, init `0x101afeec` and address `0x68` were selected.
The reply is still NACK: the sensor model is still missing, bit 8 is not cleared.
One should not implement the `0x68` device on the basis of the old trace alone.

Re-check of the stock firmware:
`reports/boot-health-s158-variant1-stock.json`: battery 1, settings 1,
startup window closed (setup 2), pending `0xA`, power 0, LCD off.
Outcome `boot_incomplete`; menu, live view and recording are not confirmed.
Targeted regressions: `reports/tests-s158-final-targeted.log`: 23 tests passed
in 35.740 s (battery, GPIO, boot health, console, device dispatcher,
C models, frame device). This is not a check of full camera operation.

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
