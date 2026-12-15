# S132: the actual state of the implementation

[Русская версия](s132-implementation-status.ru.md)

> Archival document. Original: [`Z:\proshivka\emulator\docs\research\S132-IMPLEMENTATION-STATUS-RU.md`](../../../workspace-2026-12-16/docs/research/S132-IMPLEMENTATION-STATUS-RU.md), 2026-11-11.


**Update 2026-11-11:** the intermediate course of the research is preserved
below. Later S132 was built and checked by the user: file writing works,
but the LCD stutters and viewing is black. S132 did not pass the camera
check. The current measurements and the fix — [S133-RU.md](s133.md).

Date: 2026-11-10. **New firmware for installation has not been built yet.**
S131 remains the working base. This document is not a confirmation that the
required modes are ready.

## Goal

Simultaneous presence of regular 4K 16:9, Open Gate with real dimensions of
about 3:2 and a square pixel, FHD; three bitrate levels; the 125-minute
limit; working viewing; no stripe on the right of the screen during
recording. An anamorphic file with `pasp` was excluded by the user.
Increasing the resolution is secondary.

## Check of the connected camera

The original local EG: `output/open-gate-s131/EG1630W3.BIN`, SHA-256
`3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7`.

The seven selected ROM ranges matched S131. This is **not a full hash of
the installed firmware**. The PTP V2.60 version string and the S70R magic
do not by themselves prove the S131 number.

Preview, two recording points and the state after stopping were captured:
`reports/s132/baseline-preview`, `reports/s132/baseline-record`.
StartMovieRecord and EndMovieRecord returned 0x2001, after stopping
ObjectAdded and MovieComplete arrived. The recording command lasted about
10 seconds. This is not a 125-minute test and not a check of playing back
the created file.

FEE5, PRM1 activation, MMIO writing or camera flashing were not performed.
For the short test the regular recording commands and a temporary D1F0=1
were used. Initially D1A2=0, D1F0=0; after the test both were 1. Later the
camera disconnected from USB: the recovery attempt is saved in
`reports/s132/baseline-cleanup.json` and has outcome=error. It cannot be
claimed that the original state was restored. The new version of
`tools/z50_usb/s132_capture.py` restores the original LV/application-mode in
finally and separately saves cleanup errors.

## New data about the path

1. During recording the coefficients at `0xc18b6630` described an output of
   **1280×720**, a step of 1.5 on both axes. After stopping — 320×240, a
   step of 2. This refutes the sufficiency of the earlier assumption that
   the found generic scaler is automatically the final scaling of the
   recorded 3216×2160. The snapshots do not exclude short-term use by
   another job: a journal of the specific jobs is needed.
2. The real LCD source: `0x20144200=0x00300004`,
   `0x20144204=0x01e002d0` (720×480), the Y/UV stride at `+0x240/+0x250` —
   **768**. The plane bases change between frames. The format is
   interpreted as NV12 according to the available model; there is no
   byte-level proof of the chroma packing in this experiment.
3. The function addresses `0x10241706`, `0x10242186` from the transferred
   Z30 map cannot be used as Z50 entry points. The real Z50 functions were
   found: `0x10266c76` — writing the source descriptor, `0x102676f6` — the
   output scanning parameters, `0x10268b94` — checking the source
   descriptor.
4. The real source writer calls: `0x1024b6ea`, `0x1036d44e`; output writer:
   `0x1024e74e`, `0x10370968`. Found by BL/B.W in the original S131 and
   verified against the C reconstruction. The presence of a static call
   does not prove the execution of a specific branch during recording.
5. `+0x1600..+0x1618` are filled via `0x1024c234` / `0x1036e1de`. They must
   not be treated as arbitrary stretching coefficients of the video layer.
   The values from the camera did not change across the
   preview → record → stop transitions.

## Implemented and verified

- Fixed `z50_v6_isp_t2_out_width`: the T2 width is taken from the high half
  of `0x20069e7c`, not from T1 `0x20069e70`. The corresponding frame-device
  journal was fixed.
- The finish-chain regression tests now change the real T1 register and
  verify that T1=4000 does not turn an unset or narrow T2 into a completed
  frame.
- `prepare_z50.py` gained recognition of the specific measured LCD
  geometry: NV12 720×480 with a Y/UV stride of 768. Row-by-row reading with
  the correct stride is preserved. This is **not** a scaler implementation
  and not a full Open Gate emulation.
- The generated QEMU files were updated via `prepare_z50.py`, not manually.
  The canonical changes survive regeneration.
- The new `tools/s132_display_probe.py` executes the original S131 Thumb
  code together with its validator. Four cases passed: 720/768 and 600/768
  are accepted, the odd width 601 and stride 767 are rejected without MMIO
  writes. Stack/register integrity and the exact source size/stride writes
  are controlled. The check does not model the physical reading of pixels:
  **an accepted source of 600 does not prove stretching to 720**.

The native check artifact: `reports/s132/native-display.json`. The log of
the combined regression: `reports/s132/regression-tests.log` (the result
should be read from the end of the log).

The old QEMU build configuration contains an absolute `%USERPROFILE%/Desktop/...` path
that is absent on this host. The build attempt stopped at Meson
regeneration. A separate configuration `emulator/.build/build-s132` was
started; until a successful build, the installed EXE must not be considered
updated.

## What is still not implemented

The stripe on the physical LCD is not eliminated yet. The 16:9/Open Gate
switching menu, the new mode routing and a confirmed 125-minute run are
absent. The inherited three-level bitrate of S13 and the lifting of the
temporary limit must be checked separately in the final image; patch
inheritance is not a camera check. The new binary must not be presented as
ready on the basis of the previous S131 tests alone.

## The sequence of the next implementation

1. Find the real producer of the LCD buffer and the point where it is
   handed to the display. By the measured sizes the screen already receives
   720×480. Simply changing the read width without a proven scaler does not
   achieve a filled screen.
2. Choose a separate screen transformation: a regular scaler job with a
   separate output or another confirmed path. Before implementing,
   establish the buffer ownership, the readiness moment, the CPU/DMA
   addresses and the cache maintenance. Do not repeat the failed cropping
   of the shared IMP0 input from S121.
3. Release a limited verifiable display patch based on S131 while keeping
   the sizes of the recorded file. On the camera check preview/record/stop,
   24/25/30 fps, FHD, photo, viewing and HDMI if needed.
4. Add a separate Open Gate choice to the UI. Renaming the item is not
   enough: regular 4K must return the regular sensor/window/T1/T2/encoder,
   OG — the current scheme. All seven width insertions, the size tables,
   playback and the sensor mode choice must use a coordinated switch. Photo
   must not inherit OG.
5. Bring the three qualities of each mode together through a single
   profile; verify the real bitrate and the SPS/MOV dimensions. Do not pass
   the third quality as an unsupported index into the regular tables.
6. Check file closing and viewing in all modes, then run a 125-minute
   recording with a real card/power supply, including segmentation, free
   space and finalization. This trial cannot be replaced by a ten-second
   clip or an emulator counter.

Conclusion: the claim "the screen cannot be fixed" is not proven. But the
earlier specific plan of controlling the late LCD scaler was also not
proven; today's check narrowed it and ruled out the wrong addresses.
Releasing new working firmware before finding and verifying this path would
be unreliable.
