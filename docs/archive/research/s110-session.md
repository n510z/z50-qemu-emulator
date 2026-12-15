# Session S110: closing the items not implemented in the emulator, per the EM-0…EM-8 plan

[Русская версия](s110-session.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\S110-SESSION-RU.md.

Work without the camera, on the emulator/static analysis. Base — the tree as of after S109
(540/0/0/1). The additional Ghidra export is used **in place** from
`E:\new\reports\ghidra-full\export` (nothing is copied into the tree/delivery).

The log is kept as work proceeds: every change — what/why/how/result.
Markings: [HYP] — not confirmed on the camera; [SYNTH] — model data marked as such;
[CAM] — previously captured camera evidence.

## EM-0. Analytical base

- Atlas rebuilt locally: `reports/eg-atlas/57e834fac8f9.sqlite` (stock,
  25.5 MB; tools/eg_atlas.py). eg_query works (callers/xref/func).
- Ghidra export on E:\new checked: 47052 functions (45749 with a call graph),
  refs.jsonl 24 MB; c/<addr>>16>/<addr>_FUN_<addr>.c. The analysis scripts
  accept the export path as an argument.
- `reports/t1-records.json`: dump_t1_records.py requires the z6/z7 EG images, which are
  absent in this copy → the script has been taught to skip the missing images with a note
  (Z50/Z30 are written); Z6/Z7 can be added later by downloading the containers.

## EM-1. The 0x2016 block — driver protocol (verified with two tools)

All addresses are Z50 EG C2.60 (base 0x10020000). Checks: Ghidra decompilation
(E:\new) + capstone disassembly of the local stock EG — the conclusions agree.

CORRECTION to the S110 reconnaissance: the manual decoding "lsls #29 → bit 2" was
WRONG. The actual instruction `lsls r0, r6, #0x1e` (shift 30) → a test of
**bit 1**. The documented "bit 1" was correct.

- **FUN_10269302** (polling): lock([mgr+8]) → T-primitive([mgr+4]) →
  acquire(2) → read of the byte 0x2016c010 → release(2) → `bit1 → *out`.
  Called from 0x10251654 ← 0x1015cefe ← ≥9 services (0x1015f306,
  0x1016058c, 0x1016062a, 0x10160f0a×5, 0x10164b4c).
- **FUN_10269342**: acquire(**3**), bits **4–7** of the byte → flags 1/2/4/8.
- **acquire(n)=FUN_10268e30 / release(n)=FUN_10268ddc**: manager
  0xc1801500, 7 occupancy slots [[mgr+0x10]+n*4]; when the first slot is taken —
  **block power-on** by a GPIO pair: FUN_101d9250([mgr+4],0x11)
  and FUN_101d9250([mgr+4], **0x2002000d**) (literal 0x102691e8); when
  the last one is released — power-off by the FUN_101d9288 pair with the same
  arguments. FUN_101d9250/9288 = GPIO set/clear (the register address gives
  FUN_101d963a(bit, 1|0), writing 1<<bit). Doorbells 0x101ab99c/0x101ab9ac.
  The "mutex 0x101d91d6" from S109 is in fact a T-Kernel wrapper (a function),
  not an object; the objects are [mgr+4]/[mgr+8].
- **ISR = 0x10268efc**: reads 0x2016c010 (literal 0x10269200 = 0x2016c014,
  −4), **writes the byte back (ACK)**, and on bit 1 drains 8 bytes from
  0x2017f880..0x2017f89c (literal 0x2017f800) into the 0x80 ring buffer.
- **The firmware NEVER writes 0x2016c010 as data** — all 24 references
  (Ghidra refs) are reads; a write occurs only as the ACK in the ISR.
  Conclusion: the byte is set by hardware only. [statically — reliable]
- Block map (per refs.jsonl): 0x2016c010 is read only by 0x1026931e and
  0x1026935e; 0x2016c000 RMW (&~7 F7: 0x102692e0) and the writes 0x10269412/16,
  0x102694f8, 0x1026953e, read 0x1026aa44; 0x2016c014/c01c — refresh
  0x1026904c/58/60; c080–c098 — transfer programming FUN_102693b8;
  c0a4–c0cc — config from a structure (the 0x10269176 family); channel banks
  c000/c400/c800/cc00 (step 0x400); IRQ group: 0x20160400 status (a 32-bit
  read on the camera crashed USB — S86 [CAM]), 0x20160404, 0x20160408/0x20160418/
  0x2016041c, 0x2016201c (enable+ACK RMW FUN_1026a8ca/0x1026a8f2).
- **Identity**: the T-Kernel interrupt name table (0x10552400+,
  entries of 0x20, name at +0x16) contains AUDIO_IF_0 (0x10553376) / AUDIO_IF_1
  (0x10553396); there is no direct link "0x2016 = AUDIO_IF" — the ISR registration is
  not visible in the refs (computed address). The direct correspondence "table index =
  IRQ number" is REFUTED by a cross-check on SDI_0/SDI_1 [CAM: IRQs 230/233
  at adjacent slots]. The identity of the block remains [HYP] audio/codec.

### The T10 model (opt-in Z50_2016_MODEL=1)

Event-driven, per the decoded driver protocol:
- holding the byte banks 0x2016c000–c0ff, 0x20160400–0x2016201f;
- 0x2016c010: read → bit 1 = ready [HYP], bits 4–7 = input lines
  (upstream zeros [HYP]), a byte write = ACK (reset of the set bits) —
  per the ISR behavior;
### Implementation and the first run (2026-11-05, in the evening)

- [`emulator/models/nikon-z50-v6-models.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-v6-models.h): the T10 section (fields in2016_*,
  z50_v6_input2016_bank/access), the init gate Z50_2016_MODEL=1 (NOT part of
  ALL_MODELS). The dispatcher is inserted FIRST into z50_unknown_read/write via
  prepare_z50.py (a pair of edit tuples with anchors at the function headers).
- [`emulator/blind_check_lab.py`](../../../workspace-2026-12-16/emulator/blind_check_lab.py): z50_v6_alloc_2016(hyp, ready_reads, inputs,
  done_reads) + the access/field exports; mmio_read/write route 0x2016 first.
- [`emulator/test_2016_model.py`](../../../workspace-2026-12-16/emulator/test_2016_model.py): 14 tests (the off control, the p/t hypotheses,
  ACK semantics, banks, c0a8, 0x2017). One-shot ready — after the ISR ACK the bit
  stays low (the data source is not modeled) — reflected in the tests.

**RESULT lv-step39-2016 (first run with the model)**: the frontier MOVED.
In step-38 the firmware only polled 0x2016c010 (3389 times, all zeros). With
the model the driver executed the full sequence that had never happened before:
1. W 0x2016c000=0x06 (control byte);
2. W 0x2016c018=0xf2 — it matched the value from the upstream recovery table
   (their "guessed" 0xf2 is now reproduced by the live firmware);
3. the configuration bank c0a4..c0cc (00/08/00/60/00/71/00);
4. a new poll: **0x2016c0a8** — FUN_10269176 (confirmed by the disassembler):
   clearing the byte by writing 0, then up to 0x1000 reads, non-zero = success;
5. on another thread FUN_10269272 executed (channel 1): a read of
   **0x20170004** (Z50_LAB_UNMODELED — the bank was not in the model) and a write
   back with bits 0–4 cleared.
The probe stopped at a checkpoint (expected: the scenario had been written for the old frontier).

Extension of the T10 model (same session): the done byte 0x2016c0a8 (clear 0 →
after N reads = 1, Z50_2016_DONE_READS) [HYP "transfer accepted"],
the bank 0x20170000–0x201700ff (sibling control) — held. QEMU rebuilt,
tests 14/14.

### EM-1 outcome (3 runs of step-39, final model)

BUILD TRAP (twice): ninja does not notice header-only model changes —
after prepare always `touch .build/qemu-10.2.4/hw/arm/nikon-z50-display.c
nikon-z50-v6-models.h nikon-z50-frame-device.h` before ninja; the false
"strings=0" was caused by strings missing from PATH (check with grep -ac on the exe).

Frontier iterations (each one — a new stage of the live firmware):
1. bit1 c010 → config c000=06, c018=0xf2, the bank c0a4–c0cc;
2. c0a8 done (W0 → R≠0) → the next layer;
3. sibling commands 0x2017f810/81c/82c/830/834/838/84c + the ack register
   **0x2017f824** (W command → R≠0; generalized as ack_reg, 2 addresses);
4. FINAL frontier: FUN_102696b6 sends command 0x11 to the sibling and waits
   for an EVENT via 0x101731ca (timeout 0xbb8), then reads the response
   0x2017f8c0/f8c4. The event is set by the ISR of the block → to continue, the
   IRQ number of the block is needed (the ISR registration was not found statically)
   + the response bytes f8c0/f8c4 (unknown; reading the block on the camera is unsafe).
   The driver currently honestly times out and repeats (~25 command rounds).

Numbers: the polling of c010 — 2500 reads (control, model off; 0 Z50_2016 lines,
the default behavior NOT changed) versus 12 reads (model on; the chain
of configuration executes). No exceptions in either. Tests: 16 new
(test_2016_model.py), all green; the default control — passed.

## EM-5a. Virtual PTP/FEE session (DONE)

[`emulator/ptp_virtual_session.py`](../../../workspace-2026-12-16/emulator/ptp_virtual_session.py) + `test_ptp_virtual_session.py` (6 tests),
report `reports/ptp-virtual-session-s110.json` (canonical, exit 0).

- A session against the LIVE S70R in QEMU: wire containers (94FD, 5 parameters) via
  the REAL operation-table wrapper; the response parameters are captured by a
  breakpoint on the native SEND_RESP sender (0x1041998a).
- Exactly one transport stub, and explicitly marked: SEND_RESP → `movs r0,#0;
  bx lr` (an M-write by gdb into the running image; the EG file is not changed).
- **FEE1 proven on the wire**: the parameters [0x2001 OK, 0x53373052 'S70R',
  gate=0 (photo)] — live firmware through the real dispatch.
- FEE2/FEE0: a race of the settings service (a semaphore on the other core) —
  "the first call wins, after the first block — never". The statuses
  `no_response (service race)` + `gate_response_uncaptured` — there is no silent
  skip. The code part (gate/white lists) checked: chk(EG)=1,
  chk(0x2016c010)=0, the lookup F02D found / FD01 rejected.
- Found along the way: the build witness catches manual ninja rebuilds
  (provenance False) — cured by the canonical build-windows.sh.

## EM-3. Virtual camera console (DONE)

[`emulator/camera_console.py`](../../../workspace-2026-12-16/emulator/camera_console.py) + `test_camera_console.py` (4 tests),
report `reports/camera-console-s110.json`.

- Commands: read SETTING (the native getter 0x10172412), **dial_main/dial_sub N**
  (the original 48-byte control report: submit 0x101acb5a — a memcpy of 48 B
  + event bit 1 to the manager; the detents +0x10/+0x14 by z6 kinship [HYP]),
  flags (the manager's words), frame (a PNG screenshot of the GUI/LCD), REPL mode.
- The dials are fed ONLY through the native firmware functions; the settings
  are not written directly. Test: submit_ret=0, the flags are read, the settings are read.

## EM-6. Pixel fidelity (DONE)

[`emulator/test_pixel_fidelity_s110.py`](../../../workspace-2026-12-16/emulator/test_pixel_fidelity_s110.py) (3 tests).

1. **Constancy through the camera filters**: every Z50 T2 entry with a
   camera-verified pair (out_w,b) (7/5, 4000/492) is loaded into
   the model the way the firmware writes it (the taps — 8 BYTES in two words!
   the coefficients /128, both parity banks), a constant 12-bit
   image is fed → the output equals the constant BYTE-FOR-BYTE (phase normalization 128/128).
   Layout details discovered along the way: 0x20069eec = b<<16|den<<1|flag,
   0x20069ee8 = a<<16|num, the sensor window must cover all the filter rows.
2. **Replay of the camera states**: all 6 live S70R states
   (4K/1080p × preview/recording) — the word writes and reads match;
   the b-pairs: 4K (4000,492) accepted, 1080p (1400,1195) honestly "unknown" (-1).
3. Along the way the model reproduced the camera signature of the S43 stop
   (10 rows, statuses 0x100/0x10/0x200) when leaving the row window.

## EM-2 / EM-4. Frames → encoder → MOV; the screen (BLOCKED by the frontier, the readiness documented)

- The live path "frames → encoder → MOV" runs into the same EM-1 frontier:
  the sibling-block commands wait for an ISR EVENT (0x101731ca, timeout 0xbb8);
  without the IRQ number of the block the frames will not flow. The T9 closing
  model is ready and waits for frames (S109); T5c (frame → status/IRQ 106) is
  DELIBERATELY not added until live frames appear — it does not ship speculative code.
- A native check of the muxer ALREADY exists and is green: s57_pasp_probe.py —
  the avc1 writers 0x102c23c4/0x102c2506 reproduce the camera recording
  byte-for-byte (+ the S57 pasp box). There is nothing to duplicate it with and no reason to.
- Screen: the mechanism is ready (z50_lcd_present NV12/NV16+overlay → PPM/PNG,
  Session.frame), the OpenVG GUI console — waiting for live LV frames (the same frontier).

## EM-5b. USB device controller (partially: identification)

The EG strings (E:\new strings.jsonl): `usbutmi_ctl`, `usb30regs0/1`,
`usbssphy_sleep0-3`, `usbssmdio%d`, `usbepnum`, `usbdesc_composite`
(a double set at 0x11b77xxx/0x11bfdxxx) — the driver of a USB3 controller
(SuperSpeed PHY, UTMI+MDIO). There are no direct references to the strings in
refs.jsonl (format strings of debug output) — the driver functions and the MMIO base are not
localized. The DWC2 hypothesis is WEAKENED (usb30regs = a USB3 controller;
there is no ready dwc3 model in QEMU). For live USB, path 5a remains.

## EM-7. Static searches P1–P8 (session results)

- SPS/SAR: there are no SPS bytes in the EG; the SPS size follows from 0x24070e00 (S60),
  i.e. the SPS is generated by the HARDWARE encoder. A CPU search for the SPS
  writer is unpromising; SAR 21:25 — a task at the encoder register level
  (camera, P-class). There are no direct xrefs to the templates at 0x1063ed8c
  (data, not code anchors).
- The final scale 2236→2160: diffexec (E:\new reports/server-research/c,
  1183 functions) — only 0x101271c4/0x10127b68 depend on the width within
  3 call levels; the deeper search is postponed (it requires a multi-hour run),
  the candidates for camera verification are in the P1 terms of reference.
- The sibling response register 0x2017f8c0/f8c4 and the IRQ number of the 0x2016
  block — new static targets for the next session (see EM-1).

## Additional research (at the user's request): GitHub practices, z5mod

A GitHub survey of "nikon" (pages 1–2, assistant 1 of 3; the others in progress):
significant NEW repositories — LuoStickmin/D750-QEMU (an EXPEED 4 QEMU machine:
LCD framebuffer→PPM, a bitrate patch, strict catch-all), chen001-design/
nikon-z50-downloads ("Z50 Lab r10.1" — our exact C2.60: a builder of
EG163060.BIN, 8 SND slots of SD 48 kHz/16-bit/stereo — the Z50 audio path
exists on the hardware), youyli03/z5mod (MIT, cloned into upstream/z5mod),
Pinksert/D300-emulator-analysis (methodology: eliminating spin-polls
by forcibly setting the ready bit — the same technique as T10).

### z5mod → direct evidence for EM-1 (Z5 = the same EXPEED 6/T-Kernel)

1. **SVC ABI (camera-verified)**: the service calls are made from ARM state,
   `ip = 0x80<fno><parcnt>00`, `svc #6`; examples of literals: CRE_TSK
   0x80010100, STA_TSK 0x80030200, SND_MBX 0x80340200. The direct wrappers
   0x10035xxx in our EG are exactly these stubs.
2. **Audio engine (camera-verified)**: service 0x4314xxxx, opcodes
   0x43140016 close / 0x43140017 open / 0x43140014 format / 0x4314001A
   prepare ×2 / 0x43140015 start (argument 0x1023E01D on the Z5); the clip
   descriptor — 4 words in RAM (0xC1805A10 on the Z5); format 48 kHz/16-bit/stereo;
   a pace of ~20 ms between messages; task priority 0x30.
3. **Cross-hits in OUR Z50 EG**: the literals 0x43140015 @ 0x100e5f44 and
   0x102134d8, 0x43140016 @ 0x10213040, 0x43140017 @ 0x10217a68; the pointer
   0xC1805A10 @ 0x100d88ec — the Z50 audio service/driver in the same regions
   (0x101c88xx AudioApplicationService.c + 0x10213xxx/0x10217xxx), i.e.
   the 0x431x service family (like the ISP 0x43100008/9) serves SOUND.
   The "0x2016 = AUDIO_IF" hypothesis has strengthened: the main blocker (the IRQ number) —
   the next step.

### A concrete plan for the next step (the IRQ of the 0x2016 block)

1. In the QEMU run lv-step39, log the writes to GICD_ISENABLER
   (0x2c001100+, the GIC at 0x2c000000): the bits enabled by the firmware BEFORE
   the wait for the 0x101731ca event are candidates for the IRQ number of the
   block (intersect with the name table: AUDIO_IF_0/1).
2. Check the tail of the ISR 0x10268efc (0x10268f9a+): if it calls
   0x10173186 (set-event), the chain "IRQ → ISR → event" closes.
3. Upon confirmation: T10 gets an opt-in delivery of this IRQ (with a hypothesis
   mark) — the 0x101731ca event will complete, the sibling commands will pass,
   and the codec configuration will flow.

### The tail of the ISR 0x10268efc (an addition to the IRQ plan)

0x10268f9a..0x10268fca: the ISR sets the bits 0x800000/0x1000000 in the status word
[r5] and calls 0x10173180 with the arguments (obj, 0x10) and (obj, 1) — a neighbor
of 0x10173186 (set-event from FUN_102696b6), i.e. the ISR DOES signal
events. The chain "IRQ of the block → ISR → the 0x101731ca event" is confirmed statically;
only the IRQ number is missing (the GIC probe plan above).

### GitHub survey, assistant 2 (pages 3–4) — taken into account

- **Aristyo2006/z50-HighBitrate** — our C2.60: the EG bitrate table
  0x106459CC (entries of 0x1C B, max/avg at +0x14, even rows 0–14),
  validation of the native getter in Unicorn — the same practice as ours.
- **s3lemming/z9-firmware-patch** — a behavioral specification of the audio engine
  Nikon: 64 callback registrations, a PCM cache of 20 per boot, cycle budgets
  C15 50 ms / C30 40 ms, WAV 48 kHz/stereo/16-bit ≤1.5 s — the TIMINGS for the
  interrupt cadence of our 0x2016 model.
- **WonderLantern/z7-qemu** (cloned into upstream/z7-qemu) —
  capture_drain_pending/z7_capture_maybe_drained (EOS survives any
  order of TG-stop/DMA-drain), image_drain_timer with a bitmask of requests,
  LCD scanout — a reference for the "frames are flowing" phase.
- **XinmiaoZhao/NikonFirmwarePatch** (343★, Z8 C3.11) — a systematic map
  of open-gate (FX 8.3K 3:2 N-RAW framing), ProRes tiers, calibrated
  log matrices — the reference for organizing video patches.
- **PuzzleFF/nikon-z-region-unlock** — the EXPEED 6 USB service-mode protocol
  (pyusb, VID 04B0, read/stage/commit of a ~131 KB config block) — the
  service endpoint semantics for EM-5b.
- Negative result: there are NO public SC2A11/Milbeaut audio MMIO documents on
  GitHub — the identification of 0x2016 remains our novelty.

### GIC probes of the IRQ number (steps 40/41) and the verdict

- Step 40 (dumps of GICD_ISER0..9/ISPR at the end of the run, model vs control):
  the sets of enabled IRQs are **identical** (0–15, 29, 33, 35–39, 42, 48, 54–63,
  65–69, 78–94, 96–118, 120–122), pending is empty — the block is enabled BEFORE
  the runs diverge, the number cannot be differentiated this way.
- Step 41 (a dump of kernel RAM 0xc1800000+0x20000, a search for 0x10268efd/efc):
  there is NO pointer to the ISR in the first 128 KB of the kernel area — the
  registration does not store the address directly (a computed index/stub).
- There are no direct GICD_SGIR (0x2c000f00) literals in the EG.
- **A hypothesis from z72-qemu (JKWTCN)**: their "unrecoverable" doorbell line
  turned out to be a GIC SGI (a write to GICD+0xF00 from another core/engine) — no
  peripheral line releases the wait. Our case is structurally similar (the doorbells
  0x101ab99c/ac, the wait for the 0x101731ca event). Practical conclusion: do
  NOT look for a single IRQ number, but keep the T10 path via intercepting the
  polled status (already implemented: the ack registers) — z8-qemu does the
  same (audio-tx: intercepting a status read instead of an IRQ). Further: model
  the event delivery directly into the 0x10173186 object (set-event) with an
  explicit [HYP] mark, OR take a dump of the GICD_SGIR activity at runtime
  (a log of the kernel's requests).

### GitHub survey, assistant 3 (page 5 + practices) — the main points

- **nightglasses/z7ii-qemu**: exiu.c (a 16-input secondary IRQ controller:
  mask/pending/W1C/polarity, cascaded into the GIC) and events.c (a 0x48 block
  of "3 causes": enables/pending/ones-preserve-write, combinational IRQ,
  publish-GPIO) — the standards for T10 development; audio.c at the addresses
  0x2c080100/0x2c080200 (AUCR08/AUMD0c/AUCC14/AUDP18/AUDMA2CTL40/
  AUDMISAMPLE44/AUDMOSAMPLE48, AUST W0C underflow) — a DIFFERENT base, but
  the same channel architecture.
- **WonderLantern/z8-qemu nikon-z8-audio-tx.h**: PCM delivery via DMA
  without an IRQ — 24 peripheral channels, strict descriptor validation, the status
  is returned by intercepting ONE read (0x0e20011c) — a confirmation
  of our ack approach.
- **GoPro GP1 = SC2000a (Milbeaut M10V) full map**: at 0x20100000–
  0x20200000 it is EMPTY → our block 0x2016/0x2017f8 is EXPEED-private,
  the map does not exist publicly (the novelty is confirmed);
  the family's USB3 = Synopsys DWC3 (0x19c00000 on the GP1) — a candidate for
  EM-5b: if EXPEED 6 kept the IP, we look for the base in the EG.
- **OpenIPC/qemu-bench**: regbank stubs for undocumented blocks +
  per-channel cascaded intc + recovering register maps by diffing
  live snapshots (554 changes) and by executing vendor HALs in Unicorn.
- **new-Beginner/z62-qemu**: the "data contract" — returning from a wait is not
  equal to success: configuration → a real input → a DMA write → hardware
  completion → consumption by the firmware (our honest-model rule).
  Spresense cxd56_nxaudio: 8 input channels + ack by a status write —
  a design reference for our 7-slot manager.
- fdkevin0/NikonFirmwarePatch removed; the canonical Z8 builder —
  XinmiaoZhao/NikonFirmwarePatch (open-gate N-RAW 3:2).
