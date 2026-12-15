# Session S120 (08.11.2026): eliminating the right glitch band on the LCD, the P2 grid and the purple cap of P4

[Русская версия](s120-session.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\S120-SESSION-RU.md.

Tags (the tags of the original are given in Latin form): [USR] — confirmed by the user on the camera; [CAM] — recorded by us via USB (camera data); [STATIC] — static analysis of the code; [UNI] — execution of the firmware code in Unicorn; [QEMU] — observation in QEMU.
## 1. The context and the user's hardware report on `S119`

After the `S119` firmware (`output/open-gate-s119/EG1630VQ.BIN`, `7da099df…`) the user confirmed on the camera `[USR]` + we recorded via USB `[CAM]` (`reports/usb-captures/s119-live/s119_live_report.json`):
1. **The `S115–S118` hang is fully eliminated:** 4K Open Gate recording starts, writes and closes the file cleanly (`start_rec = 0x2001`, `stop_rec = 0x2001`).
2. Three visual defects remained, which had to be cleaned out 100%:
   - **Defect 1 (the screen during recording):** during 4K Open Gate recording the frame does not stretch over the whole 3:2 screen, but is compressed into the left ~86% with a vertical pink-white glitch band on the right (~14%; `lv_recording.jpg`: `x = 0..548` frame, `x = 549..639` band).
   - **Defect 2 (the `P2` grid / gray bands in video):** the recorded file retains barely noticeable horizontal gray bands (`~28 px`) and a fine grid.
   - **Defect 3 (`P4` playback on the camera):** the playback stopped flickering and crashing, but in the upper part of the frame during playback of `3248×2160` purple, green and orange color blotches remain.

Additionally, open-source reconnaissance was performed on the ASIC architecture of Socionext Milbeaut (`M10V` / Nikon `EXPEED 6`: the path `B2R → IIP/T1/T2 → dual-pipe IMP → H.264 codec`), on the projects `NikonFirmwarePatch`, `fpSup`, `fujihack`, and on Jim Kasson's analysis of the 12-row PDAF row architecture of the Sony/Nikon Z sensors (`Z50`/`Z6`/`Z7`). All three observed effects matched the Milbeaut/EXPEED 6 hardware invariants and our live register dumps completely.

---

## 2. The root causes (the evidence `[CAM]`, `[UNI]`, `[STATIC]`)

### 2.1. The right glitch band and the absence of 3:2 stretching during recording — `[CAM]`
In `reports/usb-captures/s119-live/s119_live_report.json` (lines 610–681), during recording on `S119`, the live registers were read:
- `0x20069e70 = 0x0d7615e0` (`T1 out = 3446`, `in = 5600`), `0x20069e7c = 0x0fa00000` (`T2 out = 4000`). In the Bayer buffer (`0x839a8000`, `stride = 6000`) the columns `0..3445` contain the frame compressed horizontally `5600 → 3446`, while the columns `3446..3999` (`554` px = `13.85%`) are not overwritten and contain uninitialized garbage.
- At the same time `0x20202048 = 0xfa0` (`unit 0x2020 = 4000`, the write `0x11304f00` via `FUN_100bb0cc`) and both `IMP0/IMP1` (`0x2038040c = 0x203c040c = 0x0f8c000a`, the window `w = 3980` from `x = 10` → the preview pool `0x24` `0x88a4a400`) scale **all `4000` columns** into the screen path (`3446 / 4000 = 86.15%` of the useful frame on the left + `13.85%` of the pink-white band on the right). `T2` or `IMP/unit` cannot be narrowed to `3446` without violating the `T2 == 4000` contract (bit 6 of `0x20068210`) or recomputing the 6-tile grid of the two `IMP`s.
- Besides, in `S114-r1`/`S119` the `rect_stub` from `S106` (`(0, 38, 720, 442) → (0, 0, 720, 480)`) and the preview filter `9/2` from `S107` (`0x1136df0c`) were absent.

### 2.2. The gray bands `~28 px` and the `P2` comb — `[CAM]`
A comparison of 7 measurement protocols on a flat white wall from `E:\new\reports\` (read strictly in place, without copying the files onto `C:`):
- `filter-sweep.log` (lines 1–3) and `grid-encoder.log`: at `T1 = 3446` (`13/8`) a peak of **`period = 27.87..28.0 px`** with an amplitude of **`0.70..0.98` (up to `1.55` DN over the brightness levels)** is steadily present — this is exactly the wide horizontal gray bands on the light wall (`reports/usb-captures/s116-6e-frame0.png`), plus a vertical beat of `3248 / (3446 - 3248) = 16.4 px` (`S115`).
- `filter-sweep.log` line 4 (`t1-75`: the stock `T1 = 4000` `7/5` + `T2 = 4000` `13/8` + `3840×2160`): **the `27.87 px` peak disappears completely**; only the subpixel/sub-noise 12-row residual of the sensor PDAF rows remains (`7.14 px` = `0.416` DN, `8.27 px` = `0.375` DN at the window start `y0 = 26`).

### 2.3. The purple-green-orange upper third of the frame in playback (`P4`) — `[STATIC]` + `[UNI]`
In `FUN_1051889e` → `FUN_104ed6f2` (`0x104ed6f2`), for the 4K class `0`, the H.264 decoder always places the `UV` plane (NV12) at the offset **`[0x240704d4] = 0x7e9000`** (`3840 × 2160 = 8,294,400` bytes after `Y_base`).
However, the common output body to LCD/HDMI (`FUN_104f4478` / `FUN_104f447c` → `0x104f4352`) at the addresses `0x104f4426..0x104f442f` executed:
```asm
0x104f4426: ldr r2, [sp, #0x28]       ; width (3248)
0x104f4428: ldr r1, [sp, #0x20]       ; Y_base
0x104f442a: mla r0, r2, r0, r1        ; Y_base + 3248 * 2160 = Y_base + 0x6b0d00
0x104f442e: str r0, [sp, #0x24]       ; UV_base!
```
For the `3248×2160` clips the `UV_base` address turned out to be **`0x7e9000 - 0x6b0d00 = 0x138300` bytes (`1,278,720` bytes = `787.4` rows of the frame = the upper `36.5%` of the height + a phase shift of `2256` bytes)** earlier than the real `UV` plane! Therefore the upper `36.5%` of the screen were colored with the brightness bytes `Y` and of the uninitialized gap `0x6b0d00..0x7e8fff` (purple `UV ≈ 0`, green and orange).

---

## 3. The architecture and verification of the `S120` build (`EG1630VR.BIN`)

The build [`tools/build_open_gate_s120.py`](https://github.com/n510z/z50-open-gate/blob/main/tools/sessions/build_open_gate_s120.py) is built deterministically on top of the saved `S107` (`output/open-gate-s107/EG1630VF.BIN`):
1. **Capture, screen and recording (the `S107` legacy):**
   - Sensor: mode 21 (`5600×3728`, a full 3:2 height readout without row skipping), the window start `y0 = 26` (`S97`/`S102`).
   - Path: `T1 = 4000` (`7/5`) → `T2 = 4000` (`13/8`, `a = 17`, `b = 492`, ISP bit 6 stable `[CAM]`) → `IMP0/IMP1 = 4000` (`rect = 3980`, `unit 0x2020 = 4000`) → H.264 `3840×2160` + the `pasp` atom `56:65` (`S57`, the display `3308×2160` = 3:2).
   - The camera screen: the `S106` hook (`(0, 38, 720, 442) → (0, 0, 720, 480)`) + a flat 9-tap filter `9/2` in the `T2` preview (`0x1136df0c`) — a full 3:2 screen `720×480` both in preview and in recording, without the right garbage band.
2. **In-camera playback `P4` (the new `3840×2160` + the old `3248×2160` clips):**
   - The new `3840×2160` clips go through the 100% stock 4K path of the decoder (`UV = Y + 0x7e9000`).
   - 5 Thumb-2 instructions of `S119` (`0x104f165e`, `0x104f20d8`, `0x104f232a`, `0x104f252e`, `0x104f29b0`: `#0x1000 → #0xcb0`) + the 10-byte hook `0x104f4426` → `uv_offset_stub` (`0x11e15d00`), which substitutes `3840` into the `mla` of the `UV` offsets when `width == 3248` while keeping `[sp, #0x28] = 3248`, fully fix the playback of the old `3248×2160` clips too.

### The results of the pre-flash gates `[UNI]` / `[QEMU]`
- **File:** `output/open-gate-s120/EG1630VR.BIN`, `31,416,306` bytes, SHA-256 `2529d1c95efd71381d111bd548c15dfa2d00dfa08d21b05af51606325d4d07f2`, CRC-16 `0`.
- [`emulator/test_open_gate_s120.py`](../../../tools/lab/test_open_gate_s120.py): **6/6 pass** (a native run of `0x104f441e..0x104f4432` in Unicorn for `3248×2160`, `3840×2160`, `1920×1080`, `1280×720`; `FUN_104f232a` and `FUN_104f20d2`; the `pasp` getter `0x102ce68e`; the `rect_stub` `720×480` and the `9/2` write; `pipeline_v9`).
- `reports/pipeline-v9-s120.json`: `4k_record → no_stall_in_executed_stages`, `isp_failure = 0`, `producer_size = [4000, 2268]`, `contracts = []`.
- `reports/recording-lab-s120.json` and `reports/photo-safety-s120.json`: see the gate reports.
- The hardware status of `S120`: waiting for a check by the user with the buttons on the camera (`camera_verified = false`).
