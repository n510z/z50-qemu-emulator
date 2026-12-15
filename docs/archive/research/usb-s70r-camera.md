# S70R on the camera: live reading of the video path over USB (02.11.2026)

[Русская версия](usb-s70r-camera.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\USB-S70R-CAMERA-RU.md.

Firmware: `output/usb-debug-s70r/EG1630UC.BIN`, SHA-256 `1c3f76fbbc65246ccae8aebc7fbdbeaa65b1385f985e51ede5394838c0fc70db`.
Built in a third-party kit (`%USERPROFILE%\Desktop\emulator`, Codex) from S57; in the main project
`tools/build_usb_debug_s70r.py` reproduces it byte for byte from `output/open-gate-s57/EG1630TU.BIN`.
Changes in the body: only three words of the operation table 0x11387ff0/0x11388028/0x1138802c (the wrappers
FEE0/FEE1/FEE2), 920 bytes of code at the end. Read-only; the gate — the setting 0x158e == 1 (video),
re-checked in the FEE0 data phase.

## What is confirmed on the camera

- FEE1 answers `S70R`, gate = 1 in video (D1A6 = 1). The S69 routing error (A004) is fixed.
- FEE2 (4 MMIO words) and FEE0 (RAM up to 32 KB) work in preview and **during recording**; a quick snapshot
  (13 blocks) ~0.2 s, a full one (+ the resizer block of 4 KB, IMP0/IMP1 of 1 KB each, the 0x1450 pools) ~4–5 s. No hangs.
- Recording over USB (D1F0 = 1, 920A/920B) on the S70R: DSC_0010 4K24, DSC_0011 1080p30, DSC_0012 4K30,
  DSC_0013 4K30 (full reads during recording), DSC_0014 1080p30 (full). All with AAC; 4K 3840x2160 SAR 56:65;
  no repeated frames (the minimal inter-frame difference 1.25–1.48 in 4K, 0.25–0.45 in 1080p —
  sensor noise; the scene is static, so the verdict of `analyze_movie_frames.py` is not informative here).
  `reports/s70r-camera/frame-diff.json`, `frames.json`.
- Photos on the S70R were NOT checked in this session (the camera was in video the whole time). The rollback to S57 was not checked.
- D0A0 (the video size) over USB: UINT8 get/set 0..12, the default 5; 0 = 4K30, 2 = 4K24, 7 = 1080p30
  (confirmed by recordings). After the tests it was returned to 2 (4K24). D1F0 = 1 is reset by powering off.

## Live registers (emulator/hardware-inputs/live-usb-s70r.json)

| | 4K preview | 4K record | 1080p preview | 1080p record |
|---|---|---|---|---|
| TG 0x2006123c rows / 0x20061238 | 3728 / 0xbe0038 | 3728 | 1058 / 0x6e0038 | 1058 |
| RAW 0x2006850c | 5600x3728 | 5600x3728 | 5600x1058 | 5600x1058 |
| resizer H 0x20069e70 / e74 | 5600->1400, 0xc0810 (4/1, S=16) | 5600->4000, 0xa080e (7/5, S=14) | ->1400 | 5600->1866, 0xb0812 (3/1, S=18) |
| resizer V out 0x20069ed4, ee8/eec | 794, 4/1 | 2268, 0x11000d/0x1ec0011 (13/8, a 17, b 492) | 794 | 0 (1/1 bypass) |
| out stride 0x20069a08 | 2112 | 6000 | 2112 | 2800 |
| IMP0 0x20380048, tiles (+0xbc, +0xc4/c8/cc, +0xc0) | 1400x794, 2: 768/0/712, 40 | 4000x2268, 6: 736/736/720, 40 | 1400x794, 1: 1400 | 1866x1058, 2: 992/0/954, 40 |
| IMP1 0x203c0000 | off | **= IMP0** | off | off |

The tile rule: W = c4 + c8·(n−2) + cc − 2·c0·(n−1) (n = 1: W = c4). It checks out for all modes and for
S67-diag (928·3 + 902 − 240 = 3446). The tile of 954 in the working 1080p is not a multiple of 16 — the S68 hypothesis "902 is
not a multiple of 16" is weakened. The difference of the failed S67/S68 from stock: IMP1 is not configured, while in stock 4K
recording IMP1 is enabled with the same configuration as IMP0.

The resizer output channel (confirms the address fix in kit v9): stride 0x20069a08
((W·3/2+15)&~15), 4 slots 0x20069a50..0x20069a5c (= a copy in a60..a6c) 0x82800000 + k·0x11a8000,
0x20069a74 the current slot, 0x20069a78 the slot base, 0x20069a7c the write pointer (the live frame progress);
0x20069a3c = 1 in 1080p, 0 in 4K. The old addresses of the main emulator (the slots 0x20069a00, stride 0x20069a10)
were wrong.

The sensor mode records at [0xc18faf48]+0x8d0 match S22 live (13: y186/3174, 15: 1058,
19: 1864x1242, 21: y190/3728). The calibration profile of the kit read wrong offsets (the pointer itself
and blob2+0); fixed in `tools/z50_usb/z50_debug.py` (modes +0x8d0, blob2 + 0xbece0/0xc4540/0xc9da0).

## New quality finding

In 4K (the computed S54 filter 13/8) thin yellow-violet horizontal bands are visible on bright contrasty
edges — both in the LV-JPEG over USB and in the MOV (`reports/s70r-camera/DSC_0012-frame100-crop.png`).
In 1080p there are none. The probable cause — the Bayer phase/the coefficients of the computed vertical filter.
A hypothesis, not verified.

## Tools

- `tools/z50_usb/z50_debug.py identify|capture --profile quick|full|calibration` (from the kit, fixed).
- `tools/z50_usb/z50_record_capture.py --label X [--size N] --at 1 3 5 8 --app-mode [--full-preview]
  [--full-record]` — one WPD session: a preview snapshot, a recording, snapshots during the recording + LV JPEG, stop,
  a snapshot after. `compare_record_capture.py` — a table of the differing words.
- `tools/z50_usb/z50_fetch_object.py <handle>...` — downloading a MOV via GetPartialObject.

## What is next

1. Debug the failing 4K builds live: S70R + the S67/S68 edits (the width 3446) and reads of IMP0/IMP1,
   the resizer, the FEE2 output channel at the moment of the failure, if the PTP task stays alive. This replaces
   the blind firmware flashes of diag loggers.
2. Find where the firmware decides to configure IMP1 in 4K recording (the writers 0x10110c30/0x1011093a/0x10110dea).
3. The 13/8 bands: compare the coefficients of the computed filter with the Nikon kernel-center rule (~68).
