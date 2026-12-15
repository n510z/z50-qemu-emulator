# The real video resolution and the open gate plan

[Русская версия](OPEN-GATE-REAL-RESOLUTION.ru.md)

> Archival document. Original: emulator working directory, 2026-11-01.

2026-11-01. The user's files from `E:/DCIM/100NZ_50` were checked.
`reports/s57-coded-geometry.json` holds the SHA-256 of the MOVs, the sizes from SPS, avc1 and pasp.

| File | H.264 after SPS crop | MOV pasp |
|---|---|---|
| DSC_0074.MOV | 1920 × 1080 | missing |
| DSC_0075.MOV | 3840 × 2160 | 56:65 |
| DSC_0076.MOV | 3840 × 2160 | 56:65 |

S57 fixes the aspect ratio display but does not change the number of encoded rows.
For the result the owner stated this is not enough. Even the absence of pasp
and a correct SPS size do not prove full sensor coverage or real detail:
a field-of-view check and the absence of upscaling of an already downscaled picture are needed.

## New confirmation from the Z50 code

The stand `encoder_geometry_lab.py` executes the constructor `0x102aa8b2` and the serializer
`0x102aac10` from the selected EG. Only the lookup/allocator are substituted; the peripherals are RAM.
The function `0x102bed04` takes the base `0x24070000` from the ROM literal `0x102bee28`.
Thus the membership of this address in the H.264 path is now confirmed by the
Z50 code. This does **not** authorize reading the whole block on the camera: the read properties of individual
registers and the side effects are not established yet. S56 remains unusable as a diagnostic.

Increasing the constructor's input height 2160 → 2560 at width 3840 and the same
synthetic fps code changes exactly two of the 89 records:

| Address | 2160 rows | 2560 rows |
|---|---|---|
| 0x24070e04 | 2160 | 2560 |
| 0x24070c80 | 32400 | 38400 |

The second value agrees with the number of 16 × 16 blocks. The native table for the selected
level 51 returns 983040 macroblocks/s. For 3840 × 2560 that is 25.6 fps;
at 29.97 it is about 1.151 million blocks/s. This is a limit of the selected level,
not measured silicon performance. Therefore 23.98p is a better-founded
first research target than a promise of 30p. Such a mode has not been checked on the camera.

## What data S58-r1 provides

A snapshot of the capture state of 0x2a20 bytes and of the 0x1b descriptor; the pool table; the sensor
contexts; the resource and bank tables; the recorder state; the AVC parameter object
of 0x1a0 bytes at the pointer `*(0xc180a7e8)`; the loaded resource 0x3b at its actual
length. The AVC pointer is confirmed by the calling code `0x10293664..0x102936a6`.
An address-range check does not prove the object is still alive: in the analysis take into account
the P/R branch and the recording state. The data is not an atomic snapshot of the whole camera.

In QEMU the resource 0x3b currently has length 1474560 and consists of zeros. This reproduces
the absence of hardware data; invented calibrations are not substituted. A camera dump
is needed for the next step. Taking photos to obtain it is not required.

After receiving the files: check the non-zero resource and the bank version; compare P/R
and FHD/4K parameters, descriptors and allocation sizes; connect the ISP crop/resize with
the encoder input `0x101271c4` and the AVC parameters. Then change coherently the input
buffers, the stride/allocation sizes, the ISP bounds, the encoder parameters, the SPS and the MOV.
A single height patch or a pasp change does not provide this. First check a short
23.98p recording, correct closing, decoding of all frames, fields of view and detail.
There is no ready firmware with a confirmed 100% open gate yet.

## Camera, 2026-11-01 evening: S57 and S58-r1

**S57 (EG1630TU, 98505d84…) works on the camera** (`%USERPROFILE%/Desktop/test/t1`,
`reports/s57-camera/`): DSC_0074 1080p 108/108, DSC_0075 4K24 147/147,
DSC_0076 4K30 159/159 live frames, pasp 56:65 in 4K, absent in 1080p. Camera owner:
"it all looks fine", but the real resolution and 100 % are needed.

**S58-r1 (EG1630TV, ecfe5fc0…) recorded all the logs** (`reports/s58-camera/`):
W58R1 (FHD) and W58R2 (4K24, 4K30), 1495736 bytes each, footer in place. No P files:
the record branch ([state+4]==0) still fires at recording stop (as in S28).
The resource 0x3b on the camera is NOT zero: 1474560 bytes at `0xc9700000`, SHA-256
`9d5146d8…`, identical in all modes (1041590 zeros, 81569 bytes of 0xff).
The AVC parameter pointer `*(0xc180a7e8)` at the snapshot moment = 0: the object is already
freed, the encoder parameters were NOT obtained. Sensor request `[0xc18fae0c]`: 5 (4K), 6 (FHD);
recorder_config +0: 1 FHD / 2 4K, +1: 2 FHD60, 6 4K24, 4 4K30. Descriptor 0x1b: 4K
3980×2240 stride 3984, FHD 1862×1050 stride 1920. In the S58-r1 clips new frames arrive
once every 12/15 frames, exactly at the GOP period. Most likely the scene was static,
not that the path stalled. This needs to be clarified with the owner.

## Where 3840×2160 is set (statically, S54, base 0x10020000)

| Address | What | In S60 |
|---|---|---|
| 0x101230e4 | ISP: at [r5+0x170]==2 and [r5+0x88] desc+0x44/+0x46 = 3840×2160, desc+0x40 = 1 | 3328 |
| 0x100abdca | state[0x491]==2 and desc+0x40: desc+0x1e/+0x20 = +0x44/+0x46, +0x22/+0x24 = 3840/2160, +0x26 = 0x80; a copy on the stack with stride +0x1a/+0x1c | 3328 |
| 0x100b0188, 0x100b16a0 | state[0]==1 && [0x491]==2: copies of the 0x68-byte buffer descriptor, +0x1a/+0x1c/+0x1e/+0x22 = 3840 | 3328 |
| 0x10293602 | call of the H.264 constructor: size code 0 → 3840×2160 (0x0f00 in lr, 0x870 in r3) | 3328 |
| 0x10297662 / 0x1029768a | recording service, size 2 → +0xa0 = 3840 / +0xa2 = 2160 | 3328 / — |
| 0x102977b0 | recording service, size 2 → +0xb2/+0xb4 (after the 160×120 sketch) | 3328 |
| 0x106459cc rows 0–5 | video mode table (28 bytes: w,h,ts,dur,0,(1,GOP),max,avg) | 3328 |
| 0x1036b…e…, 0x1038dabc | HDMI modes (codes 0x21/0x22/0x3f/0x42–0x44, 576/720/1080/2160) | do not touch |
| 0x1036d64a, 0x1036dbba | bounds checks ≤3840 / ≤2160 | not needed |
| 0x10546418 | 640×424…3840×2160, interface or transfer | do not touch |
| 0x1063a766, 0x1065e300, 0x1136b1b4/c0, 0x11dc1c3e | tables, role unknown (0x11dc1c3e: 3840, 2160, 2304, stride 3984) | untouched |

The ISP registers from S39/S41-diag: 0x2006b180/b184 = 0xf00 (stride 3840, DMA channel),
0x2006b1c8/cc = 0xf90 (stride 3984 of the 0x1b buffer). There is no 2160 in the captured ranges.
So the final scaler is most likely outside the already captured blocks.
The width in the encoder: `0x24070e00` = 0x8000 | width (0x8F00 → 0x8D00).

## S59 and S60

`tools/build_open_gate_s59.py --variant probe|full`, test [`emulator/test_open_gate_s59.py`](../../../workspace-2026-12-16/emulator/test_open_gate_s59.py).
W = 3328 (26 × 128, 208 MB), aspect 1.541 against the S54 field of view 1.532.
S59 (EG1630TW) changes only the ISP output width and leaves the stride 3840 and the encoder.
S60 (EG1630TX) changes the whole chain without pasp. Instructions:
`output/open-gate-s60/INSTALL-RU.md` (document not included). Not checked on the camera.

## 100 % of the height: the limitation

2236 × 13/8 = 3633 of the 3712 photo rows are visible (97.9 %): the resizer outputs 2268
rows, the ISP crops to 2236. With an output of 2268 and no more than 5 phases the maximum step
is 13/8. 7 phases broke the path (S53), the output 2236 broke the other consumers (S52).
For 3712 rows the ISP needs an input of ≥ 2284 rows, that is a larger 0x1b buffer:
slot 0x1105800 = 3984 × 2240 × 2. The pool, the ISP crop tables and the T2 output must be changed
coherently. That is a separate next step after S60. Then the width at 2160
becomes 3240 (3:2).

## Camera S59/S60, 2026-11-01 (the "Effects" mode)

Both tests were shot in the effects mode: posterization, black outlines, "slideshow" frequency.
The P-frames match byte for byte, in 1080p too. Apparently the S58-r1 clips were shot the same way.
Therefore the liveness and detail of these clips do not characterize the firmware.
S59: 4K remained 3840×2160 at full width, no stripe on the right. S60: the 3328×2160 frame
was encoded and plays, but aligning it with the S59 frame gives a scale of 1.01 × 1.00
(correlation 0.95). So it is a crop of the same 3840 picture, not a new scaling.
The encoder width works, while the ISP output is not set by these fields (in the effects mode).
Before drawing conclusions, repeat S59/S60 in P/A/S/M or AUTO.
