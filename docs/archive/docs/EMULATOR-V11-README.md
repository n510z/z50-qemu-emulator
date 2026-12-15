# The updated Nikon Z50 emulator — v10 with the v11 measurements and the S78 diagnostics

[Русская версия](EMULATOR-V11-README.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator (no date stated in the text).

All the changes and results are in `%USERPROFILE%\Desktop\emulator`.
The original project in `ori\work\nikon-z50` was used for reading only.

**This is a working experimental model of a part of the video path, not a fully
completed technical assignment.** The autonomous chain "boot → menu → Live View → MOV" does not
work yet. A successful RAW transfer or the execution of a firmware function is not counted
as a successful clip recording.

## Launch

From PowerShell in this folder:

```powershell
# Analysis of the real firmware code: sizes, filters, frame consumers
.\run-emulator.ps1 -Task check -Firmware output\open-gate-s62\EG1630TZ.BIN

# Full-size RAW-DMA and resizer in QEMU on S54
.\run-emulator.ps1 -Task frames -Firmware output\open-gate-s54\EG1630TR.BIN

# Booting S13 without calls of internal functions from the debugger
.\run-emulator.ps1 -Task boot

# The full test suite
.\run-emulator.ps1 -Task tests
```

The `frames` mode explicitly feeds the structures and calls the stock functions of TG, RAW,
T1/T2 and the SPI FIFO filling from the preserved task context. The buffers and the frame
period are set by the stand. It does not verify a natural start of Live View, the menu or MOV.
GTK/SDL are disabled in the build; these are console verification runs, without a camera window.
The results are saved into `reports/user-*.json`, the QEMU logs — into `emulator/.local/`.

EXE: `emulator/.build/build/qemu-system-arm.exe`, QEMU 10.2.4.
Python is launched via `run-python.ps1`; the libraries and MinGW are in the same place.
The path to the installed Python is specified in that script.

## What is implemented

- The sensor stores the full addressed packets `0x81` in the space of 16-bit
  registers. The window is taken from the transferred `0x0000`; the model does not read the build names.
- SPI works via the stock QEMU FIFO. A packet longer than the FIFO is assembled in parts;
  an incomplete packet does not change the window. A read of `0x82` returns the previously written bytes after
  the three header words. Unknown bytes do not turn into an invented ready status.
- The read protocol is established from the C2.60 code `0x1018bb82..0x1018bc20`; CS is the GPIO resource
  `0x1a`, object `0xc18028bc`, register `0x04282004`, bit 11 with mask 27.
  `test_sensor_read_contract.py` executes the stock read code and the GPIO writer.
- The timer starts the RAW-DMA into the selected slot. The synthetic Bayer changes between
  frames; the lines outside the sensor window are empty. The memory ranges,
  sizes, stride and the intersection of the input/output buffer are checked. ROM is not used as a DMA target.
- The resizer in QEMU reads the RAW from memory and applies the horizontal and vertical
  coefficients written by the firmware. The output is packed RAW12. The addresses of the
  stride `0x20069a08` and the slots `0x20069a50..6c` were fixed.
- The line counter, the IRQ causes, the masks and W1C are linked to the transfers. An incorrect
  filter stops at 10 lines; going beyond the input raster gives no completion.
- The descriptor check executes the native helpers and reveals size mismatches:
  for example, S62 produces 3446 pixels whereas the next descriptor requires 3980.
  There are no branches selecting the outcome by the build name, or reads of the camera results by the model.

## The confirmed scope and the limits

| Assignment item | State |
|---|---|
| T1: natural StartLV | Not done: the frame tests use explicitly listed calls/structures |
| T2: sensor | Writing, window, fragmentation and reading of previously written bytes are implemented; hardware responses to unknown registers are absent |
| T3: frames | Timer, slots, RAW-DMA and parts of the IRQ are implemented; the TG frequency, the RAW crop units and the full IRQ99 are not established |
| T4: resizer | Connected to QEMU; full-size transfers and stops are verified; the CFA/boundary alignment remains a hypothesis |
| T5: final ISP | The descriptor sizes are checked; the final scaler itself is not implemented |
| T6: H.264/MOV | Not implemented; the model does not produce a fictitious codec completion or a MOV file |
| T7: screen/MCU buttons | Not implemented as a single user scenario |
| T8: cache | There is an interval check of the DMA; no connection of CPU stores/CP15 or separate cache/RAM contents |
| T9: hardware data | The existing S22/S48 from [`emulator/hardware-inputs`](../../../workspace-2026-12-16/emulator/hardware-inputs/) were used; there is no per-line calibration dump in the set |

In QEMU S54 transfers 5600×3728 → 4000×2268 with varying frames; S42
stops at 10 lines, S55 does not finish the output DMA. For S62 a separate
resizer can also transfer the frame: the subsequent width conflict is detected by
`pipeline_v9.py`. This is not a reproduction of the hang of the whole recorder.

`prediction=stall_risk` means a found incompatibility in the executed section.
`no_stall_in_executed_stages` means only the absence of a found stop in it.
`unknown` means incomplete data/an unexecuted path. `emulation_error` is an error
of the stand execution. `recording_outcome` remains `unknown` in all these cases.
S43-diag still gives an execution error of the diagnostic logger; it must not be counted
as a reproduction of the camera stop. The usual FHD uses a path not yet covered by this
resizer and also remains `unknown`.

## Checks and reproducibility

The final reports: `reports/v9-tests-final.json`, `v9-frame-dma-final.json`,
`v9-native-qemu-s54.json`, `v9-native-qemu-s42.json`, `v9-native-qemu-s55.json`,
`v9-native-qemu-s62.json`, `v9-tg-final.json`, `v9-native-suite-final.json`.
The summary of the regression and the hashes — `reports/v10-validation.json`.
The reports state the firmware, the EXE, the sources, all the substituted inputs and the absence
of a check of the autonomous LV/MOV. The old and unsuccessful intermediate reports are preserved;
they do not replace the final checks.

The canonical models: [`emulator/models/nikon-z50-v6-models.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-v6-models.h) and
`nikon-z50-frame-device.h`. `prepare_z50.py` generates the QEMU overlays; the generated
files do not need manual editing. The build is done by `build-windows.sh`.
The tests that invoke the generator should be finished **before** the build; the verification
QEMU runs are done after it and sequentially. The build compares the sources
before/after compilation, and the new QEMU probes require a manifest and EXE match.

The new device functions are enabled only by the flags `Z50_SENSOR_MODEL=1`,
`Z50_FRAME_MODEL=1`, `Z50_RESIZER_MODEL=1`; the model events are marked `hypothesis=1`.
`Z50_FRAME_PERIOD_NS` is an explicit test period. Without it a firmware-configured
timer 10 is needed; a frequency of 29.97 is not assigned automatically to an unconfigured device.
The geometry/filtering are verified functionally; the accuracy of the real sensor and colour
is not claimed without measurements/calibration.

## The v10 addendum and the new materials

The current summary of the checks: `reports/v10-validation.json`. The main suite:
`reports/v10-tests-final.json`. The historical v9 reports describe the earlier EXE.

- [The firmware architecture and the models](FIRMWARE-AND-EMULATOR.md)
- [What was integrated and fixed](V10-INTEGRATION-REVIEW.md)
- [The results of the local verification](VERIFICATION-LOCAL-V10.md)
- [Open gate: the state and the verifiable next stages](OPEN-GATE-ROADMAP.md)
- [The check of two Word documents](DOCX-REVIEW.md)

The S70R protocol, the registers and all three calibration blocks were read on the camera.
Later the ROM identification distinguished the installed S77 from S70R: the protocol label
is common. The firmware was not installed in this session. The IMP configuration is implemented; the IMP pixel processing
and H.264 remain incomplete; a successful end-to-end MOV recording in QEMU is not claimed.

New: [the camera measurements, the verified control MOV and the relation to the native selectors](V11-CAMERA-AND-S78.md).
S78 — the diagnostics file and the instructions: `output/open-gate-s78/INSTALL-RU.md` (document not included).
S78 preserves the log for the dual IMP; the open gate hang is not fixed yet.

Continuation: [the analysis of 0x2000](IMP-2000-INVESTIGATION.md) and
S79 — the IMP snapshot before activation: `output/open-gate-s79/INSTALL-RU.md` (document not included).
S79 passed 56 local tests and a boot check; the hardware experiment is still needed.
