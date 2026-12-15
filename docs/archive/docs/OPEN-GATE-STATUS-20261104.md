# Open gate of the Z50: what is established and what is unknown, 2026-11-04

[Русская версия](OPEN-GATE-STATUS-20261104.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-11-04.

**Summary at the end of the day: S94 records 3280×2160 with square pixels and finalizes the file in the stock way (4K24, 4K30), 1080p works. The cause of the earlier failures: the width in T2 must remain 4000. Known defect: thin horizontal lines from the 13/8 filter. Not verified: photo, playback on the camera and a long recording.**

A working file without stretching has not been obtained yet. The best confirmed shooting variant is
S57, 3840×2160 with pasp 56:65 and about 98% of the height. S89 passes the non-standard
width further along the path but hangs at the stop. S90-r1 is a diagnostic of this
hang, not a statement of a fix.

## Why the number of builds and tests turned out to be insufficient

We have the machine code and a Ghidra reconstruction, but not the Nikon sources and not a description
of the behaviour of all the hardware blocks. A dump of RAM/registers fixes the state at the moment
of the read; it does not determine transitions, hidden queues, IRQ conditions, buffer ownership
or cache coherency. A sequential read over USB is not an atomic snapshot.

However, this must not be used to explain all the earlier misses. The IMP dump ended at +0x3ff,
while the output rectangle lies further, at +0x400/+0x40c. The laboratory warning
about incompatible widths existed but was not connected with these registers.
The tests of individual functions were mistakenly taken as a sufficient assessment of the recording;
the model lagged behind the results on the camera. The fix is to link the facts between
the functions and the hardware consumers, not simply to increase the number of tests.

## Map of evidence

| Area | Code/data of the Z50 | Evidence | What is not proven |
|---|---|---|---|
| Sensor window and RAW | sensor command 0x0000; RAW 0x2006850c | S50 and later hardware dumps | The field of view of the final file of the new mode |
| Resizer | T1/T2 0x10100efa/0x10100f24; 0x10115704 | S54, S73, S83/S88; known pairs of width and b | A general formula of the allowed b for any width |
| IMP output | 0x10111910; +0x400/+0x40c | S88: decreasing the output rectangle removes 0x2000 | The full meaning of bit 0x2000, pixel processing |
| Reduced-copy buffers | 0x10125aa4/0x10125dda | S89: 1000/500 → 992/496; block 0x2020 works | A full model of list 0x20203000, all formats/IRQs |
| Coder/multiplexer | hardware counters | S89 at 3968: frames and data accumulate | The correctness of the image and a finalized container |
| Early stop | 0x10256f88 → 0x1026e27c → waiting for event 2 | static code of the selected EG | Which call does not return on the camera |
| File finalization | 0x10256f12 → statistics/metadata/MOVS/release | native sequence; S90 labels | What exactly blocks a real recording |
| 3:2 geometry | final scaler, AVC, container | known tables, historical S59/S60 | A coordinated working full path |

This is an index of evidence, not a full ASIC specification. The general recording tables:
`reports/video-map.json`; the index of functions: `reports/firmware-atlas/INDEX.md`;
byte queries and relation candidates: `tools/eg_query.py`.

## New hardware checks of this session

- `reports/usb-captures/20261104-055256-audit-s89-control`: the stock control;
  the close/new-object events were obtained. The file has not been downloaded or decoded yet.
- `20261104-055409-audit-s89-3968`: the state=2 hang was reproduced;
  then TCB/stacks were partially captured. The USB interrupted. These are address candidates, not an unwind.
- `20261104-060441-audit-s89-3968-keep-filter`: keeping the filter until the snapshot after
  Stop does not remove state=2. The hypothesis of a premature filter disable is refuted
  for this experiment. Forcing the file to close or bypassing the wait was not attempted.

## What was changed in the stand

[`emulator/downstream_contract_lab.py`](../../../workspace-2026-12-16/emulator/downstream_contract_lab.py) executes the real functions of the selected EG
for T1/T2, buffer descriptors, reduced copies and the writing of the IMP rectangle.
At the parameters 3968 it finds rectangle/copy errors in S87, only copy ones
in S88 and none of these conflicts in S89. 3440 was checked only at the level of these
contracts. The absence of a conflict always returns the verdict **unknown**.

In the canonical C-model the IMP registers were extended to +0x7ff, a check
of the rectangle boundaries was introduced instead of recognizing the single broken S76 set;
+0x18 was fixed to the mask of the active channels. Real IMP pixel processing,
the commands of block 0x2020, the physical coder and end-to-end recording are not implemented.

S90-r1 SHA-256:
`a40f546c0258a5649296289f8b0ac392c06564f905d5fb4bc161c3b81dc9b058`.
Native equivalence is verified with explicitly substituted services. The QEMU boot
passed without activating the trace in the original photo mode; this is not a check of photography.
`recording_lab.py`: 20 unknown, 0 rejected, 0 emulation_error.
Installation and a reproducible experiment — `output/open-gate-s90-r1/INSTALL-RU.md` (document not included).

## The result of S90-r1 on the camera and the new cause

The 4K control passed all the labels to the end, `DSC_0009.MOV` 3840×2160 was downloaded. At 3968 after
the stop there are only the labels 25–32: the stock stop returned, the number of files is 1, but
`FUN_10256f12` was not called at all. The metadata and MOVS are therefore not guilty: the task is waiting for an event.

The finalization is started only by the event `0x40`. It is sent by CaptureService (`0x101491b4`),
and only if the job of the built-in JPEG previews returned a non-zero result (`0xc2380dd8`).
When finalizing the MOV the camera makes 4 JPEGs from the recording frame; if the frame queue is empty
or the encoding failed, the event is not sent and the recorder waits forever.
Which link breaks at 3968 is not measured yet: the next run of S90-r1 reads
these variables (`tools/read_capture_finish.py`). No new firmware is needed for that.
A refinement after reading the RAM (`20261104-112538-cap-s90r1-3968`): the JPEG job at 3968 does not start at all.
The mask `0xc18c0654` equals `0x19`, the counter of frames in processing `0xc18c0650` equals
422 (5 in the control). The unfinalized file is a consequence: at an output width of the resizer other than 4000
the frames do not complete in the three BACKEND queues. Which queue is stuck will be shown by the next run.

## Summary of the S91–S93 series

The failure chain is established from the logs on the camera. At an output width of the resizer other than 4000 the ISP from the beginning of the recording
stops issuing bit 6 of the status (`0x40`), although `0x21`, `0x8`, `0x10` arrive on every frame. Without it the frames
do not complete in the FrontEnd, at the stop `0x2240` does not arrive, the JPEG job does not start, the recorder does not receive
the event `0x40`, and the file is not finalized. The substitution of bit 6 (S92) removes the frame leak; the substitution of `0x2240` (S93) does not
complete the stop: one frame remains, the FrontEnd automaton stands in state 4.

Refuted as the cause: the line remainder, the parameter `b` (738 and 1392 give all the lines without `0x40`), the settings of the second
channel, re-entering live view, the IMP tiles, the stride, row 5, the 1000/500 buffers. The cause of the loss of bit 6 was not found.
Not verified: a separate change of the widths T1 and T2, the parameters baked into the firmware tables, the statistics block in 4K and 1080p,
a workaround with a width of 4000 and a larger output height.

## The condition of completing the task

A file on the card is needed that finalizes after Stop, with decodable live frames,
a measured field of view and correct geometry, without masking the size via pasp.
Then a repeated recording, a photo-mode check and playback. A lower resolution
or FPS is allowed at the request of the user. So far neither the exact stable size
nor the full set of allowed frequencies for such a mode is established.

## S97 (2026-11-04): the best build
The open frame is 3280×2160, 4K24 and 4K30, there are no lines. The cause of the lines: the beginning of the sensor window must be 2 modulo 12; 26 was chosen.
What remains is a neutral ripple of about 0.25 out of 255 and playback on the camera. Recording by the button, a long double, photo and HDMI were not verified on S97.
