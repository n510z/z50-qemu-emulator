# TZ v9 (technical specification): Nikon Z50 emulator (EXPEED 6, C2.60): what is unfinished and what to do

[Русская версия](TZ-EMULATOR.ru.md)

> Archival document. Original: emulator project root (TZ v9), 2026-11-01.

2026-11-01, evening. Replaces v6 ([`EMULATOR-TZ-v6-RU.md`](../../../workspace-2026-12-16/docs/research/EMULATOR-TZ-v6-RU.md), which also contains the analysis of the rejected v7).
Takes into account the audit of kit v8 ([`emulator/AUDIT-V8-RU.md`](../emulator/AUDIT-V8.md)), the camera experiments S49–S62 and
the server-side firmware analysis. "Verified" means there is a report with firmware execution
and/or a result on the camera.

## 1. Goal

An emulator in which a video-path change can be verified without the camera:

> boot → menu → **live view with frames** → recording of a clip **MOV onto the virtual card**,

and at the same time every build from section 6 gives the same outcome in the emulator as on the camera
(works / hangs / pink stripe / which geometry). Right now any video build
can only be verified on the camera: several cycles of "flash → shoot → pull the battery".

## 2. What already exists (do not redo)

| What | Where | State |
|---|---|---|
| QEMU 10.2.4, 2 Cortex-A15 cores, SMP T-Kernel, own tasks | `prepare_z50.py`, `boot_z50.py`, `diag_task_probe.py` | QEMU + camera |
| EX MCU, SDHCI, FAT, file writing by the firmware | `storage_probe.py`, `fat_list.py` | files are extracted from the image |
| MMU map of the firmware | `mmu_probe.py` | checked in E14 |
| MMIO observer `Z50_CAPTURE_OBSERVE=1`, origin of the writes | `mmio_evidence.py`, `run_evidence.py` | byte-exact without the flag |
| TG/RAW read after recording (no flag, v8) | `tg_register_probe.py` | native writer |
| SDES model (`Z50_SDES_MODEL=1`, IRQ87/IRQ92) | `prepare_z50.py` | the firmware ISR resets itself |
| ch8 parsing (writes to the sensor, v8) | [`models/nikon-z50-v6-models.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-v6-models.h) | protocol from S47/S48 |
| Library model of the resizer (phases, coefficients, RAW12, v8) | same file, `test_z50_c_models.py` | **not connected to QEMU** |
| Interval model of the cache (v8) | same file | **not connected to CP15/DMA** |
| Unicorn laboratories: pipeline, recording, writers T1/T2, tables | `pipeline_consistency_lab.py`, `recording_lab.py`, `test_open_gate_s59.py` | execute firmware code |
| Photo safety probe before handing out a build | `photo_safety_probe.py` | mandatory |
| Tests | `run_tests.py` | 133 + 7 (S59–S62), 0 skipped |

External analysis tools (not the emulator, but needed for the tasks below):
`tools/eg_atlas.py`/`eg_query.py` (SQLite atlas of the EG in 6 s), the full Ghidra export
(47,052 functions, `reports/ghidra-full/export`), the MMIO flow (`reports/server-research/
mmio_flow.jsonl`, 40,409 records), differential execution (`tools/ghidra-server/
diffexec.py`), Z30/Z6/Z7 matching (`tools/analyze_match.py`).

## 3. What is missing (exact stopping points)

1. **Live view does not start.** After the FrontEnd op 4 reply (`0x04150004`) the capture goes into
   mode 0 (`0x101f68d4`), the power automation sits in state 8, `StartLV` = `0x1e`.
   The SDES confirmation is necessary but not sufficient. The v8 recipes use substituted
   states, which is not an honest start.
2. **No sensor driver data.** The blobs `[0xc18faf34+0x14]` (mode records, 0x50 B) and
   `+0x18` (per-column calibration, 0x5860 blocks) live in NOR, not in the EG; zeros in QEMU.
   The mode table was taken from the camera (`hardware-inputs`, S22); the calibration has not been captured.
3. **The sensor does not answer meaningfully.** Writes on ch8 are parsed, but reads of `0x2c0a0814`
   (replies, status) are a constant. There is no storage of sensor registers and no window output from
   register `0x0000` (+10 first row, +12 row count, LE16).
4. **No frames.** No generator of TG frames over `0x20061230..0x2006128c`, RAW DMA over
   `0x20068500..0x2006851c` and the channels `0x20069850..`, IRQ99/IRQ94–98 on completion.
5. **The resizer does not execute in QEMU.** The v8 model exists only as a library. Registers
   (confirmed by the camera and the code):
   * horizontal T1: writer `0x10115578(block, rec+0xd0)`: `0x20069dd0` 7 words of phase
     masks (bit i = phase coefficient slot), `0x20069dec` 7 words of phase-end marks,
     `0x20069e08` 24 bytes of coefficients /128, the second block at +0x50; `0x20069e70` =
     output W << 16 | input W; `0x20069e74` = a << 16 | 8 << 8 | b. T1 write 0x178 B,
     pair table (pointer, count) `0x1136e4dc`; type 8 (4K) `0x1136d14c`, 5600 → 4000 = 7/5;
   * vertical T2: writer `0x10115704`, `0x20069d00`/`0x20069e78` input H,
     `0x20069ed4` output H, `0x20069ee8/eec` numerator/denominator and a/b, phases at +0x04,
     two blocks by Bayer row parity;
   * **the horizontal 7/5 filter is byte-for-byte equal to the vertical 7/5** (one family);
   * output: channel `0x20069a00` (row 6000 B = 4000 × 12 bit, 4 slots
     `0x82800000 + k*0x11a8000`), row counter `0x20069548`, status
     `0x20068210/270/2f4`.
6. **No final ISP scaler.** 3976×2236 → 3840×2160. The register was not found:
   the drivers write through a base taken from a structure; the static flow does not see it. Known from
   the camera: the factor is anisotropic-free (S60: width 3328 produced a crop, not a squeeze).
7. **No codec and no MOV.** Block `0x24070000` (width `0x24070e00` = `0x8000|W`, number
   of macroblocks `0x24070c80`, wait `0x240704f0`). The MOV multiplexer is known
   (`0x102c23c4`/`0x102c2506`, template `avc1`, colr/gama-pasp, `mdat` with `0x2c0000`),
   but recording never reaches it.
8. **GUI/LCD and buttons.** DMA fill is verified (v8); output of LV frames + OSD to the
   emulator window, buttons through the MCU model (No. 8/No. 10) are not done.
9. **Cache.** The interval model is not connected to CP15 c7 and the DMA of models 4–7.

## 4. Tasks (by priority)

**T1. Honest live view start.** Find who, after `0x04150004`, moves the capture into
mode 0 and which hardware event it waits for. Use the atlas and the Ghidra export (callers of
`0x101f68d4`), compare with z6-qemu `--photo-liveview`. Acceptance: `StartLV` = 0 without
writing to guest RAM and without calling internal functions from the debugger; the ch8 log
shows a mode-setup packet, as in S47/S48 on the camera.

**T2. The sensor as a device.** Store registers per ch8 frames (`81, reg. hi, reg. lo,
data…`), output the window from `0x0000` (+10/+12). Read replies — only from
documented firmware locations. Acceptance: on entering 4K the model reports the window
308/3174 (stock) and 32/3728 (S50+), in photo-LV 106/1132; the values are not hard-coded
for a specific build.

**T3. Frames and interrupts.** A frame per TG (height `0x2006123c`, period from the registers),
RAW DMA over the window `0x20068508/0c`, IRQ on completion. Pixels — synthetic Bayer
(a test chart with row and column markers), rows outside the sensor window are "empty"
(pink after the ISP). Acceptance: in 4K the same pools change as on the camera (S31/S32),
29.97 frames per second.

**T4. The resizer in QEMU.** Connect the v8 library model to the registers of section 3.5:
horizontal T1 + vertical T2, reading the input from the RAW slots, writing to the channel
`0x20069a00`, the row counter and the status. Camera rules (these are model inputs, not replies):
no more than 5 phases per block (7 phases — failure, S53), a step without matched coefficients —
stop after ~10 rows with status `0x20068210 |= 0x100` (S43), a read beyond the input —
hang (S55). Acceptance — the cross-checks of section 6, no branches by build name.

**T5. Final scaler and frame descriptions.** Find the final ISP scaling register: place the MMIO observer on a 4K run in QEMU after T3–T4 and
compare the writes stock / S60 (width in the description 3328). The frame descriptions the firmware builds
(Unicorn: only `0x101271c4` and `0x10127b68` depend on the table width),
use as the model input. Acceptance: S60/S61 produce a crop in the emulator, not a squeeze.

**T6. Codec and MOV.** Model `0x24070000`: width/MB registers, readiness, IRQ, lengths.
The stream — a template or x264 on the host, but "encoded" only after the firmware starts it.
Acceptance: a MOV on the virtual card written by the firmware (MOVS_RM/MOVFS), opens in a
player, SPS = the size from `0x24070e00` (S60: 3328×2160).

**T7. Screen and buttons.** LV frames + OSD into a window, buttons via the MCU (the status layout
taken from the firmware code). Acceptance: switch 1080p/4K from the menu and start recording with a button.

**T8. Cache.** CP15 c7 + DMA of models T3–T6. Acceptance: the S28 error (stale cache before
writing to the card) is reproduced, S29–S31 pass.

**T9. Data from the camera (done by the project author, not the implementer).** Capture the calibration blob
`[0xc18faf34+0x18]` and the mode records `+0x14` with a diagnostic build and put them into
`hardware-inputs/` as explicitly marked inputs. Without them T2/T3 use only what has already been captured.

## 5. What hurts the most right now

The most frequent loss of time is the 4K hang on the camera after size changes (S52,
S53, S55, S62). T3 + T4 + the check "width/height are consistent in all consumers"
close this first. Minimal useful result: the emulator says
"4K will hang" for S62 and "4K records" for S54, while executing the firmware.

## 6. "Blind" cross-checks against the camera

The model is configured **without** this table. The cross-check is done afterwards, in a single run.

| Build | Expected outcome | Camera |
|---|---|---|
| S13 | 4K and 1080p record, frames are live | yes |
| S24 | 1080p ≈5 fps, then everything stops after ~4 s | yes |
| S42 / S44 | 4K: the resizer stops after ~10 rows, no file | yes (pink screen) |
| S43-diag | counter `0x20069548` = 10, `0x20068210` with bit `0x100` | yes |
| S45 | 4K records, squeeze 14/15, pink stripe from input row ≈3174 | yes |
| S49 | no pink stripe, magenta tint and stripes on the left (odd window start 31) | yes |
| S50 / S51 / S54 | 4K clean, vertical 0.94 / 0.86 / 0.88 of 1080p | yes |
| S52 / S53 / S55 | 4K hangs (output 2236 / 7 phases / read past row 3728) | yes |
| S57 | 4K MOV with `pasp` 56:65, 1080p without it | yes |
| S60 | MOV 3328×2160, picture = crop of 3840 (scale as stock) | yes |
| S62 | 1080p records, 4K24 stuck on one frame, 4K30 black screen | yes |
| S33/S34/S35/S40 | 4K without change of field of view | yes |

## 7. Acceptance rules

1. Models and tests do not read `hardware-evidence/`, `reports/`, camera logs as the expected
   result. Hardware tables — only explicitly marked inputs.
2. 0 skipped tests (`run_tests.py`), a report with the SHA of the EG and QEMU.
3. "Reproduces" = a QEMU/Unicorn run with firmware execution + a JSON report.
4. The model does not write to guest RAM. Everything instead of hardware is under a `Z50_*_MODEL` flag,
   marked `hypothesis=1`; without the flag the behaviour is byte-identical.
5. Outcomes are split into: firmware refusal / unknown / emulation error. No
   unmodelled stage ever turns into "success".
6. QEMU is changed only through `prepare_z50.py` + `build-windows.sh`. Afterwards:
   `capture_mmio_trace.py` on S13 without flags — 0 exceptions and the same 1003 writes as a
   set (order between cores changes), `tg_register_probe.py`, `run_tests.py`.
   **A kit that does not build is not accepted.**
7. Intercepts — with an equivalence check (`s37_hook_probe.py`); writing into the EG image
   is forbidden (`guest_store_probe.py`, the EG area is read-only).
8. Pointers in scenarios — via `int.to_bytes(4, 'little')`.
9. Do not delete the explanatory comments in the generator and the probes.
10. State the source of every table verifiably (file, address).
11. Before handing firmware to the user — `photo_safety_probe.py`.

## 8. What is handed to the implementer

The archive `dist/z50-emulator-kit-20261101-v9.zip`: emulator sources, the generator and
the QEMU overlays, C models, probes and tests, firmware build and analysis tools
(`tools/`), documentation (`docs/`), decoded evidence from the camera
(`hardware-evidence/`, JSON only), server analysis results without the full
Ghidra export. Not included: Nikon firmware and EG images, the QEMU build, card images,
clips, caches, backups. The firmware and the Ghidra export the implementer receives
separately (`tools/extract_z6.py`, `tools/ghidra-server/`).
