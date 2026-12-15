# Nikon Z50 open gate: summary of experiments S1–S108

[Русская версия](EXPERIMENTS-S1-S108.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-11-05.

State as of 2026-11-05. Camera Z50, firmware C2.60, EG module, code base `0x10020000`. The full chronology with all addresses and
SHA-256: [AGENTS-docs-log.md](../raw/AGENTS-docs-log.md). Here is a short digest: what was tried, what worked and what is refuted.

Evidence labels:
**[CAM]** measured on the camera, **[USR]** said or seen by the user, **[EMU]** model only (Unicorn, QEMU, laboratories), **[HYP]** hypothesis.

## 1. Summary

| Question | Answer | Basis |
|---|---|---|
| A working open gate into a file | Yes, both builds below | [CAM] S107-base, S108 |
| Best clean file | S102/S107: 3840×2160 + `pasp` 56:65 | [CAM] S102; S107 was not captured as firmware |
| True 3:2 frame | S108: 3280×2160 without a label but with a grid | [CAM] S108 |
| Sensor coverage | 97.9 % of the height (3633 of 3712), width 100 % (S107) or 99.1 % (S108) | calculation + frame alignment [CAM] |
| 100 % of the height | No | [CAM] S52, S53, S55 |
| More than 3840 in width or 2160 in height | No: 3840×2560 crashes the recording | [CAM] S105-c |
| Screen at the full size in 4K | Yes, baked in | [USR] S105, [CAM] the S106 log |
| Preview of almost the full frame | The 9/2 filter at 9 taps | [CAM] LV frames and 5 size changes; [USR] not verified on the screen as baked in |
| 4K playback on the camera | Broken on S94/S108 | [USR] S94, S95 |
| Fine grid on a flat wall | S107: remainder 0.35–0.55 of 255; S108: also period 28, about 1.3 % of brightness | [CAM] |

Builds for installation: `output/open-gate-s107/EG1630VF.BIN` and `output/open-gate-s108/EG1630VG.BIN`.
On S108 the button checks are not done yet: switching 1080p↔4K, recording, a long double, photo.

## 2. The 4K video path (what stands where)

Values: stock → our chain.

| Stage | What it sets | Stock | Open gate |
|---|---|---|---|
| Sensor, ch8, reg. `0x0000` | line window | 308 / 3174 | **26** / 3728 |
| Mode, table `0x119a9f2e` | TG 3728, line 285 | 13 | **21** |
| RAW `0x20068500..` | y, height | 186 / 3174 | 190 / 3728 (interception of `0x101159d8`) |
| T1, horizontal, `0x1136d14c` | filter, output | 7/5, 4000 | 7/5, 4000 or 13/8, 3446 |
| T2, vertical, `0x1136e0c8` | filter, output | 7/5, 2268 | **13/8**, 2268, the width is always **4000** |
| Buffer, IMP0/1, block `0x2020` | width | 4000 | 4000 |
| ISP crop, line 5 | 3976×2236 | the same | the same |
| Final scale | 2236→2160 | register not found | the same |
| Coder, MOV | 3840×2160 | the same | 3840 or 3280 |

The main rules found on the camera:
- `start + y + TG = 501`: 308+186+7 = 26+190+285. Otherwise yellow-violet lines.
- The T2 width `+0x1a` must be 4000, otherwise the end of the frame is lost (ISP bit 6) and the file is not finalized.
- The T1 output is not larger than the input coverage: 13/8×4000 > 5600 stops the resizer.
- T2: 1, 3, 4, 5 phases work, 7 does not. Input lines beyond 3728 must not be read, even for cropped output lines.
- `b` (`0x20069eec`) has a window: at 3446 the values 738 and 1392 work, 492 and 2708 do not.
- The IMP rectangle `+0x40c` must fit into the input (W−20), otherwise status `0x2000`.
- The MOV finalization requires frames and JPEG thumbnails at the stop.

## 3. Stages

### S0–S13: bitrate and the menu

| Build | Experiment | Result |
|---|---|---|
| S5 | the first bitrate edits | recording longer than 30 minutes [USR] |
| S7, S8, S10 | 4K NORMAL | fail, HIGH works [CAM] |
| S11 | correct input of quality `0xb04` | 4K NORMAL 134 and HIGH 167 Mbit/s [CAM] |
| S13 | the High/Normal/Low menu | working base [CAM] |

### S14–S32: 1080p as open gate (dead end)

| Build | Experiment | Result |
|---|---|---|
| S14–S19 | readout type 3, packets, ISP, statistics | flicker, a green-violet frame, no file [CAM] |
| S20–S23 | logs to the card; sensor mode 19 | hooks work; a Nikon error in video [CAM] |
| S24 | request 8 for 1080p | the first open gate frames, but ~5 fps and freezing [CAM] |
| S25 | geometry of buffers 0x22/0x24 | worse, the preview freezes [CAM] |
| S26–S32 | loggers in the T-Kernel tasks | the stream stops after ~4 s from the 1080p coder side [CAM] |

Conclusion: the 1080p path is unpromising. A match of the settings in the laboratory does not predict the camera.

### S33–S50: full height in 4K

| Build | Experiment | Result |
|---|---|---|
| S33 | mode 21 | TG 3728 applied, the field of view unchanged [CAM] |
| S34, S35, S38 | capture size, calibration block, statistics | no changes; S102 showed they are not needed [CAM] |
| S37 | RAW hook | RAW 3728 applied, the field of view unchanged [CAM] |
| S40 | T1/T2 input 3728 | reached the registers, the field of view unchanged [CAM] |
| S42–S44 | T2 step without its own filter | pink screen [CAM] |
| S45 | the Z6 filter 3/2 entirely | the first working chain: full ISP but a pink band [CAM] |
| S46–S48 | the sensor command log | the window in reg. `0x0000` found [CAM] |
| S49 | window 31/3728 | the band went away, a magenta tint [CAM] |
| S50 | window 32 | the first clean frame, 91 % [CAM]; the 12-line lines were not noticed then |

### S51–S61: step and proportions

| Build | Experiment | Result |
|---|---|---|
| S51 | the calculated filter 8/5 | works, 97 % [CAM] |
| S52, S55 | 5/3, remove the crop | 4K breaks [CAM] |
| S53 | 23/14, 7 phases | hang [CAM] |
| S54 | 13/8, 4 phases | the limit: 3633 lines, 97.9 % [CAM] |
| S57 | the `pasp` label 56:65 | works [CAM] |
| S59–S61 | width 3328 | the coder accepts it but it is a crop [CAM] |

### S62–S93: the true width

| Build | Experiment | Result |
|---|---|---|
| S62–S68 | T1/T2 3446, the T1 tail, the buffer | pink screen, hang [CAM] |
| S69, S70R | USB debugger | reading of registers during recording [CAM] |
| S71–S75 | `b` over USB | the resizer came alive at `b` 738 [CAM] |
| S76–S83 | IMP logs | status `0x2000` at the end of the frame [CAM] |
| S84–S86 | parameters and MMIO scan over USB | live settings work [CAM] |
| S87–S89 | bisection, IMP rectangle, buffers 1/4 | `0x2000` eliminated, 2 failures found [CAM] |
| S90–S93 | traces of the file finalization | the ISP bit 6 lost at a T2 width ≠ 4000 [CAM] |

### S94–S108: file, cleanliness, screen

| Build | Experiment | Result |
|---|---|---|
| S94 | T1 3446, T2 4000, coder 3280 | the first true 3:2 [CAM]; lines; playback broken [USR] |
| S95 | 8/5 on both axes | comb, rejected [CAM] |
| S96 | sensor commands over USB | windows 26 and 38 remove the lines: ~600 → 0–3 [CAM] |
| S97 | S94 + window 26 | clean of lines; [USR] a grey grid |
| S98 | T1 4000 + window 26 | period 28 disappeared [CAM] |
| S99 | the stock reference with the debugger | a stock file without a grid [CAM] |
| S100, S101 | register recording, structure substitution | candidates eliminated [CAM] |
| S102 | remove S34/S35/S38 | recording intact, the file is cleaner [CAM] |
| S103 | the output rectangle log | the function found [CAM] |
| S104, S105 | 3280 baked in and the choice over USB | variant b works, c fails [CAM] |
| S106 | the window only in 4K video | the log confirmed [CAM], screen [USR] |
| S107, S108 | the 9/2 preview baked in | S108 captured [CAM], S107 not |

## 4. What works

- USB debugger: reading, logs, live T1/T2, buffer, coder, sensor.
- Build identification from the ROM bytes (`z50_firmware_identity.py`); the `S70R` magic does not identify the build.
- Recording over USB and file finalization in 4K24, 4K30, 1080p.
- Window 26, mode 21, RAW hook, T2 13/8.
- The choice of the coder size via 14 places `b.w` and the dead body `0x100bc20a`.
- The output window `(0,0,720,480)` only for 4K video.

## 5. What does not work or was not found

| Task | State |
|---|---|
| 100 % of the height | limited by 2268 lines, 5 phases and the 2236 crop |
| 3840×2560 | the camera crashes at the start of recording |
| Grid 28 in 3:2 | line amplification ~1.3 %; depends on the narrow T1 and the narrow coder; the mechanism not found |
| Remainder of 12 lines (7.14 and 8.27) | amplification ~0.4 % of the level; absent at the stock 4K |
| Final scale 2236→2160 | register not found; line 5 in RAM had no effect on writing |
| 4K playback on the camera at 3280 | broken, the cause not found |
| 1080p→4K switching failure | happened once on the screen with the triangular 9/2 [USR]; not reproduced over USB |
| fps above stock | not tried; the frequency is set by the sensor timing, not the mode table |

## 6. Refuted hypotheses

| Hypothesis | Refuted by |
|---|---|
| The hooks do not fire | S20-r1 |
| The lines come from USB, from the 13/8 filter, from the window height | S93, S96 |
| Divisibility by 128 for playback | S95 |
| The number and alignment of the tiles | S72, S74, S84, S85 |
| The width divisible by 16, stride, IMP input addresses | S79, S84 |
| The separation of IMP0/IMP1 | S81 |
| The consumption of the whole line | S91-r1 |
| The parameter `b` controls bit 6 | the iteration of `b` |
| The calibration block creates the line error | the average difference 0.00 % |
| The RAW block `0x20068500` is enabled | comparing the dump at the stop with live data was a mistake, S100 |
| The group `0x2006b370` | S101 |
| The period of 2 lines | the spectrum |
| A fixed grid from T1 by columns | 0.05 of 255 |
| Only the band causes the grid | T1 4000 + coder 3280 give 0.31 |
| The bitrate removes the squares | High did not help; above High is not tested: the cards are UHS-I only |

## 7. Lessons

1. First measure the period in sensor lines, then iterate the values.
2. Compare only the live with the live and one scene with one scene.
3. A frozen frame looks like success: different frames in a row and register reads are needed.
4. Do not count `0x55` as zero: P is zeroed before the magic.
5. Before deriving something from an experiment, check that the setting was applied (line 5).
6. Laboratories check only the contracts. They do not confirm a recording.
7. A metric does not catch everything: the grid was found by the eye of the user on a flat wall.

## 8. Emulator

Run of 2026-11-05: 505 tests passed, [`emulator/run_tests.py`](../../../workspace-2026-12-16/emulator/run_tests.py).

| Can do | Cannot do |
|---|---|
| Booting EG in QEMU, T-Kernel, files on the card | Full video recording: `recording_lab` stops at the start gate |
| Running individual firmware functions in Unicorn | A stable live view: StartLV gives `0x1e` |
| Models of the resizer, frame DMA, sensor commands | The rules 501 and T2 = 4000, the loss of bit 6, the file finalization |
| Photo check: static control and booting | Taking photos, the screen, the grid, playback, the coder |

The emulator helped to verify patches before installation: it caught errors like byte overlaps and writes past the address. But it never predicted the cause of a failure on the camera. All the main findings were obtained from the camera over USB. What to finish: [TZ-S109.md](TZ-S109.md).
