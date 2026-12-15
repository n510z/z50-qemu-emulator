# Technical assignment v6: the Nikon Z50 emulator (EXPEED 6, C2.60) — what works, what is missing, what to do

[Русская версия](TZ-EMULATOR-v6-history.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-10-31.

2026-10-31, evening. Replaces v2 ([TZ-EMULATOR-v2-history.md](TZ-EMULATOR-v2-history.md) — the history and the analysis of the third-party
sets). "Verified" = there is a report in `reports/` and/or a confirmation on the camera.

**Goal.** An emulator in which the firmware can be edited and the result seen without
the camera: boot → menu → **live view with frames** → video recording into a MOV on
a virtual card; and the edits of the video path (open gate) giving in the emulator the same
result as on the camera (see section 5, the "blind" comparisons).

## 1. In short

* Works: the OS core (SMP T-Kernel), tasks, MCU, SD/FAT, file writing,
  menu/GUI commands, intercepts and loggers from the firmware, Unicorn laboratories of the path.
* **The main thing does not work: live view does not start** (`StartCameraLiveView` → `0x1e`,
  the power automaton stands in state 8), there are no frames, ISP/resizer/codec/MOV are not
  modelled. Therefore all the video builds S13–S48 were verified only on the camera.

## 2. What is done and verified

| What | How verified | Where |
|---|---|---|
| Booting EG, 2 Cortex-A15 cores, SMP T-Kernel, own tasks (S27–S32) | QEMU + camera | `boot_z50.py`, `diag_task_probe.py` |
| EX MCU, SDHCI, FAT, file writing by the firmware | files are extracted from the card image | `storage_probe.py`, `fat_list.py` |
| The MMU map of the firmware | control addresses give E14 | `mmu_probe.py` |
| The passive MMIO observer `Z50_CAPTURE_OBSERVE=1` (R/W, PC/LR, ns) | without the flag the trace is byte-identical | `mmio_evidence.py`, `test_trace_evidence.py` |
| Reading of the TG registers `Z50_TG_MODEL=1` (the write persists after the handlers) | negative control without the flag | `tg_register_probe.py` |
| The SDES model from z6-qemu `Z50_SDES_MODEL=1` (the confirmation of the IRQ87 mode, the end of the IRQ92 sequence) | the firmware handler `0x101173e8` itself reads/resets `0x40000` | `prepare_z50.py`, OPEN-GATE step 38 |
| The provenance of the runs (SHA of QEMU/generator/firmware), `run_tests.py` (a skip = a failure) | 114 tests, 0 skipped | `run_evidence.py`, `build_evidence.py` |
| The safety of the photo mode, the equivalence of the intercepts | for every issued build | `photo_safety_probe.py`, `s37_hook_probe.py` |
| The consistency of the path, the recording chain (Unicorn, executes firmware code) | the conflicts matched the camera | `pipeline_consistency_lab.py`, `recording_lab.py` |
| Fixed a pointer in the LV scenarios (`41fcd101` → `0x101fcd41`) | steps 35–37 of the log cancelled | `test_trace_evidence.py` |

The LV launch scenario: `lv_assist_probe.py --init-image-memory --honest-wait 30`
(without `--init-image-memory` PREPRO fails at `0x100c6f4e`, pool `0x29` is not created).

## 3. What is missing (the exact stopping places)

1. **Live view.** After the FrontEnd op 4 answer (`0x04150004`) the capture goes to mode 0
   (`0x101f68d4`), the power automaton → №8, StartLV = `0x1e`. The SDES confirmation
   is necessary but not sufficient.
2. **Sensor (channel 8 `0x2c0a0800`).** Only 14 initialization commands are sent in QEMU.
   The protocol is known from the camera (S47): frames `81, reg. hi, reg. lo,
   data…`; the setup of the 4K mode — registers `0x0000` (24 B), `0x0024`, `0x0054`
   (32 B), `0x042a` (27 B), `0x0800`, `0x0887`, `0x0a2b`…; every frame — a group of
   13 exposure registers. The model gives no sensor answers (a read of `0x2c0a0814`)
   in a meaningful way.
3. **Frames.** There is no frame generator: TG interrupts from the written registers,
   RAW transfers, IRQ99/IRQ94–98 on completion.
4. **ISP resizer** (block `0x20069d00–0x20069efc`, writers `0x10115636`,
   `0x10115704`; tables T1 `0x1136e4dc`, T2 `0x1136e564`): it is known that
   `0x20069d00`/`0x20069e78` = input height, `0x20069e70` = input/output width,
   `0x20069ed4` = output height, `0x20069ee8/eec` = step (numerator/denominator) and
   the parameters a/b, in the T2 record — the polyphase filter (phases `+0x04`, two blocks
   of coefficients /128 by the Bayer line parity). The output — channel `0x20069a00`
   (6000 bytes/line, 4 slots), the line counter `0x20069548`. **Not modelled.**
5. **Codec** `0x24070000` (stands on the read of `0x240704f0`), **MOV** is not created.
6. **GUI**: the fill `0x20070010`; the recorder task `0x10255f4a`; MCU №8/№10.
7. **Cache** is not modelled (there is only the contract check of the loggers).

## 4. Tasks (by priority)

**T1. Starting live view without substitutions.** Find who, after `0x04150004`, requests
mode 0 and which hardware event it waits for; compare with z6-qemu `tools/interactive.py
--photo-liveview` (the call sequence, the MVD flags). Acceptance: StartLV = 0,
the mode setup appears in the channel 8 log (as in S47 on the camera), without writes
to the guest RAM from the model.

**T2. The sensor model (channel 8).** Accept frames `81, reg. HI, reg. LO, data`
(the order is exactly this: on the camera `81 08 00 …` = register `0x0800`), store
the registers, determine the number of lines from the window registers (values — only from the firmware
commands). The window was found from the S48-diag log (camera): **register `0x0000`
(a packet of 24 words), data +10 = the first line, +12 = the number of lines, 16 bit,
low byte first**: photo preview 106/1132, 4K 308/3174
(`reports/s48-diag-camera/report.json`, [`research/DIAG-S28-RU.md`](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) (document not included)). The values
`0x0887`/`0x089d`/`0x0a2b` per mode — from the same log, do not invent them.
Acceptance: at the 4K setup the model reports the band of 3174 lines, at the photo preview —
the full frame with decimation; without access to the camera clips.

**T3. Frames and interrupts.** TG frames from the written TG registers (`0x20061234…`,
height `0x2006123c`), RAW-DMA by the window `0x20068508/0c` and the channel addresses
`0x20069850…`, IRQ on completion. The pixels — a synthetic Bayer (like z6-qemu
`make_cmos.py`), the lines outside the sensor window — empty. Acceptance: in 4K the same pools change
as on the camera (S31/S32), the frequency 29.97 from the registers.

**T4. ISP resizer.** A functional model by the registers of section 3.4: input/output,
step, polyphase filter. A wrong combination (a step without its own coefficients) →
a stop after a few lines and the status bits `0x20068210/270/2f4`, as on the
camera. Acceptance — the "blind" comparisons of section 5.

**T5. Codec and MOV.** Readiness/IRQ/lengths by the registers `0x24070000`; the stream may
be a pattern or x264 on the host (like zr-qemu), but the decision "encoded" — only
after the start by the firmware. Acceptance: a MOV on the virtual card written by the firmware
(MOVS_RM/MOVFS), opened by a player.

**T6. Screen and control.** LCD output (LV frames + OSD), buttons via the MCU model
(like z63-qemu `mcu-keys`), a web view. Acceptance: the video menu, switching
1080p/4K and starting the recording by a button.

**T7. Cache** (CP15 c7 + the DMA of the models T3–T5): the S28 violation is caught in QEMU.

## 5. "Blind" comparisons with the camera (the model is configured without these data)

| Build | What must be obtained in the emulator | Camera |
|---|---|---|
| S13 | 4K and 1080p are recorded, the frames are live | yes |
| S24 | 1080p ≈5 fps, then everything stops after ~4 s | yes |
| S42 / S44 | 4K: the resizer stops after ~10 lines, no file | yes (pink screen) |
| S43-diag | the counter `0x20069548` = 10, status `0x20068210` with bit `0x100` | yes |
| S45 | 4K is recorded, compressed 14/15, **a pink band from the input line ≈3174** | yes |
| S33/S34/S35/S40 | 4K without changes of the field of view | yes |

## 6. Acceptance rules (against faking)

1. The models and tests do not read `hardware-evidence/`, `reports/`, the camera logs as
   an expected result; the hardware tables — only explicitly marked inputs.
2. 0 skipped tests ([`emulator/run_tests.py`](../../../workspace-2026-12-16/emulator/run_tests.py)), a report with the SHA of EG and QEMU.
3. "Reproduces" = a run of QEMU/Unicorn with the execution of the firmware + a JSON report.
4. The model does not write into the guest RAM; everything instead of the hardware — a flag `Z50_*_MODEL`,
   prints `hypothesis=1`; without the flag the behaviour is byte-identical.
5. The outcomes are divided into a firmware failure / unknown / emulation error.
6. QEMU is changed only via `prepare_z50.py` + `build-windows.sh`;
   after that — `capture_mmio_trace.py` on S13 without flags: 0 exceptions, the same
   1003 records **as a set** (the order between the two cores changes from run to run
   even on one binary: 501c…/399c… at `e66b0740`), `tg_register_probe.py`,
   `run_tests.py`. **A set that does not build in QEMU is not accepted.**
10. Do not delete the explanatory comments in the generator and the probes — this is knowledge about
    the registers and the addresses verified on the camera.
11. State the source of every table/idea verifiably (file, address); a reference to
    another project — only if it contains it.
7. Firmware intercepts — the equivalence check (`s37_hook_probe.py`);
   writing into the EG image is forbidden (`guest_store_probe.py`).
8. Pointers in the scenarios are written via `int.to_bytes(4, 'little')`
   (`test_trace_evidence.py`); before blaming the model for a guest failure,
   check whether the PC equals the corrupted scenario value.
9. Before issuing firmware to the user — `photo_safety_probe.py`.

## 7. Sources

[AGENTS-docs-log.md](../raw/AGENTS-docs-log.md) (the chronology, the addresses), [`docs/research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md) (steps
1–38), [`docs/research/DIAG-S28-RU.md`](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) (S28–S48), [`docs/research/NIKON-DEV-NOTES-RU.md`](../../../workspace-2026-12-16/docs/research/NIKON-DEV-NOTES-RU.md)
(Fenestra, NikonFirmwarePatch, z6), [`docs/research/Z50-FIRMWARE-MANUAL-RU.md`](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md)
(the research documents are not included in the repository).
Analogues: WonderLantern z6-qemu (EXPEED 6, continuous LV), z7-qemu, z63-qemu,
zr-qemu (x264/x265 for MOV).

## 8. The check of the v7 set (a third-party rework, 2026-11-01) — not accepted

Unpacked separately, built on our QEMU 10.2.4 (our files were preserved and
restored byte for byte, the S13 regression: 1003 records, 0 exceptions).

| Claimed | Check | Verdict |
|---|---|---|
| T1–T7 implemented and "verified" | `prepare_z50.py` v7 generates C that **does not compile**: `nikon-z50-v6-models.h:785` a `return` without a value; `z50_copy_ram_range` is called before the declaration and then declared with a different type. `test_z50_c_models.py` also does not build (the same error) | **never verified** |
| "The blind checks matched the camera 100 %" | `blind_check_lab.py` does not execute the firmware: for each build a separate branch `if step_name == …` itself writes the values into the registers of the C model; the match is by construction (a violation of rule 3) | **a fit** |
| The resizer values | `0x20069e70 = (5408<<16)\|in_h` (the camera `0x0fa015e0` = 4000/5600), `0x20069d00` with the low half 5408 (the camera 0), b = 48 (the camera 492), the coefficients `f94d42f8` invented | **contradicts the camera** |
| The results table | S13 "compressed 14/15", S45 "1:1" — on the camera it is the opposite (S13 normal, S45 compressed 14/15) | **wrong** |
| The stop at 8/5 | the list of "allowed steps" = the camera outcomes; the values in it do not match the firmware tables (2/1: a = 8, not 6/7; 13/6: a = 14, not 9) | **a fit** |
| The sensor model (T2) | the order `81 <reg lo> <reg hi>` is reversed (the camera: `81 08 00` = `0x0800`); the values `0x0887`/`0x089d` and "IMX321" invented; the real window register `0x0000` (+10/+12) absent | **does not match the firmware** |
| The "honest" LV | before the wait it calls `0x101fb0ec` (the capture substate := 1) and registers 9 slot handlers; `live_view_verified` by a single return code; was never run | **a state substitution** |
| "The 448-byte drain from z6-qemu" | there is no such thing in `upstream/z6-qemu` | **a false reference** |
| The codec: 1/2-byte accesses to `+0x4f0` | `0x102bed06 str`, `0x102bed0c ldr` — 32-bit | **wrong** |
| The NOR calibration "02 30", the source [`sensor-modes-s22.json`](../../../workspace-2026-12-16/emulator/hardware-inputs/sensor-modes-s22.json) | this is our hypothesis fixture, the source is stated falsely | hypothesis |
| Comments deleted in `prepare_z50.py`, `record_probe.py`, `lv_assist_probe.py` | a loss of verified knowledge | **rejected** |

What can be taken as an idea (after a check on our build): the ExMCU button
queue for T6 (the layout of the button statuses to be taken from the firmware code), replacing
the hard pool ranges with a check of `z50_copy_ram_range` (with the correct
declaration). Transferred: nothing from the code.

**What is needed from the next rework:** a built `qemu-system-arm.exe` (the build
log and SHA), probe reports with the execution of the firmware, the regression of rule 6,
a sensor model on the real frames of channel 8 (the S48 log), the resizer — by
the registers that the firmware writes, without branches on the build number.
