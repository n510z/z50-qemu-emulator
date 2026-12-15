# Results of the local v10 verification

[Русская версия](VERIFICATION-LOCAL-V10.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator (no date stated in the text).

The final machine report: `reports/v10-validation.json`. The local checks passed; the full acceptance of the emulator and of the end-to-end open gate is not finished.

| Check | Result |
|---|---|
| Main unit/native suite | 212 tests, 0 errors, 0 failures, 0 skipped |
| Incoming separate v10 package | 35 tests passed; a separate area of verification |
| QEMU RAW-DMA | 12 frames, the contents of four slots and the stop verified |
| Native S70R | RAW 5600×3728 → resizer 4000×2268, full frames |
| Native S77 without RAM override | 3446×2268, stop at 8 lines at b492 |
| Native S77 with b738 in QEMU memory | Stock hook applied, frames 3446×2268 written, 2268 lines |
| Native IMP | 9 configuration checks passed; pixel processing was not verified |
| S70R native / PTP helpers | Table, pointers, ranges and the limited helpers passed |
| S70R/S77 photo boot | Static change control and boot observation passed; no physical photo test |
| Three S70R boots | 662 records each, 652 unique address/value/pc/lr sets; multiplicities match, no guest exceptions |
| Trace against the v9 baseline | 1003 records; no added/lost records accounting for multiplicity |
| Preserved USB data | Integrity of the completed blocks confirmed in 25 sessions |
| New camera reading | S70R, 21 full-profile blocks, 5 calibration-profile blocks |
| Calibration comparison | All blocks matched the previous snapshot byte for byte; 24 modes matched S22 |

EXE used: `emulator/.build/build/qemu-system-arm.exe`, QEMU 10.2.4.
SHA-256: `efb0512f348c1952f07b96d4d6ab5bfe71607a79754c7942fb819083ed47c20d`.
The build was completed after the generator tests; the stability of the sources was verified before/after compilation.

The frame probes set the context, buffers and the 100 ms period explicitly. They do not measure the 24p speed and do not confirm a natural StartLV. b738 fixes the verifiable stage of the resizer; a successful IMP/H.264/MOV does not follow from this.

During the v10 verification stage the physical camera was not re-flashed, the mode and parameters were not changed over USB, and video recording was not started. The S70R response denoted only the protocol. The v11 addendum later established the presence of S77 from ROM, performed recordings and, after S78 was installed by the user, received IRQ `group=1/status=0x2000`. The current results are in [V11-CAMERA-AND-S78.md](V11-CAMERA-AND-S78.md); the historical v10 reports are not replaced by this.
