# S79 on the camera, 2026-11-03

[Русская версия](S79-CAMERA.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-11-03.

Build: `output/open-gate-s79/EG1630UL.BIN`,
SHA-256 `ef0446e1198bedafa087f8ec4043c904719f88dbf6d108e254eb24e9ba32ec28`.
The installation was confirmed by the read of 40 ROM windows: the unique match — S79
(`reports/v11-s79-installed-identity.json`). Before the experiment the camera
was in video mode (D1A6=1), Live View stopped, D0A0=5.

## Experiment 1: 4K24, temporary b=738, `reports/usb-captures/20261103-144133-v11-s79-b738`

Sequence: ROM check → snapshot before the start → D1F0=1, D0A0=2 (4K24) →
StartLiveView → preview snapshot → substitution b=738 (RAM only, FEE3) →
StartMovieRecord (0x2001) → record-0 snapshot after 1 s.

| Stage | Resizer, lines | IMP0 | IMP1 | Other |
|---|---|---|---|---|
| before-start (1080p60, request 6) | 794 (0x31a) | 1400×794, 1 tile | 0 | |
| preview 4K24 (request 5) | 794 | 1400×794, 2 tiles 768/712 | 0 | IMP0 callback idle 0x100e13f1 |
| record-0, ~1 s | **2268** (0x8dc) | **3446×2268**, 4 tiles 928/928/902 | **size 0** | 0x20069eec=0x02e20011 → b=738 applied |

At the read of the `imp1_tiles` block (~2 s after the start) WPD returned `0x800703E3`
(the I/O operation was interrupted): the USB device of the camera disappeared. All
the recovery commands (removing the substitution, Stop, StopLV, returning D0A0/D1F0)
received the same error. The IRQ log and the pre-start snapshot of S79 could not be
read in time — their read stood after the write.

A repeated read (`tools/z50_usb/z50_post_hang_read.py`, FEE1/FEE2 only):
the camera answers again, but the whole area 0xd0396000…0xd0396d80 = the pattern 0x55 —
the RAM was cleared, the camera rebooted. The snapshot is lost.

**What is new compared with S78:** not a hang with a frozen frame but a loss of
USB (probably a restart of the camera) about 2 s into the recording. The cause is not
established; this is one observation, not reproduced behaviour.
Confirmed again: with b=738 the resizer passes the whole frame 3446×2268,
IMP1 is not configured by 1 s of recording (as in S71–S78).

## The client fix

`tools/z50_usb/z50_sequence_capture.py --experiment-s79-b738` now reads
`early-diag` (a pre-start snapshot of 64 B + an IRQ log of 640 B) 0.3 s after
the start, **before** the long record-N snapshots. The test
`emulator/test_sequence_capture.py::test_s79_resets_prestart_flag_and_collects_block`
verifies the order. A repeated experiment — only with the consent of the user:

```powershell
.\run-python.ps1 -PythonArguments @('tools/z50_usb/z50_sequence_capture.py','--label','s79-b738-r2','--experiment-s79-b738')
```

The camera may hang or restart again; extracting the battery
clears the substitution, S79 remains installed. The rollback — S70R
(`output/usb-debug-s70r/EG1630UC.BIN`, SHA `1c3f76fb…`) or S57.

## Experiment 2 (a repeat with early-diag): `reports/usb-captures/20261103-145023-v11-s79-b738-r2`

ROM again = S79 (`reports/v11-s79-identity-r2.json`). All the snapshots were read:
before-start, preview, early-diag (0.3 s), record-0, record-1, irq-before-stop.
The USB disappeared at the EndMovieRecord command (WPD `0x800703E3`), the recovery
commands did not arrive. Decoder: `reports/v11-s79-r2-irq.json`.

**The pre-start snapshot (before the activation of IMP0 was recorded, caller LR `0x100e1779`):**

| Field | IMP0 | IMP1 |
|---|---|---|
| +0x20 | 0x3fffbfff | 0x3fffbfff |
| +0x24 / +0x28 | 0 / 0 | 0 / 0 |
| +0x218…+0x224 | 0 0 0 0 | 0 0 0 0 |

So the zeros in +0x218…+0x224 are the **initial configuration** before the start,
not a consequence of the failure. The mask +0x20 is the same as in the working 4K30.

**The IRQ log:** two records of group 1, status `0x2000`, done-bits 0:
the IMP0 callback `0x100e167e` and IMP1 dual `0x100e159e`; at the moment of the IRQ both IMPs
had passed the full first column: IMP0 2268 lines × 928, IMP1 2268 × 902.
The release snapshot: LR `0x100e17ef` (the start-error branch), dual=1 — as in S76–S78.
The result of S78 was reproduced a second time on another build.

**Conclusion and the next step (hypothesis):** in the working 4K30 (width 4000) the fields
+0x218…+0x224 are non-zero during the recording, in 3446 they are zero from the very beginning.
The writer `0x101113b8(ctx, bank, values)` (bank 0 → +0x218, otherwise +0x228)
is not called directly statically. Possibly these are the addresses for the IMP transition
to the next column of tiles, and in the 3446 variant nobody programs them;
this is not proven. A control is needed: the same pre-start snapshot at the working
width 4000 (the S70R base without the 3446 edits). If there the fields are non-zero before
the activation — look for why the 3446 branch skips the writer call.

The control build for this step was assembled: S80 (`output/open-gate-s80/INSTALL-RU.md`, document not included).

## S80 on the camera, 2026-11-03: the control, `reports/usb-captures/20261103-150207-s80-control`

ROM = S80 (`reports/s80-identity.json`). A 4K24 experiment with an empty substitution b=492:
recording, Stop, StopLV and the return of D0A0/D1F0 — all `0x2001`; ObjectAdded
`0x59190015` → **DSC_0021.MOV** (`reports/s80-camera-movies`, SHA `5272b41d…`):
H.264 3840×2160, 24000/1001, 180 frames, all 180 distinct, pasp 56:65,
PCM 48 kHz; full decoding without errors (`reports/s80-movie-validation.json`).
The diagnostic hooks of S73–S79 by themselves do not break 4K.

**The pre-start snapshot (LR `0x100e1779`) — the same as in S79:** +0x20
0x3fffbfff, +0x24/+0x28 0, **+0x218…+0x224 = 0** in both IMPs.
→ The hypothesis "in 3446 these fields are not programmed before the start" is **refuted**:
in the working 4K they are also zero before the activation and are filled later.

**The IRQ log is empty** (the S78 logger preserves only the events of group 1 in dual):
in the working 4K there are no events of group 1 at all, the release snapshot was not taken — the IMP
task did not finish with an error. So the status 0x2000 of group 1 is a sign specifically
of the 3446 width failure, not a usual part of the cycle.

The resizer/IMP during the recording: 2268 lines; IMP0 and IMP1 both 4000×2268
(in S79 IMP1 = 0 by 1 s). The difference from S79 arises after the first column of tiles.

**The next measurement:** the full register block of both IMPs (0x000…0x3fc) about
~0.3 s after the start on S80 and S79 — to compare which fields in the working mode
are filled after the activation (including +0x218…+0x234, +0x300…) and what is missing in 3446.
This can be done by the client without new firmware: the IMP registers are within
the ranges allowed for FEE2 (0x20380000…0x20400000).

## S80: the full IMP blocks during a working recording, `reports/usb-captures/20261103-150538-s80-imp-full`

`--experiment-s80-control --imp-full`: IMP0/IMP1 0x000…0x3fc were read via FEE2
about 0.3–2.9 s after the start (not atomically). The recording was again stock (ObjectAdded
`0x59190016`, Stop and the return of the settings `0x2001`). The comparison
`tools/compare_imp_blocks.py` → `reports/s80-vs-s79-imp-blocks.json`: S80,
the historical S70R 4K30 (`s70r-4k30-record-full`, rec0-2s) and the IMP copy that
the S79 firmware itself made at the release of the task after the failure (the S76 snapshot).

**The main finding:** +0x218…+0x224 in both IMPs in the working mode (S80 and S70R match):
`0x84b50000 0x85cf8000 0x82800000 0x839a8000` — these are exactly the four output
slots of the resizer (base 0x82800000, step 0x11a8000; slots 2, 3, 0, 1), i.e. the addresses
of the IMP input frame. Before the activation they are zero in the working mode too (S80 prestart),
so the firmware programs them **after** the activation. In S79 at the failure — zeros.

The other differences (working → S79 at the failure; some are a consequence of the failure or of another phase):
+0x18 7→1, +0x28 0→0x2000, +0x48 4000→3446, +0xbc 6→4 tiles, +0xc4…cc
736/736/720 → 928/928/902, +0x110/+0x114 3→0, +0x30c step 6000→5184,
IMP1 +0x3dc/+0x3e0 `0xf236ac00/0xf2bed800` (the pool 0x1b 4K) → 0.

**Hypothesis (not proven):** in the 3446 branch the firmware does not call the writer
`0x101113b8(ctx, bank, values)` for the input slot addresses — possibly
because of the check of the frame/slot size (S67 changed the frame size to 0xb36700 at
the minimal pool slot 0x11a8000, the check in 0x10124746). The IMP passes the first
column without new addresses and gives status 0x2000. The next step is to find
where and under which condition 0x101113b8 is called (the pointers in the tables) and
to verify the condition natively in the emulator on S79 and S80.

## Who writes +0x218 and why there are zeros there in S79 (a static analysis + camera data)

The only entrance into the writer `0x101113b8` — the tail `b.w` from `0x100e23c8`
inside `FUN_100e23aa(kind, bank, values)`: the dispatcher of the IMP address banks
(kind 0 → +0x218/+0x228, 1 → +0x310/+0x320, 2 → +0x330/+0x340, 3 → +0x368/+0x378,
4 → +0x398/+0x3a8, 5–8 → `0x10111af6`). It is called only by
`FUN_100bdaf0(unit, bank, flag, job)` (bl at 0x100bdbb2…0x100bdcdc): first
it writes the bank selector into +0xfc (`0x100e236e`), then, if `job[1] != 0`,
the input buffer addresses (`desc+0x34`) into kind 1 and kind 0 for **one** bank,
then kind 3/4/7/8. The banks alternate by frames.

The comparison of the banks (S80 working, S79 copy at the failure):

| Bank | S80 | S79 |
|---|---|---|
| +0xfc (the selected bank) | 0 | **1** |
| kind 0 bank 0 (+0x218…) | slots 2,3,0,1 | **0** |
| kind 0 bank 1 (+0x228…) | slots 2,3,0,1 | **slots 2,3,0,1** |
| kind 3/4 both banks | the output addresses | the output addresses |

**Conclusion: the hypothesis "3446 does not write the input addresses" is refuted.** The first
frame of S79 received bank 1 with the correct resizer slot addresses; bank 0 was not
filled because the task fell on the first frame and did not reach the second one.
The zeros are a consequence of the failure. The cause of `status 0x2000` lies in the processing of the very first
frame with correct input addresses. The remaining candidates (not verified):
the input line step +0x30c 5184 (the working 6000), the width 3446 and the split into
4 tiles 928/928/902 in the dual mode, the boundary between IMP0 and IMP1.

A possible next experiment without new hypotheses about the addresses: determine the meaning
of bit 13 (0x2000) from the ISR handler/mask 0x27ef2080 and from the Z6/Z7 (the same
EXPEED 6), or check whether 3446 gives the error in a **single** IMP
(currently the 4K recording is always dual by the condition 0x100ac084).

## Bit 0x2000: what was achieved and what cannot be deciphered (2026-11-03)

The IMP ISR (`0x10110750` IMP1, `0x1011078c` IMP0) reads the status `+0x24` via
`0x10113856`, writes it back (a reset), sets group 1 if the status intersects
the mask `0x27ef2080` (bits 7, 13, 16–19, 21–26, 29), and group 2 if the driver flag
= 1; then it calls callback(group, status). The callback of group 1
accumulates the completion bits `0x14a0000` (17, 19, 22, 24); an event without them →
in IMP0 the error `0x100` (`0x100e1710`), in IMP1 dual — without an event.
Bit 13 is checked separately nowhere; `+0x28` (which also holds 0x2000 at the failure)
the firmware does not read — probably a raw status before the mask. The interrupt enables
`+0x20 = 0x3fffbfff` (14, 30, 31 are forbidden). The same constants and driver are in the Z30,
Z6, Z7 (`0x27ef2080`, `0x3fffbfff`, `0x14a0000` were found in all three).
Summary: the meaning of bit 13 is not established from the code — an experiment is needed.
The next experiment: S81 (`output/open-gate-s81/INSTALL-RU.md`, document not included) — 3446 in a single IMP.

## S81 on the camera, 2026-11-03: 3446 in a single IMP, `reports/usb-captures/20261103-152204-s81-single`

ROM = S81 (`reports/s81-identity.json`). 4K24, b=738, `SING` armed
(`OVR+0x28 = 0x474e4953`), `--imp-full`. StartMovieRecord `0x2001`; the IMP service:
`0xc180afec = 0` (the single mode is indeed enabled), IMP1 size 0.
The resizer reached 2268 lines. At the read of the release snapshot (~9 s) the USB disappeared
(WPD `0x800703E3`), Stop and the return of the settings did not arrive.

**The IRQ log (2 records, the counter OVR+0x34 = 2):**

| # | Callback | Status | IMP0 progress | Meaning |
|---|---|---|---|---|
| 0 | IMP0 | `0x014a0000` (all the completion bits) | 794 lines × 712 | the last preview frame — normal |
| 1 | IMP0 | **`0x2000`** | **2268 lines × 902** | the 3446 frame of the recording |

902 is the width of the **last** column of tiles (928/928/902). So the single IMP0
passed **all** the columns of the 3446 frame and at the end, instead of the completion bits, issued 0x2000.
**Conclusion: the dual mode is not the cause.** The error arises at the end of the frame.
"After the first column" in S78/S79 meant the end of its half of the frame in each
IMP (IMP0 928, IMP1 902 — the last column). Bit 13 is an end-of-frame event
without the completion of the channels (`0x14a0000` = 4 bits, probably 4 DMA channels; not proven).

The full IMP0 blocks in S81 were captured after the release: the block is disabled (+0x08/0x0c/
0x10 = 0), many words are read as the last value on the bus (`0x08dc0386`).
For a comparison with S80 they are unusable.

**The candidates (not verified):** the output side of the IMP — the size/number of lines or
bytes that the output channel waits for (the banks kind 3/4/7/8, the configuration +0x300…)
does not match the 3446 frame; or the input step 5184. The next step without the camera:
execute the stock IMP setup (`0x100e19f2`, [`emulator/imp_native_qemu_probe.py`](../../../workspace-2026-12-16/emulator/imp_native_qemu_probe.py))
at the width 4000 and 3446 and compare all the written registers of the output channels.
