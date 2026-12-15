# The S122 session (08.11.2026): an analysis of the S121 line and the S122 build

[Русская версия](s122-session.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\S122-SESSION-RU.md.

Sources: [`docs/AGENTS.md`](../../../workspace-2026-12-16/docs/AGENTS.md) (up to S112), `docs/research/S112..S120-SESSION-RU.md`, [`docs/TZ-S121-RU.md`](../../../workspace-2026-12-16/docs/TZ-S121-RU.md),
the manifests and the **bytes** of the images `output/open-gate-s1xx`, the USB captures `reports/usb-captures/*`.
Classes: [CAM] camera, [UNI] Unicorn, [QEMU] QEMU, [STATIC] statics.

## 1. Why S121 / r1 / r2 did not write a file (and what that threatened r3 with)

### 1.1. The size table 0x1136b1ac — a common feature of all finalization failures
Values from the image bytes [STATIC]:

| Build | Code 2 table (0x1136b1b4/c0) | T1 | Quarters | Camera |
|---|---|---|---|---|
| S94/S97/S108 | 3840 | 13/8 → 3446 | 861/430 | 3280 files close [CAM] |
| S114-r1 / S119 | 3840 | 13/8 → 3446 | 861/430 | 3248 files close [CAM] |
| S118 live fix | 3840 (`--stock-size`) | 3446 | — | DSC_0114 3248 closed [CAM] |
| S116 / S118 ROM | 3248 | 3248 | 812/406 | hang [CAM] |
| S121 / r1 | 3200 | 7/4 → 3200 | 800/400 | no ObjectAdded, then A004 [CAM] |
| S121-r2 | 3248 | 7/4 → 3200 | 800/400 | sticks on the camera (according to the user) |
| S121-r3 | 3840 | 7/4 → 3200 | 861/430 | not verified |

Not a single build with a changed table closed a file; all the closing ones kept it stock.
The mechanism (consistent, but not proven byte by byte): a MOV closes only after 4 JPEG thumbnails
(S109, `jpeg_mask 0x19`), and the thumbnail choice goes by the frame width 0xf00 (the S94 note;
`0x100b2f40` compares the width with 0x500/0x780/0xf00, otherwise the FHD branch). The coder width in the working
builds is set only by the 7 S105 stubs + the mode rows 0x106459cc.

### 1.2. The r3 premise ("the deep width contour") is wrong [STATIC]
The deep sites (the hooks 0x10100efa/f24, 0x101e6118/6122, 0x101245da, 0x100ac084, the literal
0x101247ac = 0xcfa440) are **byte-for-byte identical** in S106, S107, S114-r1, S120, r1, r2, r3; without
`PRM1` in RAM they return stock. `b107.build(real=True)` does not touch them. In effect r3 = r1 with
the table 3840 and the quarters 861/430.

### 1.3. The geometry of the final stage: why 7/4 → 3200 is defective by construction
The final stage after the IMP takes the ISP row 5 (3976×2236 with x=12) and scales it **isotropically**
by 3840/3976 = 0.9658, then the coder takes the **left W columns** (a crop, not a rescale):
- S60 (3328): a crop of the same 3840 frame, the scale ×2.01 to 1080p [CAM];
- the t1-3446 run with the coder 3840: the picture ends at column ~3295 [CAM];
- the full IMP0/IMP1 register file 0x0..0x13ff contains neither 3840 nor the scale step [CAM].

Consequences:
- a **square pixel** requires the T1 step = the T2 step = 13/8 → T1 out 3446;
- a **clean right edge** requires W ≤ (3446 − 12) × 0.9658 = 3316;
- r3 (T1 3200, W 3200): the real picture ends at ~3079 → **~121 garbage columns on the right in
  every frame** and a **horizontal squeeze of 7.7 %** (1.812 against 1.682). Even if r3 had written
  a file, it would have been defective.

## 2. The S122 solution
`S122 = S119 + the S120 UV hook` (`tools/build_open_gate_s122.py`).
- The recording path = S114-r1 byte for byte (T1 13/8 3446, T2 4000/13:8/b 492, the quarters 861/430,
  the table 3840, the stubs and the mode rows 3248, pasp disabled) — the only recipe that
  repeatedly closed 3:2 files on the camera.
- The player: 5 edits of the S119 class (`#0x1000 → #0xcb0`) + the hook `0x104f4426`: for the width 3248 the
  UV offset = Y + 0x7e9000 (as the decoder writes for the 4K class), the row step stays 3248.
- Before building, the builder checks the whole recipe (`check_recipe`) and refuses to build if
  any of the camera-proven values differs.

### Checks (all passed)
- [`emulator/test_open_gate_s122.py`](../../../workspace-2026-12-16/emulator/test_open_gate_s122.py) 7/7 [UNI]: an exact rebuild; the diff to S119 = 10 hook bytes; the capture
  path = S114-r1; the stub = S120; the native 0x104f441e..0x104f4432: 3248 → UV +0x7e9000 / the step
  3248, 3840 → +0x7e9000, 1920 → +0x1fe000, 1280 → +0xe1000; FUN_104f232a class 0 for 3248/3840;
  the ring modulo 7; squareness ±0.5 % and a clean edge; pipeline_v9 = S114-r1
  (5600×3728 → 3446×2268, 13/8, b 492, without conflicts).
- `reports/photo-safety-s122.json` [QEMU]: `photo_safe = true`, a boot checkpoint, 0 exceptions.
- `reports/recording-lab-s122.json`: identical to S119 (the start gate passed in 4K30/4K24/1080p30,
  after that an honest `unknown_after_start_gate`, the emulator does not model the recording).
- S122 was NOT verified on the camera (`camera_verified = false`).

## 3. What remains and how to remove it (the next experiments, a camera + USB needed)

1. **The ~28-row ripple (~1 %)** and **the band on the LCD during recording** — both follow from T1 3446 < T2 4000.
   The clean variant — "Path A on the final stage": T1/T2/IMP as in S120 (4000, Nikon 7/5, without
   the ripple and the band), and the 3976 → ~3312 horizontal squeeze is done by the final scaler if its
   destination width follows the code 2 of the table via the calls 0x101271f8 and 0x10122ec0 (the generic builder
   `FUN_10127c8e` can do separate H/V steps). Not verified: it may turn out to be a crop or a letterbox.
   The risk — the same finalization failure as in S121 (the thumbnails by the width 0xf00), therefore only
   the protected calls, not a table edit, and first a live test on S105/S106 (on the S107 line the FEE5 arm blocks REC [CAM]):
   `z50_sequence_capture --rom S105 --from S54 --b 492 --keep-row5 --encoder 3312:2160` **without**
   `--stock-size`. Registration to 1080p: ×1.73 and the full width = a rescale (the path is open);
   ×2.01 with a cut-off right part = a crop (the path is closed).
2. A static narrowing of the IMP rect (0x11369494) to 3426 for both IMPs would remove the band on the LCD; S118
   with the rect 3228 closed the file [CAM], but the frame content was not analyzed then — to be checked over USB.
