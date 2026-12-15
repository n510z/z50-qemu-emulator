# Audit and fixes of kit v8

[Русская версия](AUDIT-V8.ru.md)

> Archival document. Original: %USERPROFILE%/Desktop/emulator, 2026-11-01.

2026-11-01. The work was done in `%USERPROFILE%/Desktop/emulator` from a user-supplied
ZIP. The original v8 was preserved as the first git commit. The hardware EG builds were
taken from the user-specified working project; the original firmware files were not changed.

**The claim "T1–T7 implemented and verified" was not confirmed.** The fixed kit
builds and passes the listed checks, but it is not a finished emulation of the
Z50 and does not confirm continuous LV or hardware MOV recording.

## Fixes

- Removed the automatic fabrication of a fictitious EG when no real firmware is
  present; fixed the S37 path (T9, not T8). Unicorn executes the real T1/T2
  writer functions. The counterfactual rollback of S37 changes the geometry by code, not by build name.
- Removed the artificial "MOV created", FPS and random bytes passed off as H.264.
  Unexecuted stages return unknown; an execution error remains emulation_error.
- Fixed the Windows C wrapper, DLL loading and temporary library release.
  The canonical source of the C model is now `models/nikon-z50-v6-models.h`;
  `prepare_z50.py` carries it into the overlay, so generation does not lose edits.
- SPI ch8 is parsed once, after the stock FIFO completes. Removed the false
  alternative TX/RX/status addressing and the substitution of ACK=0. The previous
  level for an unset RX input is preserved; parsing a write packet does not prove a sensor reply.
- TG and RAW keep the received records; the identified registers are read without
  an opt-in flag. Unsupported registers are not turned into successful operations by this.
- The resizer checks the real phase banks and coefficients; the whitelist
  of "working" ratios is removed. The number of phases is den/gcd(den,2); coefficient 128 is allowed.
  Fixed the bounds, the output capacity, the RAW12 packing and the missing-configuration case.
  The full execution/IRQ/DMA cycle in QEMU is still not connected to this model.
- GUI fill again performs a bounded DMA write and the stock completion; the previous
  layer only acknowledged the operation and could leave BSS unfilled.
- The ISP does not accept 4K sizes that the downstream pixel converter cannot
  handle. This removes the dangerous acceptance of an unsupported size; it is not a 4K ISP.
- The dirty/clean intervals are correctly separated and reused. This is
  a library contract; it is not wired into CP15/CPU stores or the real DMA mechanisms.
- The generator's SDHCI patch is idempotent. The Windows build runs generation itself before
  ninja. The provenance check compares all overlays, not just display.c.
- Service calls from the debugger are no longer called physical MCU buttons.

## Real checks

| Check | Result and limit of the conclusion |
|---|---|
| Full QEMU 10.2.4 build | EXE built; `reports/build-release.log` and `.build/build/z50-build.json`. The build keeps 3 warnings about unused legacy class-init functions, no errors |
| Unit/native | `reports/tests-release.json`: **133 tests, 0 skipped, 0 failures** |
| Syntax of the full generated C | GCC with -Wall/-Wextra/-Werror and explicitly specified suppressions for unused parameters/functions and missing-field-initializers; the QEMU APIs are represented by test stubs, separate from the real build |
| S13 regression | `reports/regression-comparison.json`: 1003 ↔ 1003, identical multiset (addr,value,PC,LR), order not identical, 0 exceptions |
| TG/RAW | `reports/tg-release.json`: the real native writer and CPU read passed both with the legacy flag and without it |
| S58-r1 photo | `reports/s58-r1-photo.json`: boot checkpoint, 0 logger calls, 0 exceptions; separately, unit executes the real photo-builder and compares it with S54 |
| S58-r1 SD | `reports/s58-r1-task.json`: two starts/two deletions of the task; the 1495736-byte file extracted from FAT, footer/length checked; the kernel and the file API are not substituted |
| The user's real MOV geometry | `reports/s57-coded-geometry.json`: 4K SPS 3840×2160 and pasp 56:65 |

SHA-256 of the built EXE:
`93157aa351bcff071f385647f3c79438d5f7b7951c5ee65e1908d5a804128ef7`.
The generator, the overlays and the selected EG builds have separate hashes in the reports.

The 1003-record regression is a **scripted stage-37 with the listed debugger fixtures**,
including writing the bank version and registering the handlers. This is not "honest LV".
The photo probe does not trigger a physical shutter. The task probe calls the spawner from the debugger
with an artificial state: the transport/lifecycle is confirmed, not an automatic
invocation on the camera. In QEMU the resource 0x3b is zero; its contents are not passed off as a camera dump.

In `reports/native-stages-final.json` S43-diag ends in emulation_error on
an unmapped read inside the file logger (`PC 0x101f3dc4`); the remaining scenarios
have outcome unknown, because MOV recording was not executed. The error is not hidden and is not
declared a hardware resizer failure. Therefore the CLI blind_check returns 1.

## Status of T1–T7 after the fixes

| Task | Status |
|---|---|
| T1, natural StartLV | Not accepted: the calibration bank is missing, the recipes use fixtures |
| T2, sensor/ch8 | Partial: correct write protocol/window/FIFO; the full device and all replies are missing |
| T3, TG/RAW frames | Partial: configuration/generator of test rows; no confirmed timing or continuous delivery to the real firmware |
| T4, ISP | Partial: registers and library processing; the exact kernel/phase timing and the full DMA/IRQ path are not confirmed |
| T5, H.264/MOV | Not accepted: no real encoder; there is now an executable map of the Z50 parameters |
| T6, GUI/keys | DMA fill verified; physical MCU keys are not implemented via service calls |
| T7, cache/DMA | The interval model is verified separately; connecting CP15/CPU/DMA remains work to be done |

The Python comments in the five user-named files are preserved both relative to
the original v8 and relative to the old working emulator (`comment-preservation*.json`).
There was no clean v6 as a separate verified baseline here; 100% comment
matching with v6 is not claimed. The original historical comments are preserved; the current
status should be taken from this report, not from the old promises inside them.

## Next

S58-r1 (`../output/diag-s58-r1/INSTALL-RU.md`, document not included) collects the missing data from the video.
[The real resolution](OPEN-GATE-REAL-RESOLUTION.md) describes the found AVC path
and the conditions of the next experiment. [The studied repositories](REPOSITORY-NOTES.md)
contain links to the specific versions and ideas for further modules.
