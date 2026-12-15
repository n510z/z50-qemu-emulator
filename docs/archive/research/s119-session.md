# The S119 session (2026-11-08): opening up the S118 hang on the camera, an emulator fix and repairing the P4 playback

[Русская версия](s119-session.ru.md)

> Archival document. Original: [`Z:\proshivka\emulator\docs\research\S119-SESSION-RU.md`](../../../workspace-2026-12-16/docs/research/S119-SESSION-RU.md), 2019-01-09.

Tags (the tags of the original are given in Latin form): [CAM] — recorded on the camera / via USB; [STATIC] — static analysis of the code; [UNI] — execution of the firmware code in Unicorn; [QEMU] — observation/run in QEMU.
## 1. The hardware diagnostics of S118 and the live proof of the cause `[CAM]`

1. **The byte-by-byte diff of `S114-r1` (`EG1630VL.BIN`, `c115d7f6…`) against `S118` (`EG1630VP.BIN`, `25bf3d17…`):**
   - the `P4J1` ring log (`0xd0800000`, the hooks `0x10115578`, `0x10111050`, `0x101244aa`, `+308` bytes);
   - the narrow `3248` plan across the whole path: `T1 +0x170/+0x172 = 3248/5278`, **`T2 +0x1a = 3248` (`b = 826`)**, the central size table `0x1136b1b4 / 0x1136b1c0 = 3248×2160`, the stub `0x11e147c2/c6 = 4880/3248`, `frame_literal = 0xa8e1c0`, `ISP row 5 (-198)`, `quarter = 812/406`, `IMP rect = 3228`, `unit 0x2020 = 3248`.
2. **The refutation of the false-positive conclusion of S116 (`[CAM]`):**
   - the check of the `mvhd` timestamps and the MTP handles in `reports/usb-captures/`: `s116-armed-3s-head.bin` (`handle 0x5919006e`, `2019-01-09 19:08:58`, `1.90s`) is older than `s114r1-clip-head.bin` (`2019-01-09 19:11:21`, `11.71s`) — it is an old clip of `S114-r1` (`T2 = 4000`) that lay on the memory card. Not a single build with `T2 +0x1a = 3248` (`S115–S118`) ever finalized a MOV on the camera.
3. **The live proof on a standing `S118` (`reports/usb-captures/s118-standing/standing.json`, `reports/usb-captures/s118-live-fix-testA/report.json`) `[CAM]`:**
   - when, via `FEE5` (`PRM1`, `flags = 0xEF`), the parameters `T2 +0x1a = 4000 (b = 492)`, `buffer = 4000/6000`, `unit = 4000`, `size = 3840×2160` and `T1 = 3446/5600` were returned directly on top of the standing `S118`:
     - `StartMovieRecord (0x920a) -> 0x2001`, the registers `0x20069e70..7c = [0x0d7615e0, 0x000a080d, 0x0e900000, 0x0fa00000]`;
     - `EndMovieRecord (0x920b) -> 0x2001`;
     - the events `0x4002 ObjectAdded (0x59190072 = DSC_0114.MOV, 56,532,767 B, 3248×2160 29.97p, 63 frames)` and `0xc108 MovieRecordComplete` arrive, `D0A4 = 0`, `mrap = 0` — **the hang disappeared completely**.
   - the purple preview screen after the end of the test is explained by two things confirmed by `hit_imp_rect = 0` in `report.json`: in `S105..S118` there is no runtime hook at `0x11369494` (`imp_rect` remained `3228` from the `S118` ROM), and the `PRM1` left in RAM after `EndLiveView` was substituting the buffers of the 1400-wide preview with 4000-wide values until the normal power-off/power-on of the camera with the power toggle.

## 2. The true cause of the in-camera playback bug of 4K Open Gate (`P4`) `[STATIC]` + `[UNI]`

- The `0x0E900000` observed earlier in `0x20069d04..efc` outside LV belong to the unpowered capture domain (`0x20068504..1c = 0x2606`), and not to the video player.
- The real video player lives in `0x104f..0x1051` (`_DAT_c1f6a89c` = the clip width, `_DAT_c1f6a8a0` = the height). The functions `FUN_104f4478` / `FUN_104f447c` already compute the chroma address dynamically (`UV = Y + width * align16(height) = Y + 3248 * 2160`) and pass `3248×2160` to the screen resizer `FUN_1046437a`.
- The playback error (flicker + a green-purple glitch) is caused by five hard checks of `width == 0x1000 || width == 0xf00` (`4096`, the unused DCI 4K of the Z6/Z7, or `3840` UHD 4K):
  1. `0x104f165e` (`FUN_104f1600`): `movw sb, #0x1000` → `#0xcb0` (`7` slots of the pool `0xb` instead of `12`, excluding 5 `NULL` slots).
  2. `0x104f20d8` (`FUN_104f20d2`): `cmp.w r1, #0x1000` → `#0xcb0` (the ring modulo `7` instead of `12`).
  3. `0x104f232a` (`FUN_104f232a`): `cmp.w r0, #0x1000` → `#0xcb0` (the return of class `0` = 4K for `FUN_1051889e`: luma `0x7e9000`, the slot step `0xbdd800 = 12.44 MB` instead of `0x2fd000 = 3.13 MB`).
  4. `0x104f252e` (`FUN_104f236e`) and `0x104f29b0` (`FUN_104f2862`): `cmp.w r0/r1, #0x1000` → `#0xcb0` (the output mode `1` instead of `3`).

## 3. The fixes of the emulator and of the contract checks

1. [`emulator/pipeline_v9.py`](../../../workspace-2026-12-16/emulator/pipeline_v9.py):
   - fixed the overwrite `hazards = raster_contracts(...)` → `hazards += ...`, which was erasing `imp_coupling_hazards`;
   - the consumer contracts `0x1b` / `resizer_dma` are bound to `stage_producer` (`0x20069e7c >> 16` = the `T2` output);
   - added the hardware-proven contract `isp_bit6_lost_finalize_hang` (`mode == '4k_record'` and `stage_producer[0] != 4000` → `stall_risk`).
2. [`emulator/models/nikon-z50-v6-models.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-v6-models.h):
   - `T4b` (`z50_v6_isp_b_verdict`) checks the pair `(t2_out_w, filter_b)` (`0x20069e7c >> 16`, `0x20069eec >> 16`), so the working split-stage builds (`S94`, `S108`, `S114-r1`, `S119`: `T1=3446, T2=4000, b=492`) pass with `isp_failure = 0`, while the narrow `S66..S68, S77` (`T2=3446, b=492`) still give `isp_failure = 5`;
   - the annotation `(3248, 826)` was refined against the real dump `20261108-072827-s117-4k30-hang` (`2268` rows pass the resizer, but the finalization hangs because of `T2 != 4000`).
3. `tools/check_bake_coverage.py`: brought to the hardware-valid split-stage contract (`T2=4000, b=492, size=3840×2160, rect=3980, unit=4000, T1=3446/5600, mode_rows=width`, `--playback`).

## 4. The S119 build (`output/open-gate-s119/EG1630VQ.BIN`)

- Base: `S114-r1` (`EG1630VL.BIN`, `c115d7f6…`), `31,416,274` bytes.
- SHA-256 of `EG1630VQ.BIN`: `7da099dfe74cce8334ae72b651890599074b187e58343ce0017c3f987f684dec`.
- Changes: only 5 four-byte instructions of the video player `0x104f` (`20` bytes); the capture/resizer/IMP/encoder/photo are identical to `S114-r1`.

## 5. The pre-flash gates `[QEMU]` / `[UNI]` / `[STATIC]`

- QEMU rebuilt (`emulator/.build/build/qemu-system-arm.exe`, SHA-256 `3cf3878b8d375781aa77b86367c722365abcb7738af13f3b963558fc73075ff0`, the witness `emulator/.build/build/z50-build.json`).
- `reports/capture-mmio-s13-s119.json`: the `S13` reference = `1003` records, `0` polls, `emulation_error = null`.
- `reports/photo-safety-s119.json`: `photo_safe = true`, `boot_checkpoint_reached = true`, `undeclared = []`, `photo_columns_touched = []`, `appended_bytes = 0`.
- `reports/recording-lab-s119.json`: `unknown_after_start_gate = 20`, `rejected = 0`, `emulation_error = 0`.
- `reports/pipeline-v9-s119.json`: `S119` (`EG1630VQ.BIN`) = `no_stall_in_executed_stages`, whereas `S117` (`EG1630VO.BIN`) and `S118` (`EG1630VP.BIN`) are caught as `stall_risk` (`isp_bit6_lost_finalize_hang`).
- `tools/check_bake_coverage.py --firmware output/open-gate-s119/EG1630VQ.BIN --width 3248 --playback`: `21/21` families baked without discrepancies.
- [`emulator/test_open_gate_s119.py`](../../../workspace-2026-12-16/emulator/test_open_gate_s119.py) + `test_pipeline_v9.py` + `test_open_gate_v10.py`: `48/48` target tests green; the full run `reports/tests-s119.json`: `614/615` passed (`0` failures, `0` skips; the only error is the historical `output/diag-s20/EG1630SM.BIN` missing from disk, as in `reports/tests-s118.json`).
- The hardware verification status of `S119`: **waiting for the firmware and the check by the user on the camera** (button recording of 4K30/4K24/1080p, photos, the in-camera playback `P4`).
