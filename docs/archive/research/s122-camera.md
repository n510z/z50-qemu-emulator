# S122–S124: the camera over USB (08.11.2026)

[Русская версия](s122-camera.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\S122-CAMERA-RU.md.

Tags (the tags of the original are given in Latin form): [CAM] — proven on the camera (over USB).
Tool: `scratchpad/s122/z122.py` (a copy in `tools/z50_usb/z122_session.py`): recording over USB,
registers, clip offload (GetPartialObject), measurement of the p28 grid, of the right edge and
of frame liveness.
Substitutions only in RAM (PRM1, FEE5), the firmware was not changed.

## Proven [CAM]
| Run | Result |
|---|---|
| S122 base (DSC_0131/0133) | a 3248×2160 file closes, without pasp; the right edge — real picture (correlation 0.97–0.98); the p28 grid 1.22–1.29 (period 27.9 rows); a garbage band only on the LCD/LV during recording |
| S122 + PRM1 T1 = its own recording (control, the fields 0xa00/0xbe0/... zeroed, coder 3248) | the file closed, p28 1.26 = base -> the substitution mechanism is transparent |
| the same, BUT the override fields are not zeroed (0x55) | coder 5456×1376 (the S105 stubs take P+0xbe0/0xbe4), after that the camera is unstable |
| T1 = Nikon 7/5 @4000 (T1 only) | the recording goes on, the file does not close, D0A4 0x400 (the quarter buffers did not match T1) |
| T1 13/8 with the blocks swapped | resizer 0 rows, violet-white screen |
| T1 13/8 with a = 12 (instead of 10) | resizer 4 rows, violet-white screen |
| Path A: the S120 path (T1 4000, everything 4000) + the final scaler size 3248 (globally, 0x101e6118/6122) | USB disappears right after the recording starts (twice: with garbage in the fields and with them zeroed) |
| S123 (IMP window 3426) | the windows of both IMPs 3426, full frames, but a slideshow on the LCD, USB disappears after ~2 s |
| S124 (IMP window 3424) | the same; ISP 0x20068210 = 0x00040000 (0 in S122) |

## Grid anatomy (DSC_0133, S122)
- stationary across frames (phase 1.88–1.89 in all 24 frames), in all channels (R 1.2 %, G 1.3 %, B 1.8 %),
  proportional to brightness;
- tilted: the phase drifts ~−0.55 rad per 400 columns -> a two-dimensional moiré, not a row effect;
- nearby a peak of 7.15 rows = the 12-row PDAF pattern of the sensor through 13/8 and 3840/3976.
Hypothesis: the lattice of PDAF pixels is carried by the T1 step 13/8 (horizontally) and the final 0.9658
into a low frequency of ~28 rows; with Nikon 7/5 horizontally the moiré moves higher (S120 without a grid).

## Conclusions
1. Working builds: **S122** (an honest 3:2, a band on the LCD during recording + a grid of ~1.3 %) and **S120**
   (without artifacts, 3840×2160 + pasp 56:65).
2. Closed: narrowing the IMP window (S123/S124); manual edits of the T1 13/8 filter; the global substitution
   of the final scaler size (Path A).
3. Not verified (one firmware, a hang risk): Path A only via the calls 0x101271f8 and 0x10122ec0
   (the coder entry), the other consumers of the size table — stock 3840.
4. Mandatory for any tests with PRM1 on the S105+ line: zero P+0x6e0, 0xa00, 0xa04, 0xa10,
   0xbe0..0xbfc before the magic (otherwise the 0x55 garbage works as settings).

## Addendum (later on 08.11.2026)
- The correct procedure (zeroing the fields + activation in 1080p → 4K): the S122 control is clean, 150 live frames.
- Path A also with the correct procedure: A004, then destruction of the pipeline — closed.
- T1 a=12 and the block swap: not accepted even with the correct procedure.
- T1 with softened weights (v6): accepted, the grid unchanged (1.00).
- T1 3440 (T2 4000, quarters 860): accepted, the file closed, the grid 0.875 at the same period 27.9.
- Summary: [`docs/research/S122-SUMMARY-RU.md`](../../../workspace-2026-12-16/docs/research/S122-SUMMARY-RU.md)
