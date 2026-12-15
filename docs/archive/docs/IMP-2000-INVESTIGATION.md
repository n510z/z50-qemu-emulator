# IMP status 0x2000: analysis after S78

[Русская версия](IMP-2000-INVESTIGATION.ru.md)

> Archival document. Original: the emulator working folder, 2026-11-03 to 2026-11-04.

The real saved bytes of S78 were used:
`83c15f23eb842340c3c55a8aa9ba4b08f29f0dd3f5f0fd717b6db847e24e03b1`.
During this analysis the camera was not booted and not reflashed.

## What was narrowed down

`tools/compare_imp_capture.py` checks the lengths and SHA of the saved blocks,
comparing the historical working 4K30 (`s70r-4k30-record-full`, rec0-2s)
with the moment of the first release of the double task of S78 4K24.
The result is `reports/v11-imp-register-comparison.json`.
The name of the historical folder does not replace ROM identification.

For both IMPs:

| Field | Historical record | S78 at release |
|---|---|---|
| +0x20 | 0x3fffbfff | 0x3fffbfff |
| +0x28 | 0 | 0x2000 |
| +0x48 | 4000×2268 | 3446×2268 |
| +0xbc | 6 | 4 |
| +0xc4/+0xc8/+0xcc | 736/736/720 | 928/928/902 |
| +0x218…+0x224 | four non-zero values | four zeros |
| +0x30c | 6000 | 5184 |

This is a comparison of different phases and frame rates, not an isolated A/B experiment.
An identical +0x20 excludes only a difference of this recorded value.
The functional purpose of each bit of +0x20 and +0x28 is not proven.
Renaming 0x2000 into a "DMA error", an "overflow" or
a "wrong width" without separate confirmation is not allowed.

## The writers and the boundaries of the proof

In native code `0x101113b8(ctx, bank, values)` writes four words:
at bank=0 into +0x218…+0x224, at a non-zero bank — into +0x228…+0x234.
The unit is taken from `ctx+4`, the step between IMPs is 0x40000. This confirms the way
of programming the addressed fields, but not their participation in the current video path.
The static atlas did not find direct calls of this entry; its completeness is limited.
Therefore the zeros alone do not prove the absence of an input frame.

The configuration service `0x100e19f2` calls `0x10111414`, `0x1011142a`,
`0x1011145a` via the cfg+0x0c pointer. These functions configure a different range,
starting at +0x300; it must not be mixed with the four words of +0x218.
The disassembly is saved in `reports/v11-imp-config-disassembly.txt`.

The activation `0x10110d8e` writes 1 into +0x10 and +0x08 of the selected IMP.
A separate call `0x10110da8` writes 1 into +0x0c.
The ISR reads +0x24, writes the read value back, classifies the status
with the mask 0x27ef2080 and calls the callback. The native execution of this chain has already
been verified in `v11-s78-native-isr.json`; the hardware cause of bit 13 is unknown.

## The next measurement

A snapshot of both IMPs **after configuration, before activation**, correlated
with the already available snapshot of the release and the IRQ, is useful. Needed: +0x20/+0x24/+0x28,
the geometry/tiles, the ranges +0x218…+0x234 and +0x300…+0x3fc, the unit and dual.
The existing S78 journal confirms the error but does not restore this phase.
Until such a comparison, changing the buffer addresses, suppressing 0x2000 or issuing done
is unjustified. Post-failure RAM is not fed into the emulator as a ready start.

For this measurement S79 was prepared — see `output/open-gate-s79/INSTALL-RU.md`.
A compact 64-byte snapshot in the existing gap between the diagnostic
buffers is used; seven disputed fields of both IMPs are captured before activation.
The final SHA: `ef0446e1198bedafa087f8ec4043c904719f88dbf6d108e254eb24e9ba32ec28`.
56 tests and the QEMU boot/static check passed. The first draft version was rejected:
the hook was placed at an address with alignment 2 instead of 4, and the native test
detected an incorrect PC load. In the final version the hook is located at
0x10110d90, the original PC-relative load is preserved, the remaining instructions
are executed in the wrapper. S79 was not installed yet and not physically verified.

## A comparison of the IMP configuration: working 4K and the 3446 failure (2026-11-03)

**The emulator does not help here:** the apply function `0x100e281a(ctx, cfg)` is a pure
copying of the cfg fields into the registers (`0x10111094` +0x84…+0xa8, `0x10111126` tiles,
`0x10111174`, `0x101111c2`, `0x1011128e`, `0x10111050` size, `0x10111240`,
`0x10111044`, `0x1011107e`, `0x10111204`, `0x101112ca`) without computations.
A run with an invented cfg would show only the substituted values.

Therefore real registers were compared: S80 (working, FEE2 during recording),
the historical S70R 4K30 and the copy made by the S79 firmware in the error branch
before the IMP reset (the S76 snapshot). The differences in the area 0x000…0x0fc:

| Reg. | Working (S80 = S70R) | S79 error | Written by |
|---|---|---|---|
| +0x18 | 7 | **1** | not by configuration (state; probably the mask of active channels) |
| +0x28 | 0 | **0x2000** | nobody reads it (raw status) |
| +0x48 | 4000×2268 | 3446×2268 | size, cfg |
| +0x7c | 0 | **1 (IMP0 only)** | not by configuration |
| +0xa4 | 0 | **2 (both IMPs)** | not by configuration (between +0xa0=3 and +0xa8=4 from cfg) |
| +0xbc…+0xcc | 6 tiles 736/736/720 | 4 tiles 928/928/902 | cfg |

+0x58/+0x64 fluctuate between the working snapshots (0/1); this is not a failure sign.
Everything else written by the configuration matches: +0x08/0c/10 = 1, +0x20,
+0x40=5, +0x84=1, +0x8c=3, **+0x98=0x400, +0x9c=2267 (H−1)**, +0xa0=3, +0xa8=4,
+0xb4=0x1d1f, the output addresses (the banks kind 3/4). Of the configurable fields only
the size, the tiles and the row stride +0x30c differ (6000 → 5184).

**Newly observable failure signs:** +0x18 falls from 7 to 1, +0xa4 = 2 appears
and IMP0 has +0x7c = 1. The names of these registers are not established.

**The next measurement:** extend the IRQ journal (S82): in each record additionally
save +0x18, +0x28, +0x7c, +0xa4 and +0x360 of both IMPs — both on S80
(the completion events) and on 3446. This will show which channel does not complete.

For this measurement S82 (3446) and S82c (4000) were built: instructions (../output/open-gate-s82/INSTALL-RU.md — document not included).

## S82c on the camera, 2026-11-03: the normal sequence of IMP events in 4K

ROM = S82c (`reports/s82c-identity.json`). Both 4K24 recordings passed normally
(Stop and the settings return `0x2001`).

- Experiment 1 `20261103-153529-s82c-control`: the journal was filled by preview events
  (4 events per frame: `0x18001000|0x18001700`, `0x800`, `0x8`, `0xa`, group 0,
  dual=0). The client was fixed: during the substitution the journal is kept "full" (counter 256),
  released by the last command before StartMovieRecord, the tail is read.
- Experiment 2 `20261103-153714-s82c-control-r2` (`reports/s82c-control-r2-log2.json`):
  the recording events were recorded (dual=1). Per frame, at each IMP:

| Status | Resizer lines | Progress | Assumption |
|---|---|---|---|
| `0x18001000` / `0x18001700` | 1–4 | 3–20 lines | frame start |
| `0x800` | 9–12 | ~40 lines | — |
| `0x8` | ~815, then ~1631 | IMP0 2268×736 | end of the tile column |
| `0xa` (`0x8`\|`0x2`) | 2268 | 2268×736 / 2268×720 | end of the last column and of the frame |
| `0x2` (sometimes) | 2268 | — | — |

All the events are **group 0** (no bit falls into the mask `0x27ef2080`).
**In working 4K there is neither `0x2000` nor the bits `0x14a0000`.** The bits `0x14a0000`
occurred only in the preview of a single IMP (S81 #0). +0x18 at the `0x800` events = 7,
at the end of a column it falls to 5/3/1, at the end of a frame 0 — hence
+0x18 = the mask of the still active channels, and 1 at the 3446 failure is a normal state
"in the middle of a column", not an error sign. +0xa4 in the working mode is always 0.
The IMP reads the previous frame of the resizer (a column completes at 815 lines
of the current one) — a pipeline with a one-frame delay.

**What S82 (3446) will give:** the same sequence up to the error moment. Expectedly
`0x2000` will arrive instead of the `0x8` of the column end; hypothesis (not proven): bit 13 is
a variant of bit 3 ("column") signalling its unsuccessful completion.

## S82 on the camera, 2026-11-03: where exactly 0x2000 appears (3446, dual)

`reports/usb-captures/20261103-154224-s82-dual`, `reports/s82-dual-log2.json`. ROM = S82.
The journal (114 records) was read after 0.5 s; USB disappeared at a later read (~14 s).

| # | Callback | Status | Resizer lines | IMP0 / IMP1 progress | +0xa4 |
|---|---|---|---|---|---|
| 104 | IMP0 (dual=0) | `0x14a0000` (group 1) | 319 | 794×712 | 0 | the last preview frame |
| 105–106 | IMP0, IMP1 | `0x18001600` | 2268 → 1 | frame start | 0 |
| 107–108 | IMP0, IMP1 | `0x800` | 12–13 | ~40 lines | 0 |
| 109–110 | IMP1, IMP0 | `0x8` | ~1064 | IMP0 2268×928 | 0 | column 1 |
| 111 | IMP0 | `0x8` | 2130 | 2268×928 / 2268×902 | 0 | column 2 |
| **112** | **IMP0** | **`0x2000`** (group 1) | **2268** | 2268×928 / 2268×902 | **2** |
| **113** | **IMP1** | **`0x2000`** | 1 | the same | **2** |

**Conclusion:** at width 3446 all the tile columns of both IMPs complete with the ordinary
`0x8`. The failure occurs at the moment of the frame-end synchronisation (the resizer has finished writing
2268 lines): instead of `0x2` ("frame ready"; in working 4K it arrives together with
the last `0x8` as `0xa`) the IMP issues `0x2000`, +0x28 = 0x2000, +0xa4 = 2.
Bit 13 is the unsuccessful completion of a frame; bit 3 "column" has no relation to it
(the earlier hypothesis "0x2000 instead of 0x8" is refuted).

**Hypotheses about the cause (not verified):**
1. The IMP output does not accumulate the expected frame volume. The clean output column widths
   (minus the overlaps of 40): working 4000 → 696 / 656 / 656 / 656 / 656 / 680
   (multiples of 8); 3446 → 888 / 848 / 848 / 862 (862 and the total 3446 are not multiples of 8, and 3446
   is not a multiple of 16). Against: FHD 1866 (columns 952 / 914, also not multiples of 8) works
   in a single IMP — but that is a different output path.
2. The consumer after the IMP (the final scale / encoder) is designed for a different width and
   does not confirm the frame.

**A verifiable next step:** width 3440 (= 16 × 215; 3440 × 13/8 = 5590 ≤ 5600,
the input does not exceed 5600) on the same 13/8 filter; b is selected by a live substitution
of FEE3 (estimate by the slope 492@4000 / 738@3446 ≈ 741). If with 3440 the frame completes with
`0xa` — the cause is the divisibility of the width.

The check of hypothesis 1 was built: S83 (../output/open-gate-s83/INSTALL-RU.md — document not included) (width 3440). In the resizer model the derivation of the horizontal stride was fixed: now it is taken from the T1 record.

## S84 on the camera, 2026-11-03

**Control** `reports/usb-captures/20261103-162918-s84-control`: ROM = S84; the stock
parameters (4000/6000/2268, the T1/T2 records from S84) were fed over USB (151 FEE5 records),
the 4K24 recording passed normally, the file was created (`0x59190003`), Stop and the restoration
`0x2001`. The hooks fired on the camera: T1 = 349, T2 = 1, size = 60, buffer = 179.
**The "parameters over USB without reflashing" mechanism is confirmed on the hardware.**

**Experiment 3440, b=741** `reports/usb-captures/20261103-163001-s84-3440-b741`
(`reports/s84-3440-log2.json`): the parameters from S83 were fed over USB. The resizer
`0x20069e70 = 3440<<16|5600`, `0x20069eec = 0x02e50011` (b=741) — **a full frame
of 2268 lines; b=741 fits 3440**. IMP0/IMP1 3440×2268, tiles 928/928/896.
The IMP sequence is the same as at 3446: frame start, `0x800`, `0x8` at ~1060
and ~2128 lines, then **`0x2000` at both IMPs at 2268, +0xa4 = 2**. USB stayed
alive, Stop `0x2001`, but then D0A4 = 0x400 and the settings return `0x200f` — the camera
is in the recording-failure state.

**Conclusion:** the hypothesis "width not a multiple of 16" is **refuted** (3440 = 16·215 gives the same).
What remains: the consumer after the IMP (the final scale/encoder) is set for an input of 4000
and does not complete a frame of a different width; or the row stride (5168 instead of 6000). Both
are checked over USB on S84 without reflashing (`--stride 6000`; the search for the input width
of the final scale is the next static step).

**Experiment 3440, b=741, stride 6000** `reports/usb-captures/20261103-163225-s84-3440-s6000`
(`reports/s84-3440-s6000-log2.json`): P is 3440/6000/2268, the buffer hook fired 113
times. The resizer and the IMP are 3440×2268, the `0x8` columns normally, then **`0x2000` at both
IMPs at the end of the frame, +0xa4 = 2** — unchanged. USB disappeared after reading the journal.
**The hypothesis "row stride 5168" is refuted** (with the stock 6000 the same).

In total, excluded: width not a multiple of 16 (3440), the row stride (6000), the dual mode
(S81), the input addresses (S79/S80), the number and width of the tiles (S72/S74). Everything
configured in the IMP itself matches working 4K, except the size and the tiles.
What remains is the block after the IMP (the output channels / the final scale / the encoder), which
awaits a frame of the working width. The next step is to find statically who reads the output
buffers of the IMP and with what width (the banks kind 3/4: 0x88a4a400…, 0x88ffd600…).

## Who reads the IMP output buffers; the "columns per IMP" hypothesis

The IMP task descriptor (`0xc23347b8`) is filled by `FUN_100b0eda`/`FUN_100ac982`: the input is
the resizer frame queue (ctx+0x124), the outputs are the frame queues `0xc23338bc` (kind 3),
`0xc2333a94` (kind 4), `0xc2333c6c` (kind 7/8); their consumers are the modules further along
the pipeline. The IMP has no registers of the output geometry (only the input size +0x48),
therefore it does not configure the IMP output width.

A comparison of the journals: in working 4K each IMP has 3 columns and the last one ends
exactly at the frame synchronisation (`0xa`); at 3440/3446 — 2 columns, ready by line ~2128,
and the synchronisation gives `0x2000`. The check of 6 tiles in S72 was invalid
(b=492). For the check S85 was built (../output/open-gate-s85/INSTALL-RU.md — document not included): the number of
tiles as a USB parameter.

## S85 on the camera, 2026-11-03: 3440, b=741, 6 tiles

`reports/usb-captures/20261103-165942-s85-3440-t6`, `reports/s85-3440-t6-log2.json`. ROM = S85.
The tile substitution worked (P+0x2c = 1): IMP0 `+0xbc = 6`, tiles 672/672/480.
The sequence: frame start, `0x800`, `0x8` at lines ~800 and ~1603, the last
column `0x8` **at 2268 — in time exactly as in working 4K**, and immediately `0x2000` at both
IMPs, +0xa4 = 2. USB disappeared later (at the read before the stop).

**Refuted:** "too few columns per IMP" and "the IMP finishes earlier than the synchronisation".
Now the IMP is configured and works like in working 4K in every respect (tiles, columns, timing,
input addresses, mode, stride), except the width 3440 against 4000. Hence the condition "frame
ready" depends on the width through what lies outside the IMP registers: the output
frame descriptors from the queues `0xc23338bc`/`0xc2333a94`/`0xc2333c6c` (the buffer sizes are set
when the pools are created for width 4000) or the consumer after the IMP. The next step is
to find who creates these pools/descriptors and with what sizes, and to expose them into P.

## The IMP output frame pools and the final stage (static analysis, 2026-11-03)

- The IMP output frame queues are created by `FUN_100adeca` (by the shooting type ctx+0xd):
  `FUN_100fee22(pool FUN_10125fdc(0), state, 0xc23338bc)`,
  `FUN_100febb2(pool FUN_10125a20(0), state, 0xc2333a94)`,
  `FUN_100feef2/FUN_100fef5c(pool FUN_1012654e(0), state, 0xc2333c6c[, 0xc2333e44])`;
  the pools are configured by `FUN_10125f74(state,3)`, `FUN_101264a8(state,2)`, `FUN_101259b8(state,4)`.
  Draining `FUN_100add72`/`FUN_100ae534`, sampling `FUN_100ffd36`/`FUN_100ffc7e`.
- The final stage descriptor `FUN_10122b76` (the same place as the S59 `0x101230e4`):
  +0x1a/+0x1c stride = (w+15)&~15, +0x1e/+0x22 width, +0x20/+0x24 height,
  +0x44/+0x46 = 3840×2160 and +0x40 = 1 for 4K recording. It takes the width via
  `0x101e6198` from the pointer table in RAM `0xc18dbf38` (a copy of EG `0x11de954c`), but
  that branch is the photo sizes (5568×3712, 4176×2784, …), without 4000/3840.
  S60 on the camera already showed: an edit of +0x44/+0x1e/+0x22 gives a crop, not a scale.
- Conclusion: the IMP output consumer expecting width 4000 was not found statically
  (nor was the register of the 4K final scaler). The IMP has no output geometry.

**The proposed measurement:** extend the FEE2 whitelist to the registers that
the firmware itself writes (the list from `reports/server-research/mmio_flow.jsonl` and the QEMU traces,
as in S21 — only the firmware-writable addresses), capture them during a working 4K recording
on S85 and find the blocks with the values 4000/2268/6000/3840/2160; then compare with 3440.

For this, S86 was built (../output/open-gate-s86/INSTALL-RU.md — document not included): the FEE2 reading was extended to the video-pipeline blocks, the client `z50_mmio_scan.py`.

## S86 on the camera, 2026-11-04: a block with width 4000 was found

A register scan (`tools/z50_usb/z50_mmio_scan.py`) during recording.
- `20261104-032817-s86-ctl-r2`: a 32-bit read of `0x20160400` dropped USB
  (0x2016xxxx are byte registers); the camera rebooted itself. The blocks 0x2016/0x2017 are excluded.
- `20261104-032938-s86-ctl-r3` (working 4K): 169 groups read; a drop at `0x202c5b00`
  (the block excluded). Matches: `0x20202044 = 6000`, `0x20202048 = 4000`.
- `20261104-033157-s86-3440` (3440, b=741): the block 0x2020 was read before the drop.

The block `0x2020xxxx` reads the same resizer frames: `+0x230…` contains the slot addresses
`0x84b50000…`, and `+0x3xxx` — the output buffers. A comparison of the working and the 3440:

| Register | Working | 3440 | Source |
|---|---|---|---|
| `0x20202044` stride | 6000 | 5168 | the frame descriptor (+0x26) |
| **`0x20202048` width** | **4000** | **4000** | **the EG table record `0x11304ec8`** |
| `0x202020cc` centre | 2000/1134 | 1720/1134 | computed from the width |

The chain: `FUN_100bb0cc` (the message `0x42180431`, the handler `FUN_100deb7e` →
`FUN_101103a4`) takes the stride from the frame descriptor, and the width — from `FUN_100bb344` =
`0x11304ec8 + index·0x1c`, field `+0x18`. The index is selected by `FUN_100baed4`: in 4K recording 2,
the record `0x11304f00` = {`0x0b0003`, `0x1400`, `0x2249`×3, …, W 4000}. These values matched
`0x20202050…60` on the camera. The table was not changed in any build S63–S86, therefore
the block 0x2020 always considered the frame to be of width 4000 at the real 3446/3440.

A correction: `D0A4 = 0x400` right after Stop is temporary (the file writing): after a few
seconds on S86 it became 0; the earlier conclusion "always the failure state" is inaccurate. The client now
waits 3 s before returning the settings.

## S87 on the camera (2026-11-04)

- The 4K24 control writes a file, the record substitution fired 182 times.
- 3440, b=741: `0x20202048` = 3440, but `0x2000` and `+0xa4 = 2` at the end of the frame remained. The width of the `0x2020` block alone is not enough.
- The record fields +8/+0xc/+0x10 equal `0x3000 × W / 5600`. At 3440 that is `0x1d7c`; the client now computes them itself.
- The experiment with these fields: the registers applied, `0x20202008/0c` = 1 at the moment of reading, but USB disappeared before reading the journal. The result is unknown.
- At the wrong width USB disappears a few seconds after the start at different addresses. The journal is now read first (`--isp-full`).

## A USB series on S87 (2026-11-04)

- The scale `0x1d7c` at 3440 applied; `0x2000` remained.
- Width 3968, the stock 7/5 filter, b=506, 6 stock tiles 736/736/688: a full resizer frame, the same 3 columns and timing, and again `0x2000`. The stride 13/8 and the filter are excluded; any width except 4000 fails, even 32 pixels less.
- At the moment of the failure `+0x18` = 1: channel 0 is not complete; in working 4K it is 0 by the end of the frame. The IMP does not consider the frame finished by the arrival of the synchronisation.
- After such a failure `D0A4=0x400` persists, and the settings restoration gives `0x200f`: a camera restart is needed.
- The next split: A — resizer 3968, buffer/IMP 4000; B — resizer 4000, buffer/IMP 3968 (`--buf-width`).

## Experiment A (2026-11-04): resizer 3968, buffer and IMP 4000

- No `0x2000`: the journal is filled completely (256), all the events are group 0, the double IMP task is alive during the whole recording, the frame reaches `+0x18 = 0`.
- Hence the failure follows the width of the buffer/IMP descriptor (G+0x24), not the resizer width.
- The picture is corrupted (pink and white bands, the top ~10 % of the frame in bands), there is no `4002` event, the `0x400` prohibition is not lifted, a restart is needed.
- `D0A4=0x400` during recording is the norm; the same in the control.

## Experiment B (2026-11-04): resizer 4000, buffer and IMP 3968

- `0x2000` is present, the IMP task died. But the camera stopped the recording normally, the file was recorded and closed: DSC_0005.MOV, 243 frames, 10.1 s, decodes without errors, the content is motionless pink-green noise bands.
- There are two failures and they are independent: a buffer/IMP width other than 4000 gives `0x2000`; a resizer width (T1/T2/row 5) other than 4000 gives a lost file and a stuck prohibition.
- The encoder works and closes the file even without frames from the IMP.
- A hypothesis, not proven: the block after the IMP awaits 4000; channel 0 does not complete before the synchronisation.
- After B, the next start gives `A004` even at the stock width until the camera is restarted. A full scan of the blocks at a wrong IMP width has not been captured yet.

## The IMP output rectangle (2026-11-04)

- The earlier conclusion "the IMP has no output-geometry registers" is wrong. `FUN_100e19f2` calls `FUN_10111910` (`+0x400`, `+0x40c`) and `FUN_1011193c` (`+0x430…`, `+0x488…`). Our dumps ended at `+0x3ff`; these registers were not read.
- The table `0x11369494`: 3980×2240, offset (10,14); 3980 + 2×10 = 4000. No build changed it.
- A hypothesis (not verified on the camera): when the input is already 3980, the output is not filled by the end of the frame, and `0x2000` arrives instead of `0x2`. This agrees with the control, experiment A, experiment B and 3968.

## The output registers on the camera and S88 (2026-11-04)

- Working 4K: `+0x40c = 0x0f8c000a`, `+0x400 = 0x000e08c0`, stride `+0x4c8` = 3984, the second stride `+0x470` = 1392, identical on both IMPs.
- Mode B (input 3968): the rectangle stayed 3980. The mismatch is confirmed on the camera; that it is the cause of `0x2000` is not proven yet.
- S88 (`output/open-gate-s88/EG1630UV.BIN`) makes the rectangle width a USB parameter. The main experiment: `--experiment-s88 --buf-width 3968 --stride 6000 --isp-full`.

## S88 on the camera: the cause of `0x2000` found (2026-11-04)

- The cause: the IMP output rectangle (`+0x40c`) is wider than the input. With a rectangle of "width − 20" there is no `0x2000`.
- Mode B + rectangle 3948: a journal without errors, the task is alive, DSC_0004.MOV 354 distinct frames, but bands due to the difference of the resizer and IMP widths.
- 3968 across the whole pipeline: no `0x2000`, a live clean frame on the screen during the 4K recording (a narrow band on the right, thin colour lines). No file, `D0A4=0x400` after the stop, the restoration `0x200f`.
- The journal holds 256 records; there are no errors in the earliest of them; the error snapshot per recording did not fire, the task is alive in all the recording snapshots.
- The second failure remains: the file disappears at a modified T1/T2/row 5. The next experiment: `--width 3968 --b 506 --keep-row5`.

## The second failure: row 5 is not guilty (2026-11-04)

- 3968 with the stock row 5: no `0x2000`, the picture is alive, no file. Row 5 changes only the scale and the frame edge.
- The failure remains with modified T1/T2 or b. A full snapshot of the ISP/resizer and of the IMP output differs only in the frame phase and the statuses.
- The camera now survives the recording, hence the encoder blocks can be compared with a full scan.

## A full scan at 3968 (2026-11-04)

- 271 groups in both runs, USB was not lost.
- In the control the transfer to the card goes on (`0x2a100004 = 0x2c310200`); at 3968 the SD controller idles. The data do not reach the card.
- The encoder block `0x2407` differs; the size settings are the same. The meaning of the differences is unknown so far.
- b ≠ 492 at width 4000 has not been checked yet; the next experiment: `--experiment-s88 --b 506`.

## b is not guilty (2026-11-04)

- b=506 at width 4000: the value applied, the file was created, the settings were restored. The second failure is related to the width of T1/T2.
- 3440 on S88 has not been captured yet: the camera answered "busy" before the first command.

## 3440 on S88 (2026-11-04)

- Stride 13/8, b=741, rectangle 3420: no `0x2000`. The journal is filled; it contains the ordinary frame end `0xa` and `0x2`.
- The frame on the screen 5 s after the start is clean, without bands and edge.
- ~5.4 s after the start USB disappeared (`0x800703E3`), the stop was not executed. The field of view as open gate was not measured.

## The second failure narrowed to the `0x2020` block (2026-11-04)

- The frame size literal goes only to the memory allocation; no check against `0x2006953c` was found.
- In the control and in mode B the `0x2020` block works and the recording to the card goes on. At 3968 it stands still, the SD controller idles.
- The stride 6000 at 3968 did not help: the stride is excluded. From mode B the only remaining difference is the width of T1/T2.
- The connection of the block stop with the loss of the stream is probable but not proven. Next: the 0x48- and 0x44-byte blocks that `FUN_100bb0cc` passes to the block, and the conditions of its launch `FUN_100bb1de`/`FUN_100bb222`.

## Experiment A with a full scan (2026-11-04)

- The settings of the `0x2020` block match the control, but the block stands still: `0x20202008/0c` = 0, `0x20203004` = 0, `0x2020302c` = 2, `0x20202220` = 1. The SD controller is active at the same time.
- Hence the matter is not the block configuration but the resizer output not being 4000.
- The next try: keep the resizer output 4000 with the 13/8 filter, and take the buffer and the IMP as 3440.

## 13/8 at an output of 4000 (2026-11-04)

- The resizer stalled: the line counter 0, the block reads as `0x0e900000`, the recording stop `A004`, no file. The T1 output cannot be larger than the input coverage. This path is closed.

## The `0x2020` block in the code (2026-11-04)

- The task for the whole recording: `FUN_100bb1de` launches it once, `FUN_100deb7e` writes the settings, sets `+0x08`, waits for the flag without a timeout, finishes with the message `0x42180401/402`.
- `FUN_100bb222` updates part of the settings on every frame. Therefore `0x202020d4` is a setting, not a progress; the earlier record is wrong.
- `0x20202220` changes in the working mode B too; it is not an error sign.
- The interrupt handler of the block has not been found yet.
- The block settings in B and in 3968 with the stride 6000 match. The combination T1/T2 3968, the stock row 5 and the stride 6000 has not been checked.

## The `0x20203000` block: geometry in a command list (2026-11-04)

- 3968 with the stock row 5 and the stride 6000: no file. It is exactly the width of T1/T2 that triggers the failure.
- The block inputs: the second channel of the resizer (`+0xa0…`) and two IMP output queues (`+0xc0…`, `+0xe0…`).
- The block reads a command list from RAM: `+0x48 = 0xc920b200`, a header of 0x80 bytes and up to 16 tile records (`FUN_1011458a`, `FUN_1011434a`). Therefore the register scan did not see the geometry.
- `--isp-full` now reads this list first.

- The list is built by `FUN_100aa9c0` on every frame: the W/2ⁿ and H/2ⁿ levels from the frame descriptor, resembling a resolution pyramid. The purpose of the block is not confirmed.

## The command list and S89 (2026-11-04)

- In the list `0xc920b200` level 0 stays 1000×567 at a resizer width of 3968, level 1 — 500×284. The stride 4512 = 1000 pixels of 36 bits.
- The values come from the EG tables `0x113690e8` and `0x11369160` via the buffers 0x22 and 0x24.
- A hypothesis, not proven: the second channel of the resizer delivers W/4 while the list awaits 1000. It agrees with the control and mode B (a file exists), experiment A and 3968 (no file).
- S89 (`output/open-gate-s89/EG1630UW.BIN`) makes these widths a USB parameter.

## S89 on the camera (2026-11-04)

- The substitution works: the list became 992×567, 496×284 and so on, the stride 4464, the addresses recalculated.
- No `0x2000`, the picture is alive. There is still no file, the `0x400` prohibition remains. The quarter buffers alone are not enough.
- The state of the `0x2020` blocks on S89 has not been captured yet.

## A full scan on S89 (2026-11-04)

- At 3968 the `0x2020` block now works: `0x20202008/0c` = 1, `0x2020302c` = 0, the encoder is in the control state. The 1000/500 tables were the real cause of the block stop.
- There is still no file, no new objects on the card, the `0x400` prohibition holds. The capture stop completed normally (`c1890864` and `c189086c` = 0). What remains is the encoder and the file-writing side.
- The "busy" answer `0x800700AA` after a failed experiment may require reconnecting the cable, not only a restart.

## The recording side (2026-11-04)

- `D0A4 = 0x400` comes from `FUN_1034fb54` and means that the `MovieRecordApplicationService` module is busy: the state `0xc18e70b0` is not 0 (1 — recording, 2 — finalisation) or bit 8 of the word `0xc18e70c4`.
- A user report: on S89 at 3968 a thin green stripe on the left; the camera apparently hung at the end of the recording; later it disappeared from USB.
- The encoder input `FUN_101271c4` takes the size from the size table and at 3968 it is stock.
- The client now reads the state of the recording module during the recording and after the stop.

## The state of the recording module (2026-11-04)

- During the recording the state is 1 in both runs. After the stop the control returns to 0, while 3968 stays at 2 (finalisation).
- The frame counter `0xc18e70b8` reached 333 (13.9 s at 24p): the recording module received frames during the whole recording.
- The failure is at the finalisation or in the delivery of the stream to the card, not at the start.
- The block `0x2010` (3 → 7 in all the failed runs) issues rectangles and tables; this resembles a measurement; the connection with the encoder is not proven.

## The completion chain (2026-11-04)

- A correction: the conclusion "no stream, the card idles" is wrong. In the multiplexer there are 312 frames and 252 MB of data, the recorded time 12 s, the path `A:\DCIM\` in the file context.
- The multiplexer finished draining the queues. The file stops before the finalisation: the file index `c288ff50` = 0, the finalisation `FUN_10294f34` not started.
- The blocking is located in `FUN_10256f12` or earlier: a suspicion on `FUN_10257026` → `FUN_1027cc5a` (metadata near `WriteStillImage`). Not proven.
- The next step: pass marks in `FUN_10256f12` (S90) or reading the task stacks.
