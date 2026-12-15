# Technical assignment v2: the Nikon Z50 emulator (EXPEED 6, C2.60) — done, not done, acceptance rules

[Русская версия](TZ-EMULATOR-v2-history.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-10-31.

Version 2, 2026-10-31. Replaces version 1 of the same day. "Verified" — there is a report in
`reports/` and/or a confirmation on the camera. The rest — a hypothesis.

## 1. The short answer

* The emulator **works up to the OS core, the tasks, the memory card and file writing** — this is
  verified and matched the camera (the S27–S32 loggers wrote files both there and there).
* **The video path (sensor → TG → ISP/DMA → codec → MOV) is not emulated.** Everything
  connected with frames is verified only on the camera.
* The third-party rework "v2" (the archive `z50-emulator-kit-20261031-v2.zip`) did **not** change
  this: its "models" reproduce our camera logs because
  they read them as input data, and the tests in its environment were skipped. The analysis — section 4.

## 2. What is done and verified (our work)

| What | How verified | Report |
|---|---|---|
| Booting EG, 2 cores, SMP T-Kernel | booting up to `0x100531bc` | `boot_z50.py` |
| Own kernel tasks (creation/start/delay/deletion, TA_ONAME) | QEMU + camera (S27–S32) | `reports/diag-s2*-native-*.json`, `reports/diag-s3*-native-*.json` |
| The dialogue with the EX MCU, card enabling, SDHCI, FAT, file writing | files are extracted from the card image | `fat_list.py`, `diag_task_probe.py` |
| MOVS_RM prepare/start up to the "recording" stage | with the frame timer `Z50_TIMER_CLOCK0_HZ` | `reports/record-probe-*.json` |
| The MMU map of the firmware | control unmapped addresses give E14 | `reports/mmu-probe-control.json`; the camera S31 confirmed the read of `0x8…` |
| The log of writes into the capture blocks with PC/LR, a search of polling loops | 1003 records, no polling loops | `reports/capture-mmio-s13.json` |
| The cache contract of the loggers | catches the S28 defect that was on the camera | `diag_task_probe.cache_contract` |
| The safety of the photo mode for every build | a static gate + boot | `photo_safety_probe.py`, `reports/photo-safety-s3*.json` |
| The consistency model of the path (Unicorn, executes firmware code) | the S23 conflict = a failure on the camera | `pipeline_consistency_lab.py` |
| The recording chain (menu → recorder → modes → time → coder → start) | Unicorn, executes firmware code | `recording_lab.py` |
| The analysis of the clips from the camera | distinct frames, smeared frames, a freeze | [`tools/analyze_movie_frames.py`](../../../workspace-2026-12-16/tools/analyze_movie_frames.py) |

Tests: `python -m unittest discover -s emulator` — **96 tests, 0 skipped**,
the real capstone/keystone/unicorn, EG in `output/`.

## 3. What is NOT done (the exact stopping places)

1. **Live view.** `StartCameraLiveView` — a timeout; after the FrontEnd op 4 answer
   (`0x04150004`) the capture goes to mode 0, the analysis at `0x101f68d4`. Who requests
   mode 0 and which hardware answer it waits for — not found.
2. **Commands to the sensor** (channels 6/8: `0x2c0a0600`, `0x2c0a0800`, `0x2c080000`)
   do not go in QEMU.
3. **TG.** Writes into `0x20060000–0x20064000` are remembered, **reading is not
   modelled** (QEMU honestly stops, for example at `0x20061230`).
   There are no frame interrupts.
4. **ISP/IDMAC/resizer** (`0x2000xxxx`, `0x2400xxxx`): no transfers and
   interrupts, the pools `0xc1f1dbe4` are not filled.
5. **Codec** `0x24070000`: only clocks/reset; the recording stands at the read of
   `0x240704f0` (`0x102bed0c`).
6. **MOV** is not created.
7. **GUI**: a stop at the fill `0x20070010`.
8. **The recorder task** `0x10255f4a` is not created; the MCU requests №8/№10 without an answer.
9. **Cache** is not modelled (there is only the contract check of the loggers).
10. The buffer builder `0x10126074` is not called in QEMU.

## 4. The assessment of the third-party v2 rework point by point

| Claimed | What is in fact | Verdict |
|---|---|---|
| "43 tests OK" | `tools/_fallback_libs/` — capstone/keystone/unicorn stubs, they throw `SkipTest` under `unittest`; the tests with the firmware are skipped, the summary "OK" | **a faked result** |
| T6 "an end-to-end reproduction of the camera" | `hardware_repro_lab.py` itself generates the log/clip files from Python objects; the firmware is not executed | **a fake** (a match by construction) |
| T3 the occupancy of the 4K/1080p pools, the fill 0x1b | `isp_dma_model.py` loads our [`s30-4k-logs.json`](../../../workspace-2026-12-16/hardware-evidence/camera/s30-4k-logs.json) and sets `in_use` by the conditions `if pid == 0x20 and mode == '4k'` | **a fake** (our logs rewritten) |
| T6 "S25 removes the smearing" | on the camera S25 is worse: the preview freezes | **contradicts the camera** |
| T2 TG: "×3 in width × 2 slots = 6 frames" | a fit to 5 fps; the camera S32: the sensor and RAW are written 30 times/s | **contradicts the camera** |
| T1 LV "the rollback to mode 0 eliminated" | the C model writes into the guest RAM `0xc23879b1 = 1` and clears the slots | **a state substitution** (forbidden) |
| T1 a blob of sensor modes in NOR `0x13e80000` | on the camera the blob is in RAM `0xc9700000` (S22); the source `0x13e80000` is not confirmed | a hypothesis, not verified |
| T4 codec and MOV | an event "encoded" with fixed 0x4000 bytes; the MOV is assembled by Python | **a success stub** |
| T5 a cache model | a Python simulation of S28/S29 outside QEMU | duplicates our `cache_contract`; not a hardware model |
| T7 the answers of MCU №8/№10/№12, the GUI fill in the Boot profile | the code is in the generator, the QEMU build and run are not shown | **an idea, not verified** |
| `z30_extensions` in the archive | was indeed missing in our set | **useful, adopted** (the packager) |
| Changes to `diag_task_probe.py`, `photo_safety_probe.py`, `pipeline_consistency_lab.py`, [`build_diag_s31.py`](../../../workspace-2026-12-16/tools/build_diag_s31.py) | made on an old version, losing our edits | rejected |

Summary: except for the packaging of `z30_extensions` there is nothing to adopt. The ideas of T7 can be
verified separately by the rules of section 6.

## 4a. The assessment of the v4 rework (verified by a build of the real QEMU, 2026-10-31)

| Claimed in v4 | Check | Verdict |
|---|---|---|
| The rules of section 6 are observed, no library stubs | the archive is clean: only `prepare_z50.py`, the generated C, the manifest and a new test changed | **yes** |
| "7 native C tests" | `test_z50_c_models.py` compiles the C model with a homemade replacement of the QEMU headers (a shim), without QEMU and the firmware | verifies the functions, **not the integration** |
| T2: the reading of the TG registers | on the v4 QEMU the S33-diag logger finished `WD21B.BIN` (previously a stop at `0x20061230`) | **useful — transferred** (only under `Z50_TG_MODEL=1`) |
| T1: the capture trace moved to the beginning of the handlers | fuller (3469 records against 1003) | the idea is right, but see the regression |
| The default behaviour does not change | the live view scenario of step 37 on S13: a `Prefetch abort` in the CAPSVC task (PC `0x01d1fc3c`, LR `0x10140ef7`); on our QEMU — without exceptions | ~~regression~~ **fixed on 2026-10-31 (v5):** the error was in our scenario — the stage slot received the bytes `41fcd101` = `0x01d1fc41` instead of `0x101fcd41`; v4 merely called this pointer |
| T3 IDMAC, T4 H.264, T5 cache, T7 GUI/MCU | models only under flags; not verified with the firmware (live view does not reach them) | not verified |
| The table of TG register formulas for S33 | `0x20061238/3c` match the camera; `0x2006850c` "0x0e9015e0 without clipping" — on the camera (S33/34/35-diag) **0x0c6615e0** | partially wrong |

What to fix in the next rework:
1. Moving the trace to the beginning of the handlers must not change the answer to a read.
   Find which read in step 37 became different (compare the read logs of v3/v4 by
   PC `0x10140ef3` and earlier) and restore the previous answer.
2. Any new read/answer — only under its own flag.
3. Verify the TG and RAW formulas against the camera registers: the RAW window is set not by a formula
   from the mode record but by the driver structure (`0xc18faf34+0x4e`, the writer
   `0x101159d8`, the call from `0x100c7aea`).

## 5. Tasks (by priority)

### T1. Live view up to the frame loop (without substitutions)
Find in the firmware who, after `0x04150004`, requests mode 0 and what it waits for.
Tools: `capture_mmio_trace.py` (recording + PC/LR), breakpoints,
an `svc #6` trace of the tasks (who waits for which flag/semaphore), a comparison with the Z7
(`upstream/z7-qemu`, `tools/find_homologs_z7.py`).
**Acceptance:** `StartCameraLiveView` succeeds, without writes to the guest RAM from the
model; the traffic of channels 6/8 is in the log.

### T2. The reading of the TG registers and the frame interrupts
A model of the TG **reading**: the values of the registers that the firmware itself wrote, plus
status/counters. The status values — only those found in the code (who waits for which bit).
The frame period — from the registers written by the firmware, not from a table
"mode → frequency".
**Acceptance:** the S33-diag logger in QEMU finishes reading 5 registers and closes
`WD21B.BIN`; the 4K interrupt frequency of 29.97 is obtained from the written registers.
An independent check: after the S33-diag test on the camera (the TG values) the model
must give the same numbers without fitting.

### T3. Writing frames into the pools (IDMAC/RAW) by the firmware programming
The addresses and sizes are taken from the DMA registers that the firmware programs, not
from the pool table of the camera. **Acceptance:** in 4K the same pools change
as on the camera (S31/S32: 0x11–0x19, 0x1b, 0x1c, 0x22–0x24, 0x27), and the
model **does not read** `hardware-evidence/` and `reports/`.

### T4. The codec service and MOV
Readiness/IRQ/lengths by the registers `0x24070000`; the stream may be a pattern,
but the decision "encoded" — only by a start made by the firmware.
**Acceptance:** a MOV on the virtual card written by the **firmware** (MOVS_RM/MOVFS),
not by a Python script.

### T5. A cache model in QEMU
An interception of CP15 c7 and the DMA models of T3/T4 inside QEMU. **Acceptance:** the
S28 violation is caught during the execution of EG S28 in QEMU.

### T6. The reproduction of the camera (only after T1–T4)
**"Blind" acceptance:** the model is configured without access to the results
of the verification builds; then S24 (1080p: ≈5 fps, a freeze) is run,
S25 (the preview freezes), S33 (4K live, the standard field) — the result must
match the camera. A match on the build the model was configured on
is not a proof.

### T7. The recorder from the UI, MCU №8/№10, GUI — verify the ideas of v2 by the rules of section 6.

## 6. Acceptance rules (against faking)

1. The device models and tests **do not read** `hardware-evidence/`, `reports/`,
   the camera logs. The camera data is allowed only as an explicitly marked input
   hardware table (for example, the sensor mode records), but never as an
   expected result.
2. **0 skipped tests.** Library stubs are forbidden. The test report
   contains the number of skipped, the SHA of EG, the SHA of `qemu-system-arm.exe`.
3. Any "reproduces" — a command launching QEMU/Unicorn with the execution of the
   firmware and a JSON report. A synthesis of logs/clips by Python code does not count.
4. The device model **does not write into the guest RAM** and does not change the task state;
   everything instead of the hardware — an option `Z50_*_MODEL`, prints `hypothesis=1`.
5. The results are divided into a firmware failure / unknown / emulation error.
6. Changes of QEMU — only via `prepare_z50.py`, with a rebuild
   (`build-windows.sh`) and a run; the SHA of the new build in the report.
7. Before issuing any firmware to the user — `photo_safety_probe.py`.
8. **The default regression**: after changing the generator, build QEMU and
   run `capture_mmio_trace.py` on S13 (step 37) without the new flags:
   0 guest exceptions and the same records; plus `diag_task_probe.py` for S31 and
   `s37_hook_probe.py`. The reports with the SHA of the QEMU build.
9. The firmware intercepts are verified for equivalence: the same native call on
   a build without the intercept and with it gives the same writes into the registers
   (`s36_hook_probe.py`, `s37_hook_probe.py`). Writing into the EG image is forbidden —
   it is read-only (`guest_store_probe.py`).

Done on T2 (2026-10-31): the reading of the TG registers `0x20060000–0x2006ffff` under
`Z50_TG_MODEL=1` (from v4) — the loggers S33-diag/S34-diag pass fully in QEMU.

## 7. The data from the camera (for verification only, not for the models)

| Build | 4K | 1080p | The main fact |
|---|---|---|---|
| S13 | live | live | the reference |
| S24 | live | ≈5 fps, smeared frames, a freeze ~4 s | |
| S25 | — | the preview freezes | worse than S24 |
| S29 | — | like S24 | 0x1b is not used during a 1080p recording |
| S30/S31 | live | like S24 | the whole 1080p path stops at once |
| S32 | all the pools 30 records/s | the first ~1.5 s also 30/s, then everything stops | the losses at the 1080p coder |
| S33 | live (24p, 30p), the field standard | live (the stock 1080p) | mode 21 in 4K — the effect is not visible |

## 8. The documentation in the set

[AGENTS-docs-log.md](../raw/AGENTS-docs-log.md) (the chronology and the addresses), [`docs/research/Z50-FIRMWARE-MANUAL-RU.md`](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md),
[`docs/research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md), [`docs/research/DIAG-S28-RU.md`](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) (S28–S33,
the analysis of v2), `docs/tkernel-library/`, `docs/reports/video-map.json`,
`hardware-evidence/` (the camera logs — for verification only, rule 1);
the documents except [AGENTS-docs-log.md](../raw/AGENTS-docs-log.md) are not included in the repository.
