# Open gate: S15 and S16-r1, 2026-10-31

[Русская версия](open-gate-s16.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\OPEN-GATE-S16-RU.md.

**There is no working open gate yet.** The new build S16-r1 implements the two next
sections after S14: the full area in the capture packets and the selection of the matching
stock ISP row. This is an experimental firmware with a partially consistent
path, not a finished 3:2 recording. S14/S15/S16-r1 were not verified on the camera.

## Where things stood before this work

- S13 was confirmed by the user for the High/Normal/Low menu and for recording. This
  confirmation does not extend to open gate.
- S14 changes two immediate selectors `0x1010160a`: the FHD types 5/9 → 3.
  It preserves area 2 (16:9), the independent ISP selection, the statistics and the encoder.
- In QEMU steps 34–37 already passed TG-ready, but the slot registration scenario
  did not bring the capture to frame output. "A full emulator is needed, for many weeks" —
  that is the estimate of the earlier session, not a proof that further EG patches are
  impossible. The new changes below were obtained by ARM/Thumb analysis and by executing
  the selected EG.

## Firmware changes

**S15**: the stock `0x1007b1c6` assembles eight optional structures. Six
contain a type/area pair: indexes 0, 1, 2, 3, 5, 7, with the area
offsets 1, 3, 1, 1, 13, 1 respectively. The hook first runs the original
function, then changes these fields from 2 to 0. The conditions, all at once:
`state[0]=1`, `state[0x491]=1`, `state[0x492]>1`,
`state[0x1402]=3`, `state[0x490]=2`. Null pointers are skipped,
each output pair is additionally checked. The shared `state` is not modified.

By the native coordinate functions `{type=3, area=2}` gives 1388×780,
offset (5,76); `{3,0}` — 1388×926, offset (5,3). These are the values
of the geometry functions, **not a measured sensor or video frame**.

**S16-r1**: a separate ISP selection was found in `0x100d2a40`.
It looks at the original `state[0], [4], [0x490], [0x491]`, not at the six
packets. In S15 with FHD/area 2, rows 6/4 are still selected.
The hook at `0x100d2ae0`, under the same five conditions, selects the existing
row 0. The native trace up to the boundary `0x100d26c8` confirms:

| Section | S15, FHD recording | S16-r1, FHD recording |
|---|---|---|
| Type and area in the six packets | 3 / 0 | 3 / 0 |
| ISP row | 6 | 0 |
| ISP row input | 1866×1058 | 1398×932 |
| ISP row output | 1856×1044 | 1388×926 |
| Statistics, a separate native call | 5600×1058 | 5600×1058 |
| Recording mode row | 1920×1080 | 1920×1080 |

The new logic is placed in the verified zero reserve of S13 code before the menu,
at `0x11e13238` (packets) and `0x11e13358` (ISP). The EG length is not increased.
The menu, labels, bitrates, the forced HIGH in `0x151c` for 4K, the time and file-count
tables, and the start check are preserved. A full reverse patch S16-r1 → S15 →
S13 restores the original bytes and CRC. The source files are not overwritten.

## Evidence and limits

- The packets of S13/S14/S15 (document not included):
  36 scenarios each, no emulation errors; there is the PC of every store and the FHD trace.
- The ISP of S15/S16-r1 (document not included): 36 scenarios each,
  all reached the configuration boundary; 0 emulation errors. The configurator itself,
  the hardware ISP and the frame completion are not executed by this test stand.
- The associated audit of S16-r1 (document not included):
  the selected EGs and SHAs, the three qualities, the menu, the recorder configuration,
  the mode rows, time/files, start, encoder parameters, packets and ISP.
- The standard recording_lab (document not included):
  S13 and S16-r1 — 20 `unknown_after_start_gate` each, 0 refusals and 0 emulation
  errors. In the extended audit the negative controls without a card/without a place
  are counted separately: 2 refusals, 30 unknowns after start, 0 errors.
- The full test suite (document not included): **38 tests passed**
  (199.008 s); the checks of
  the null/optional packets (all 256 masks), of the integrity of the input structures,
  ABI, buffer boundaries, mode switching, the three ISP channels and the three qualities.
- The decompilation of the original functions of S13 (document not included),
  the decompilation of the selected S16-r1 (document not included).
  This is reconstructed C, not Nikon sources; the decisions were cross-checked against
  the instructions.

The fixtures are named in the JSON: a synthetic state, passing the selected type,
the missing optional metadata resource No. 2, an RTOS mutex and a free
ISP channel. There are no stubs of successful completion of the sensor, DMA, IRQ or
codec. The QEMU C model was not changed and not rebuilt in this work; the new build
was verified by functional native test stands, not by a full QEMU boot.

**Failed runs are kept separately.** The first launch of the ISP test stand did not set
the busy flag of the channel: 72 emulation errors, `isp-selection-s15-s16.json`.
The first draft of S16 assumed that r3 is always a state pointer; in the photo branch
it is already the area number. In `isp-selection-s15-s16-idle.json` it has 3 errors,
while S15 has 0. That binary `305a683b…` was rejected and marked in
`output/open-gate-s16/REJECTED-RU.md`. S16-r1 loads the pointer from `[r0+0x138]`.
The early exports `ghidra-open-gate-s15` (wrong ARM mode) and
`ghidra-open-gate-s15-thumb` (entry inside the ISP function) are not a basis
for patches; use the export with the `-final` suffix and the S16-r1 export.

## What remains

1. To make the exposure/AF statistics consistent with type 3. `0x10174ebc` with the current
   movie arguments still selects entry 8/9 (5600×1058); the photo branch selects
   1864×1242. Only the width/height cannot be substituted: the grids, dividers,
   frequency variants are there too. A consistent call and an audit of the consumers
   are needed.
2. To trace the ISP output → video buffers → encoder. 1388×926 is the intermediate
   geometry of photo LV. The target 3:2 recording size has not been introduced yet; the
   1920×1080 rows are kept until the scaling, stride, buffers, SPS and MOV/MP4 are
   verified.
3. To obtain a hardware result for the field of view/frame rate, or to continue
   QEMU to real pixel delivery. The native row selection does not replace this.
4. For 4K open gate, separately find the commands for the full sensor readout.
   This build has no new 5600×3728 mode at video frequency.

The new build was not installed on the camera and not written to the SD card.
