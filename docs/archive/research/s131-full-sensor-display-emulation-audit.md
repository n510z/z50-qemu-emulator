# S131: full capture, higher resolution, display, and emulation without a camera

[Русская версия](s131-full-sensor-display-emulation-audit.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\S131-FULL-SENSOR-DISPLAY-EMULATION-AUDIT-RU.md.

Audit date: 10.11.2026. Base: Nikon Z50, working S131. This is a research study and an implementation plan, not new firmware.

## 1. Conclusion for the camera owner

**Removing the band on the display makes sense as a separate display-side patch, keeping the S131 file. The claim "it cannot be done at all, it is bound to glitch" is too categorical.** It has already been proven that the output rectangle on the LCD changes. But the earlier attempt to trim the IMP0 input did indeed break the shared dual-IMP path. It must not be repeated. The next justified route is to crop and stretch the already formed display stream, after the shared record processing.

**Higher resolution is possible as a development direction, but it has not been proven on the camera yet.** There is a relatively close 3840×2160 variant with a non-square pixel and aspect correction; there is a more complex path to a square pixel with retuning of the final scaler. The height 2160 is the tested boundary of the existing configuration, not an established physical limit of the whole EXPEED.

**Exactly 100% must first be defined.** 100% of the photo frame, 100% of the 5600×3728 readout window, and every physical photodiode are different requirements. For the useful photo frame the goal is close; for all 5600 columns the current path cuts off the edges, and simply widening the encoder does not fix that. Full-fledged 5568×3712 video preserving every sample is not confirmed by the current body of work.

**There is no full-fledged video-recording emulator yet.** There is execution of real code, models of individual devices, synthetic RAW, geometry checks, and a display test signal. There is no completed chain "virtual sensor → all real buffers → display and encoder → native muxer → closed file on a virtual SD". It can be built step by step; promising full equivalence to the camera without hardware specifications and additional reference data is not possible.

Recommended order: **LCD S131 → a faithful pixel laboratory → the full 4000 buffer and the final-scaler route → experiments with greater height**. Do not tie the fix of the annoying band to the completion of a months-long, in-scope investigation of the entire SoC; no exact calendar deadline can be given from the current unknowns.

## 2. What was verified in this audit

The tables of contents and the topically relevant documents of [`firewere/docs`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/firewere-docs) and [`emulator/docs`](../../../workspace-2026-12-16/docs/) were surveyed; S120, S121 with late camera results, S125–S131, A2-LV-RUNBOOK, the reconstruction plans, and the AGENTS instructions were read in detail. The builders relevant to the question were checked, as well as the decompiled screen-rectangle functions, the resizer/IMP/H.264 models, the frame transport, LCD scanout, and the tests. This is a thematic audit, not a line-by-line verification of all 47 thousand recovered functions and all archival documents.

Labels: **[CAM-ARCHIVE]** — a saved camera result from the project, not a new experiment; **[STATIC]** — code/bytes; **[CALC]** — calculation; **[HYP]** — a testable hypothesis; **[NEW-CHECK]** — performed in this session.

- [NEW-CHECK] The SHA-256 of `output/open-gate-s131/EG1630W3.BIN` matches the documented S131: `3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7`.
- [NEW-CHECK] Two `test_final_scaler_model` tests passed. They compare the calculation against saved results of native calls rather than running a real recording.
- [NEW-CHECK] Running `test_open_gate_s131` in the available bundled Python stopped at an import: `ModuleNotFoundError: keystone`. The six S131 tests were not re-run. This is a problem of the verification environment, not a discovered firmware defect. The archival "97 tests OK" is not presented here as a fresh run.
- The camera was not connected, firmware and emulator code were not changed, the original builds were not overwritten. No new firmware was built.

The documents differ in age. For example, the README still names S107/S108 as current, some early sections call S120 unverified, while later materials report it working. For S131 the basis is the closing camera section of S131-RU, not the early plan for verifying it.

## 3. What S131 actually delivers

According to [S131-RU.md](../../../workspace-2026-12-16/docs/research/S131-RU.md) (document not included), §8:

| Parameter | Confirmation and limit of the output |
|---|---|
| File 3216×2160, 4K30, 154.9 Mbit/s, 102 frames | [CAM-ARCHIVE] DSC_0161. A short test, not proof of multi-hour stability |
| Vertical banding | 0.03–0.05% versus 3.4–3.6% for S128; the fix really works |
| Pixel squareness | Anchoring to FHD: x 1.67914, y 1.67946; ratio 0.99981 |
| Residual row ripple | About 0.26%, PDAF class; separate from the eliminated 27.94 grid |
| Right edge of the file | The last roughly 25 columns darken by up to −13% |
| Bottom row | Roughly +18%; a few rows at the top about +3% |
| Field of view | About 99.1% of width and 99.96% of height — a calculation of the path, not an independent absolute measurement from this pair of clips |

The archive explains the darkening by the unwritten area getting through the wide filters; comparison with S126 supports this. The exact radius/kernel of all stages was not measured. The estimate "about 45 columns" should not be turned into a universal hardware constant.

The main configuration:

```text
sensor window 5600×3780, y0=2
  → T1: 5/3, 3360 useful columns, cycle S=20
  → T2: 5/3, declared output 4000×2268
  → IMP and pyramid 1000/500
  → crop about 3976×2236 at (12,16)
  → scaling route to 3840×2160
  → encoder keeps the left 3216×2160
```

The latter interpretation of the route is supported by the totality of earlier measurements/native probes, but the full chain of pointers of the specific record-job has not been recovered yet. T1 writes 3360 columns into a wider path: the unwritten tail is a real architectural problem.

## 4. Answer to "photos already stretch to the full screen"

Yes: the ability to scale an image exists. Photo playback works with a finished image and its own set of descriptors. During recording the live stream serves the display, processing, downscaled copies, and the encoder at the same time. Therefore copying the sizes from photo into the shared video input can break another branch. It does not follow that late LCD scaling is impossible.

Two different operations matter:

1. **Destination rectangle** — where to place the image on the LCD. S106 changed `(0,38,720,442)` to `(0,0,720,480)` via `0x101681f4` and the literal `0x10168364`. The source already describes this as a camera result. These four numbers should be interpreted as rectangle bounds according to the ABI, not automatically as x/y/width/height.
2. **Source rectangle** — which part of the finished picture to scale. If the source already contains the right garbage band, changing only the destination will stretch the band too.

The camera owner's permission to stretch the video on the LCD a little considerably simplifies the task: the display geometry may differ from the square pixel of the recorded file. This is **not consent** to an anamorphic file or to losing useful area of the file itself.

### 4.1. What has already been tried and why it must not be repeated

[TZ-S121-RU.md](../docs/TZ-S121.md), §8: substituting `IMP0 +0x40c` with a narrower input produced `IMP1 window=0`, `afe0=0`, no file, and a hang. Without the substitution the dual-IMP worked, although that build still had a different finalization failure.

Additional negative experiments in S125, §4.4: S123 with rect 3426 and S124 with rect 3424 produced slideshow/USB disconnects. This reinforces the ban on simply trimming the shared IMP input; it is not a test of the late LCD ROI.

Consequently:

- the early terms-of-reference claim "IMP0 — display only, IMP1 — record only, they can be trimmed independently" is insufficient; later experience shows coupling;
- one cannot simply replace 3980 with 3340 in `0x10111910` and declare a safe LCD fix;
- the failure of one MMIO substitution does not prove that changing the source after the streams split will fail.

### 4.2. Where to look for an architecturally safe display path

Concrete starting points [STATIC]:

| Point | What is known | What must be proven |
|---|---|---|
| `0x101681f4`, the literal `0x10168364`, `build_open_gate_s106.py::rect_stub` | Formation of the display rectangle; a full LCD was already achieved | The actual inputs/outputs of S131 during preview and record, and whether another call clears the setting |
| `0x10241706` | Marked in the LCD model as a writer of format, sizes and source/crop | The ABI from selected S131 bytes, a live LCD instance, the value of each field |
| `0x10242186` | Writer of output crop/scaling, registers relative to the display instance `+0x1600…+0x1618` | The supported upscale factor, video/overlay separation, availability during record |
| `0x1024246a` | Additional transformation geometry, `+0x14b0…` | Whether the needed mode uses it; do not assume every field is a universal scaler |
| display base `0x20140000`, instance step `0x4000` | In QEMU the LCD is read from the instance `+0x4000` | Confirm the choice on S131, do not copy the address blindly from the model |

These are candidate addresses and model code, **not a ready list of safe MMIO writes on the camera**. Names carried over from Z30/Z7 require verification on the Z50.

### 4.3. A concrete LCD patch plan on top of S131

1. Trace the source/destination writers from `screen_rects_calc` to the LCD, separately for preview, record, playback, and HDMI/EVF. Recover the caller, the stream identifier, the format, the Y/UV bases, the stride, and the moment of bank switching.
2. Reproduce the selected functions on S131 in Unicorn with MMIO logging. Take the original arguments from the available logs; honestly mark missing fields as synthetic.
3. Introduce a late **source ROI of the LCD video plane only**. Determine the useful width in the coordinates of the actual display buffer. The ratio `3360/4000=0,84` is only a first estimate; IMP crop, filters, and padding change the exact boundary.
4. Scale this ROI into the original full 720×480 LCD rectangle. For a source of about 605 useful columns in a 720-pixel buffer the upscale factor will be about 1.19. Do not hard-code the specific 605 and 1.19 without measurement. If necessary, exclude a few darkened edge columns on the display only.
5. Keep the real pitches and Y/UV bases. Reducing the visible width does not mean reducing the physical stride. Account for ROI evenness for chroma subsampling and for the actual NV12/NV16 format.
6. Do not scale the GUI overlay: menus, indicators, and focus frames must have consistent coordinates. Check the AF frames separately, otherwise the picture will look nice while the indicator points somewhere else.
7. Limit the hook to live 4K video and the specific LCD stream/descriptor. A single `width==720` check is not enough. Apply it at the frame boundary with native locking/bank refresh, do not race with writes into active registers.
8. If the LCD block cannot do the needed source ROI/scale, the next option is the existing display-job of the final scaler with a separate destination and buffer. It must not replace the record-job. A software 720×480 scaler is a fallback route after evaluating CPU/cache/DMA, not the first choice.

**Acceptance criteria:** the band is gone both before recording and during it; the content does not freeze; the file keeps 3216×2160 and the previous geometry; the no-op variant passes before the experimental one; the operating frequencies of 4K, FHD, photo, and playback have not degraded; menus/AF are correct; a long recording finalizes. Without the camera one can verify the code, the geometry, and the model transport; final compatibility is confirmed by the camera.

"Just covering the band with a black rectangle" is cosmetically possible as a concept, but it does not fulfill the wish for a full-screen picture. Overscan is suitable only if the physical clipping really hides the garbage and does not push an important scene/indicators beyond the edges.

## 5. What 100% of the sensor means

| Goal | Assessment |
|---|---|
| Field of view equal to the 5568×3712 photo | The most meaningful goal; S131 is already close. Requires capturing photo/video of one scene with a stationary camera |
| All useful 5600×3728 samples of the readout window | The current crop/IMP boundaries get in the way. The ROI and boundary handling need rework |
| All 5600×3780 rows/columns of the current extended window | 3780 includes rows beyond the former useful window; this is not automatically additional clean scene |
| One file pixel per sensor sample | A completely different task: more than 20 MP/frame and a new output path; there is currently no evidence of feasibility |

The difference 5550/5568 ≈ 99.68% is a comparison of the **number of columns**, not proof that the boundaries coincide with the photo frame. The absolute position of the useful photo window and the optical/electronic crops must be verified.

With T1=4000 (7/5) and the standard crop 3976, the capture width by the simple model is `3976×1,4=5566,4`, that is 99.4% of 5600. This is close to the photo width, but not 100% of the readout window. A crop start of 12 gives about 16.8 sensor columns of offset before filter phases are taken into account.

The IMP processes an inner rectangle, historically `input−20`. Setting a crop with x=0 and w=4000 does not restore processing of the missing edges. For 100% of the useful area one needs: a margin of valid samples around it, consistent tiles/overlap/ROI, filter boundaries, and a proven phase shift. Mirror padding/edge repetition cure the filter behavior but do not bring back lost real detail.

Acceptance of "100%": an active area and coordinate system fixed in advance; reference marks on all four sides; capture with a full-size photo without camera movement/focus changes; no hidden crop in the file and the player; separately show the share of the field of view and the number of independent samples. This cannot be proven from a wall shot with a shift between the clips.

## 6. Higher resolution: realistic options

### 6.1. The nearest path — fill all 4000 columns

The combination of the standard T1 7/5→4000 with T2 5/3 and the S128/S131 readout is technically justified. It should remove the unwritten tail at the input of the subsequent stages. The pyramid grid in that case requires 1000/500, as established by S126.

An output of 3840×2160 versus 3216×2160 gives **+19.4% of horizontal samples**, not +19.4% of guaranteed optical resolution. The real gain depends on the filters, the optics, Bayer, and the encoding.

The calculated SAR/pasp is about 21:25: horizontal step 7/5, vertical 5/3; ratio 0.84 with a small correction of the final geometry. The displayed width is 3840×21/25=3225.6, so this is approximately 3:2, not strictly 3240×2160. The flag must be checked in specific players; one cannot guarantee that the camera or an editing program will account for it the same way as a PC.

**All the parts worked individually — it does not mean this combination has already been tested.** New model and camera checks are needed. The bright bottom row is not obliged to disappear because of a horizontal fix.

Since the camera owner agreed to stretching of the **display**, this option should be offered as a separate file format, not silently switched in instead of S131.

### 6.2. Square pixel, roughly the same height

Fill T1 with all 4000 and independently compress the horizontal direction with a late scaler-job to roughly 3232×2160. This is a sensible idea from S130, but its ready-made binary is unusable.

What already exists:

- `0x10127c8e` computes separate Q16 x/y steps when `preserve_aspect=0`;
- `0x1012a2d6` builds a job; in the studied context source is associated with `+0x8f8`, dst with `+0x900`, aspect with `+0x914`;
- `reports/s125-research/scaler-native.json` contains native results; `final_scaler_model.py` reproduces part of them;
- at aspect=1 and dst 3248 the earlier native experiment hit an origin overflow along y. Changing only the width is not enough.

Not proven: that the modified descriptor will land precisely in the live record-job, and that the new size is compatible with the layout/pools/encoder. Pointer tracing is required, not another global size-table replacement.

It is especially important to keep the shared table `0x1136b1ac`/duplicate `0x1136b1b8` in the working variant. S125 §4.2 associates it with the mandatory JPEG preview at stop: `0x100b2f40` classifies the width by 1280/1920/3840, and completion via `0x10256f12` depends on a successful job. For the new geometry this consumer will need to be decoupled separately; otherwise working video frames will again end with an unclosed file. In the existing scheme the encoder width is set by the seven S105 stubs and the mode rows, not by the global table.

S130 had three independent defects: a BL out of range, a lost height read, and a split instruction. They must be fixed before discussing a hardware result; they do not refute the scaler's very ability to compute different scales.

Gate for the new implementation: the selected bytes/CRC/SHA; instruction boundaries; far calls via literal+BLX; ABI preservation; native execution of the hook in all branches; the destination source confirmed during record; stride/UV/allocation checks; then the camera. Do not use S130 as a ready base for firmware.

### 6.3. Height above 2160

The S105 failure at 3840×2560 is a real negative experience, but it is not sufficient for the conclusion "silicon forbids more than 2160". There, the surface size, UV offset, allocation, descriptor, tiles, the encoder and its limits could all have been violated at once.

Verified against the official [H.264 Table A-1, ITU-T](https://www.itu.int/rec/dologin_pub.asp?id=T-REC-H.264-202408-I%21%21PDF-E&lang=e&type=items): Level 5.1 allows MaxFS 36,864 macroblocks and MaxMBPS 983,040. Level 5.2 also has MaxFS 36,864. Therefore, simply changing 5.1→5.2 does not make 3840×2560 normative: that is 240×160=38,400 macroblocks. These limits of the standard do not prove the actual capabilities of the Nikon encoder.

Options for evaluation, **not supported camera modes**:

| Size | Pixels relative to S131 | Macroblocks/frame | For 30 fps relative to MaxMBPS 5.1 | Purpose of the experiment |
|---|---:|---:|---|
| 3216×2160 | base, 6,946,560 | 27,135 | 814,050, fits | Working control |
| 3312×2208 | about +5.3% | 28,566 | 856,980, fits | A small step in height, exact 3:2 |
| 3360×2240 | about +8.3% | 29,400 | 882,000, fits | 3:2; new crop/layout already needed |
| 3456×2304 | about +14.6% | 31,104 | 933,120, fits | Height beyond the current 2268 rows of the T2 output |
| 3840×2560 | about +41.5% | 38,400 | 1,152,000, does not fit | A bad first experiment; MaxFS exceeded even at 24 fps |

The table checks only two H.264 limits; DPB, bitrate/CPB, hardware dimensions, bandwidth, and firmware-side limits must be checked separately. Increasing H after the earlier crop 2236 may be simply an upscale, with no new detail. For a genuine increase a new scale before the encoder and a sufficient input raster are required.

Research order:

1. Find the real contract of the record scaler and the encoder input; recover all width/height, pitch, crop, Y/UV offsets, slot sizes and the number of slots.
2. Test a small height increase separately from the sensor/T1. Start with 24p and a geometry for which the original raster is sufficient; this lowers the load but does not fix a wrong layout.
3. Change allocation/descriptor/encoder coherently. The saved UV offset `3840×2160=0x7e9000` cannot be automatically carried over to a different height.
4. Then change T2, downstream 0x2020, the IMP tiles/overlap, and the pyramid for heights above the current one. Check both IMPs, every bank, and all consumers.
5. Check the encoder, SPS, macroblocks, DPB, muxer, AAC timestamps, thumbnail, playback, HDMI, long recording, and stop.

A native lower estimate of one 3840×2160 NV12 surface is 12,441,600 bytes, of 3840×2560 — 14,745,600. That is +18.5% per surface, without padding/service fields/other pools. The actual pool may have a different layout and headroom. The memory consumption of the whole camera cannot be derived from one such figure.

## 7. What the emulator can do now and why a virtual picture is not enough

| Component | State per the sources and reports |
|---|---|
| ARM/Thumb, part of boot, native functions | Execute; an individual native PASS does not mean the whole device works |
| T-Kernel tasks/SD | There are separate successful test stands; their fixtures are not equal to continuous capture |
| Sensor/ch8/TG/RAW | There is synthetic Bayer and window settings; part of timing/packing/CFA remains a hypothesis |
| T1/T2 | There are real tables and functional pixel processing; exact phases/edges and hardware faults are not fully covered |
| IMP0/IMP1 | Geometry and completion checks; `z50_v6_imp_frame` literally writes `pixels_transformed=0` |
| Pyramid | A recovered widths/stride contract exists; end-to-end processing of the actually written and read addresses is needed |
| Final scaler | Coefficient calculation exists; the model explicitly says `no pixels, no job routing` |
| LCD | Reads buffers, blends the overlay; part of the geometry it only stores |
| H.264 | `z50_v6_h264_synthesize_access_unit()` returns 0, no IRQ completion is generated; there is no real encoding |
| Finish | Counters/conditional state model; the CLOSED flag does not mean a MOV exists |
| Full StartLV | In the verified step46-run7 `startlv_completed=false`, `pass=false`; the absence of error5 is not success |

### 7.1. Specific discovered shortcomings

**A. The LCD model does not execute scaling.** In `qemu/nikon-z50-display.c` the access functions store `+0x1600…+0x1618`, but `z50_lcd_present` reads Y/UV as `yp[y*ys+x]`, creates the surface from the source w/h, and does not use those coefficients. Only the specific sizes 1024×682 or preview 720×480 and `stride==width` are accepted. This means a successful guest scale/crop patch may visually change nothing in QEMU; that will be a defect of the model, not proof that the patch is impossible.

**B. A fixed pixel model of a different path.** `qemu/nikon-z50-isp-pixels.h`: input `5568*932` bytes, RGGB cells with hard-coded indices 1390×466, output `w<=1920`, `h<=1280`, `stride<=2048`. This is not the 5600×3780 readout of S131. The product 5568×932 here is a memory block size; it must not be signed off as the sensor resolution. Replacing only the limits will not fix the addressing or the Bayer/filter model.

**C. The unwritten tail is artificially cleared.** `models/nikon-z50-v6-models.h::z50_v6_isp_resizer_run_frame` does `memset(dst,0,out_stride)` on every row, then writes `out_w` pixels. With T1=3360 and a wider stride the real stale tail turns into zeros. For garbage-band testing, the bytes outside the hardware write footprint must be preserved, including the state of each bank between frames.

**D. The current edge check is insufficient.** `final_scaler_model.edge_clean()` checks only that the coordinate falls within the T1 width. With S131 the condition holds although the camera shows darkening. Add separate checks: coordinate-valid, filter-support-valid, and calibrated-edge-confidence. The name `edge_clean` today promises more than the function checks.

**E. The ideal model considers the T1 of S128 and S131 identical.** `test_open_gate_s131.py` specifically checks their bitwise equality on the filter model; the real camera distinguishes them by the bands. The rule S≥12/S≥a+2 is useful as an empirical warning, but inventing an exact RTL fault from two observations is not acceptable. Keep the mathematical model and the domain of hardware validation separately.

**F. The synthetic finish is too easy to call a successful recording.** In `z50_v6_finish_stop`, when there are no stuck frames, four thumbnails, event40 and CLOSED are assigned. This is the logic of a diagnostic model, not the execution of a JPEG job, a muxer, and FAT. Any final report must show `model_closed` separately from `guest_file_closed`.

**G. The StartLV problem is not just waiting.** In the saved step46-run7, together with the idle/wait description, a `Prefetch abort` with PC `0xfffffffc` was recorded. Therefore the first thing to do is recover the first error/incorrect callback and the IRQ context, not simply add repeated completions. The later comment "run8 is going on" does not replace a saved successful result; no such result exists in the verified set.

**H. A specific error of the finish model: T1 is read instead of T2.** The final check found: `models/nikon-z50-v6-models.h::z50_v6_isp_t2_out_width()` (lines 1574–1577 of the current file) returns the upper half of **`0x20069e70`**, despite its name. `z50_v6_isp_frame_status()` compares it with 4000. But e70 is the width of the T1 output; the actual T2 width is taken from **e7c**, as already done correctly in the resizer check of the same file near line 1209.

With the real S131 settings e70 contains `3360<<16|5600`, e7c — `4000<<16`: the current function gets 3360 and does not set bit 6, which makes the finish model consider the frame stuck. This is a statically established error of the condition, not a new end-to-end QEMU run. It explains why the model may reject a working configuration. The `t2_out_w` log in the frame transport also reads e70 and masks the cause with an incorrect label.

**The fix, as the first separate commit:** take the T2 width from e7c; for an unfilled e7c return unknown, or keep an explicitly marked fixture-compatibility path, but do not silently substitute T2 via T1. Test the pairs `(T1,T2)=(3360,4000)`, `(3446,4000)`, `(4000,4000)`, `(3446,3446)` and an uninitialized T2. For the first three, bit 6 agrees with the active contract; for the fourth — rejection by that contract; for the last — unknown. Fix the canonical header, regenerate the overlay, verify the QEMU binary. The fix itself will not create the missing H.264 encoder.

## 8. Specification of virtual signal emulation

Three separately labeled modes are needed so that a useful early laboratory does not pass itself off as a full camera.

### Mode 1: processed YUV → LCD

The shortest path to check the required stretch. Feed a test frame into the real LCD source buffers: a coordinate grid/circle, a frame number, the useful left 84%, and a brightly distinct right tail. Do not change the GUI buffers. Run the real LCD configuration functions from S131 and implement their crop/scale in the scanout.

The code already has `Z50_PREVIEW_PATTERN=1`: animated bars right in the processed preview. It explicitly bypasses the sensor/ISP. It can be used as the basis of a display test, but not as confirmation of Open Gate capture.

Output: PNG/PPM before/after, a log of source/destination/strides, a provenance mask of every pixel, verification of the independent overlay. Success: the LCD has no tail pixels; the circle changes only according to the permitted stretch; frame numbers update; the recording branch is untouched.

### Mode 2: virtual RAW → T1/T2 → IMP/pyramid → scaler → LCD/YUV

The source interface must describe:

```text
width, height, active_rect, optical_black_rects
bit_depth, packing, stride_bytes, CFA_order
sensor_origin, frame_id, timestamp, exposure metadata
source: generator | RAW sequence | replay
```

Do not present an RGB photograph as RAW without an explicit conversion. For geometry, a Bayer generator from coordinate channels is preferable; for a natural scene, RGB→linear space→CFA is a model approximation with the stated black/white levels.

The source is selected by a runtime parameter and works through the guest-configured window/mode. The injection must happen before T1; replacing the already finished LCD does not test capture. Formats and limits are set by the device contract, not by the name of the S131 build.

Requirements for the stream:

- frame-start, line/frame timing in virtual time; a new frame ID on every frame;
- DMA strictly by the programmed addresses, stride, and selected bank;
- read/write footprint and canary areas; unwritten RAM is preserved between frames;
- completion only after the data writing has actually finished;
- IRQ enable/mask/status/ack and re-assertion per the device model;
- the consumer does not receive a frame before the producer; backpressure and stopping with drain;
- correct cache behavior or an explicitly marked coherent approximation;
- do not hard-code into the model an automatic "everything succeeded" for an unknown register.

T1: apply the masks, markers, coefficients, and the two Bayer parity blocks from the firmware writes. T2: a separate physical surface width and a useful write width. IMP: start with checkable geometry/tiles/overlaps, then demosaicing and color; mark unknown noise reduction/correction as approximate. The pyramid must actually be written and read via different producer/consumer descriptors, otherwise the S122/S126 grid will again fail to reproduce.

Final scaler: read the real job descriptors and Q16 words. First a coordinate ramp and the accuracy of addresses/bounds, then the filter. Moving from coefficients-only to pixels requires checking origin, signed arithmetic, clipping, filter support, stride, and the format of each plane.

Output: RAW, T1/T2, YUV before the encoder, LCD, per-stage hashes, a coverage map, a DMA/IRQ log. This is already a useful Open Gate test stand without the encoder, provided the result is marked `pixel_pipeline_only`.

### Mode 3: native firmware → encoder model → native MOV/SD

The interface of the hardware H.264 must be recovered: job submission, input planes/pitch, output ring/length, SPS/PPS, NAL framing, interrupts, stop/drain/error. The model does not have it at present.

For functional execution a host software encoder can be used. It must accept the **actual YUV from guest memory**, place the result into the guest output buffer, and issue completion according to the recovered protocol. The muxer, timestamps, audio, and SD must be handled by the native firmware. If the host wrote an MP4 by itself externally, it verified the picture but not the firmware-side recording.

A host encoder must not be considered a model of the Nikon limits: it may successfully encode a size the hardware block does not accept. Separate results: `software_backend_success`, `nikon_interface_validated`, `hardware_capacity_unknown`. Bit-for-bit matching with Nikon, rate control/heat/real time — this method does not promise those.

Acceptance of the full mode: the file is extracted from the virtual FAT, decoded by an independent decoder, contains a moving scene with changing frame IDs, has correct dimensions/SAR/fps/duration/audio, finalizes correctly on stop; restart and mode switching leave no hung pools. A deliberately wrong stride, a lost IRQ, and a missing frame must produce an error/timeout, not a "successful MOV".

## 9. Emulator work plan with change points

| Stage | Files/direction | Exit criterion |
|---|---|---|
| E0: reproducibility and the T1/T2 error | Python deps, QEMU binary/hash, firmware/hash, models, input fixtures; `z50_v6_isp_t2_out_width` | One manifest reproduces the run; S131 no longer gets a false stuck because e70 is read instead of e7c |
| E1: LCD | `prepare_z50.py`, upstream display template, [`qemu/nikon-z50-display.c`](../../../workspace-2026-12-16/emulator/qemu/nikon-z50-display.c), display tests | Source ROI/destination scale really affect the image, the overlay is independent |
| E2: source and memory | [`models/nikon-z50-frame-device.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-frame-device.h) | External sequence and generator, frame ID, strides/banks; the tail is preserved |
| E3: T1/T2/boundaries | [`models/nikon-z50-v6-models.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-v6-models.h), `test_open_gate_s131.py`, `final_scaler_model.py` | Coordinates and filter support are checked separately; S128 does not get a false hardware-clean |
| E4: IMP/pyramid/scaler | A new pixel model instead of a single completion; `pyramid_contract.py`, job route probes | Wrong strides and crops show up in the real buffers; the recovered job consumes them |
| E5: StartLV/IRQ | `lv_step46_probe.py`, `lv_step46_runner.py`, the queue `0xc2188874`, setter `0x10193966` | Stable boot without abort; natural completion; without manually setting the guest status |
| E6: codec/muxer/SD | H.264 MMIO backend, recording lab, native SD | A closed guest MOV with decodable frames, stop/restart/drain |
| E7: calibration | Archives S70R/S89/S112/S121/S126/S128/S131 | Predictions kept apart from the data used for tuning |

E1–E4 can be advanced without a completed full StartLV via native functional test stands. This speeds up the search for an LCD fix. E5 is necessary for an honest end-to-end camera run; postponing it forever is not possible.

`qemu/` is partially generated: `prepare_z50.py` copies the canonical `models/nikon-z50-v6-models.h`, `models/nikon-z50-frame-device.h`, and imports the display/isp templates from upstream Z30. A fix made only in the generated file will be lost on rebuild. Change the source of generation and verify a clean regeneration with hashes. The compatibility of the carried-over Z30/Z7 blocks remains a hypothesis until verified on the Z50.

Minimal regression set:

1. Stock/FHD/photo and S131: correct modes and geometry.
2. S128 versus S131: the same mathematical transfer, a different degree of hardware confirmation for T1; do not draw invented bands based on the build name alone.
3. S122 versus S126: different pyramid strides; a predicted conflict/artifact without a pre-baked picture.
4. S121 IMP0 crop: the dual-IMP must not be declared healthy on the strength of one successful register write.
5. A frame with a circle, coordinates, a contrast tail, and motion; separately, a flat field, an impulse, a checkerboard, PDAF-like rows.
6. All banks, at least a full rotation of the queues; stale tail, IRQ delays, stop during processing, restart, FHD/4K switching.
7. Wrong height/UV offsets must be detected from the real footprint before declaring encoder success.

In the final JSON, keep `native_execution`, `synthetic_inputs`, `unmodeled_blocks`, `pixel_geometry_pass`, `hardware_quality_unknown`, `guest_exception`, `recording_outcome` separate. One overall green PASS is not enough.

## 10. What can really be done without the camera

One can carry out the reconstruction of the ABI and the calls, implement LCD scaling in the model, build a pixel laboratory with external RAW, run native tests of all hook branches, check buffer bounds and the display, reproduce known defects from saved data, and implement a functional encoder backend after recovering the protocol.

Without new evidence one cannot guarantee the exact secret ISP algorithms, all physical timing/IRQ, the encoder limits, temperature, noise/color/edges, and real long-duration recording of the new geometry. Archival dumps considerably reduce the volume of future camera work, but they do not turn an incomplete model into a measuring instrument of absolute accuracy.

The already saved 24 sensor modes, the S112 calibrations, the MMIO capture, the pool sizes and addresses are especially useful: the early ROADMAP names the NOR dump as the first priority, while the later SESSION-S108-NOW already reports RAM copies and lowers its priority. There is no need to block the whole project again waiting for a full NOR while the needed data is available.

## 11. Ruling on the earlier categorical claims

| Claim | Audit verdict |
|---|---|
| "The display cannot be stretched" | Not proven; a full destination already worked, the late source ROI still requires study |
| "Any trimming will cause glitches" | Too broad; the specific trimming of the IMP0 input produced a confirmed failure |
| "Full-screen photos prove that one identical video patch is enough" | No; the video path has coupled consumers |
| "2160 is the absolute limit of the EXPEED" | Not established; it is the limit of the tested configuration and of individual experiments |
| "100% is achieved by a crop of 4000 from scratch" | Wrong for the current IMP and boundary handling |
| "Everything about S131 is perfect" | Recording and the basic geometry work; the measured edge and LCD defects remain |
| "3840×2160 + pasp has already been proven in the exact S131 combination" | The parts were tested; the specific combination requires verification |
| "The model passed — so the camera will record" | Wrong; the available models do not encode frames and do not close a native MOV end-to-end |
| "Without the camera no further work is possible at all" | Wrong; a significant part of the plan is available now, and the limit of provability must be maintained |

## 12. Key sources for the next assistant

- S131: build, checks, and camera (document not included), especially §8–9.
- S127/S128: geometry and window extension (document not included).
- [S126: pyramid and grid](s126.md).
- S125: model boundaries and the final scaler (document not included).
- [S121: read up to §8, with the IMP0 failure](../docs/TZ-S121.md).
- [S120: display and UV playback](s120-session.md).
- [S130: the original terms of reference](s130-tz.md); the binary errors are analyzed in S131-RU.
- [A2-LV: real results, refinement of the setter address](https://github.com/n510z/z50-firmware-reconstruction/blob/main/docs/a2-lv-runbook.md).
- [Decompiled code navigation](https://github.com/n510z/z50-firmware-reconstruction/blob/main/docs/ai-navigation.md), [reconstruction gaps](https://github.com/n510z/z50-firmware-reconstruction/blob/main/docs/gaps-and-improvement-plan.md).
- Code: [`emulator/models/nikon-z50-v6-models.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-v6-models.h), [`emulator/models/nikon-z50-frame-device.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-frame-device.h), [`emulator/qemu/nikon-z50-display.c`](../../../workspace-2026-12-16/emulator/qemu/nikon-z50-display.c), [`emulator/qemu/nikon-z50-isp-pixels.h`](../../../workspace-2026-12-16/emulator/qemu/nikon-z50-isp-pixels.h), [`emulator/prepare_z50.py`](../../../workspace-2026-12-16/emulator/prepare_z50.py), [`emulator/final_scaler_model.py`](../../../workspace-2026-12-16/emulator/final_scaler_model.py), `tools/build_open_gate_s106.py` — relative to the root `<workspace>\emulator`.
- Artifacts: `reports/s125-research/scaler-native.json`, `reports/s125-research/s125_display_asm.json`, `reports/lv-step46-producer-run7-idle.json`, `reports/s131-camera/`.

**The first practical task:** recover and verify the late source ROI/scale of the LCD video plane on S131, while implementing the corresponding geometry in the emulator scanout. Keep 3216×2160 and do not touch the shared IMP input. After that, decide on a larger file based on a verified record-job, not on the assumption that all three wishes necessarily require the same rework.

## Provenance

- `<workspace>` — the research working space [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository).
