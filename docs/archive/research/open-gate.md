# Nikon Z50: the code map and the path to open gate

[Русская версия](open-gate.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\OPEN-GATE-RU.md.

## Current: S15 / S16-r1, 31.10.2026

[New report, firmware and checks](open-gate-s16.md). A working open gate does not exist yet, but the new EG changes are implemented: S15 reconciles the full area in six capture packets, S16-r1 adds an independent choice of the stock ISP row for FHD with type 3. Still remaining: the statistics, the route to the encoder, the size/aspect ratio of the output video and the hardware verification. The final build is `output/open-gate-s16-r1/EG1630SG.BIN`, SHA-256 `aeb9739c8e54e5fe7f90cfbc412ac7b9e0a5d221d336edf72193f9dd8cb9e70a`. S13/S14 are preserved. S16 without `r1` was rejected by the native photo LV test.

Below is the historical log. The claim of steps 36–37 that further changes are impossible before a full QEMU hardware model is not proven by these experiments. They establish the limitation of one specific scenario with fixtures. The TG-ready of step 34 was not re-implemented; the hardware dependency map remains useful.

## Summary as of 30.10.2026 (read first)

**There is no finished firmware with open gate.** The Z50 sensor in video currently reads only the 16:9 strip; the code that sets the row count for the sensor (the readout window) has not been found yet. Everything below is preparation for that. Details for steps 1–19 are further in this file.

### What has been done

| Area | Result | Where |
|---|---|---|
| How 4K video is arranged | sensor **5600×3174** → resize ×5/7 → 4000×2268 → crop 3976×2236 → encoder 3840×2160 | steps 10–11 |
| Readout types | selector `0x1010160a` (4K=8, 1080p=9, photo LV=3); the geometry of all types captured by executing stock code | step 10, [`emulator/readout_geometry_lab.py`](../../../workspace-2026-12-16/emulator/readout_geometry_lab.py) |
| Photo LV — already full-height 3:2 | type 3: 1864×1242 (1/3 on both axes) | step 10 |
| Tables that will have to be edited | sensor output modes `0xc188ebfc`, ISP stages `0xc18fa7b0`, scale rows `0x1136e8b0`, geometry `0x1017fc28/fc94/fd1c`, encoder registers `0x24070000` | steps 10–11 |
| EXPEED 6 block map | SIF `0x2b000000`, serial channels `0x2c0a0000+ch·0x100` (6/8 — candidates for the sensor), `0x2c080000`, TG/sequences `0x20060000…0x20065xxx`, RAW/IDMAC `0x20068000` | steps 9, 14, 19 |
| Experimental firmware **S14** | 1080p uses readout type 3 (2 bytes on top of S13); checks whether the type controls the sensor. **Not verified on the camera** | step 13, `output/install-safe/INSTALL-RU.md` |
| The 4K-level 3:2 budget | 3728 rows at 24/25p — no more pixels/s than 4K30 now; an H.264 5.1 encoder allows 3600×2400@25p | step 11 |
| Z7 C3.80 firmware and the Z7→Z50 mapping | the official file (local), [`tools/extract_z7.py`](../../../workspace-2026-12-16/tools/extract_z7.py), [`tools/find_homologs_z7.py`](../../../workspace-2026-12-16/tools/find_homologs_z7.py), [`tools/map_constants_z7.py`](../../../workspace-2026-12-16/tools/map_constants_z7.py) | steps 14–15 |
| Emulator: NOR flash model | `Z50_NOR_FLASH=1` in [`emulator/prepare_z50.py`](../../../workspace-2026-12-16/emulator/prepare_z50.py) (CFI, buffered write, erase) | step 15 |
| Emulator: live view startup | the recipe [`emulator/lv_assist_probe.py`](../../../workspace-2026-12-16/emulator/lv_assist_probe.py); removed one by one: the `0x3400` wait, the LV ban `0x2`, the wrong power mode; capture began to be configured (TG, RAW/IDMAC, channel 8) | steps 8, 15–19 |
| Emulator: the sensor version and the MCU dialog | the version check `0x1012060c` (expects 0x23, fixture bytes `02 30` at `ptr+0xe0014`) passed; MCU family-1 (requests 1/8/10/12) answered in full; the MCU serial line (GPIO `0x04282014` bit 6) held at rest; the StartLV failure code shifted 0x1e → 0x1c | step 20 |
| Emulator: the live view rollback mechanism | the instant op-4/5 response → notification `0x04150004` → shim `0x1020501d` → "mode 0"; the op-4 gate `0x101432fe` passes natively; the "CapStWD" watchdog `0xc23879b0`; the queue `0xc2387fbc`/dispatcher `0x1005fd88` | steps 22–23 |
| Emulator: byte `0xc23879b1` — the real-path switch | the byte +1 = 1 fixture makes the PREPRO crash deterministic and steers op-0 into the real capture setup (bypassing the "instant response"); the first real-path gap is the resource buffer system (table `0xc261edbc`, pools `0xc1f1dbe4`, resource 0x29) | step 24 |
| Emulator: the PREPRO exception eliminated, the real path reached | the resource 0x29 pool registered natively `0x100e4c88(0x1136a49c, 0x29)` (config from the fixed-pool table `0x11369b48`, region 0x8a450800/0x402000); the PREPRO buffer 0xc2b4d910 is allocated, correction tables are built; the real path stops at op-0x13×2 — waiting for the capture engines | step 25 |
| Emulator: the op-0x13 driver decoded | dispatcher by the `[+9]` byte of the request item: type 0 → "request 3" → `0x04150003` → mode 2 (rollback); type 2 → class 2/3 → take slot 10 (`0xc23874fc+40`) → empty in the emulator → stop; the slot 10 writer is wrapper `0x10143c98` (receiver + tail op-9) | step 26 |
| Emulator: slot 10 → the continuation starts | seeding slot 10 with the native value 0x101fcd41: driver case 2 ran (counters, semaphore, configuration loop), the continuation 0x10140f0c started as an event handler (mechanism `0x10082c50`/`0x10172e60`); further on — only RAW/MIPU/ISP/TG engine models; no software blockers remain | step 27 |
| Capture machine map | 43 wrappers "slot N → op M", API table `0x10147b18…0x10147cae` with pools `0x10147d54–84`, chain mechanism = receivers in slots (data-driven, stage pointers in request fields); slot 10 = op-10 start (API `0x10147bf8`); blueprint in [`research/slot-map-step28.md`](slot-map-step28.md) | step 28 |
| Trace of slot writes in the real path | exactly 2 writes per run: slot 3 (mode 1 → op-0) and slot 12; **slot 10 is never filled** — the op-10 stage does not start; the remaining gap = the stage-sequence level of the UI thread, not single functions | step 29 |
| **The real path programs the capture** | 6799 writes into the serial engine (commands to the sensor via FIFO `0x2c0a0000`, the sensor version string "20 6.0.00 Z05" visible in the stream), TG 3454, RAW/IDMAC 1028, IRQ regions; **diff 1080p vs 4K: FIFO and registers identical** — the stream = sensor initialization, the readout window comes later (the op-9/10+ stage) | step 30 |
| Capture register model in QEMU | `Z50_CAPTURE_TRACE=1`: writes-only tracing of the TG/RAW/IRQ blocks; holding values caused a boot regression (TG polling `0x20022300` — self-clearing status); writes-only is clean, the real path works | step 31 |
| "3:2 without real video" paths | compared: photo burst, time-lapse, HDMI, USB live view (~1024 px), video from type 3, 4K class | steps 12, 16 |

### Where we are

In the emulator, completed: the sensor version check (0x23), the whole MCU family-1 dialog,
the MCU serial line; the capture service reaches the live view request 0xb. Steps 22–23
traced the startup **down to the instruction**: the activation op-4 passes the gate `0x101432fe`
successfully (0x1a0b = 1), the flag barrier `0x1013c876` sends the "result of request 5"
(the "activation ready" signal), then calls op-5 as the stock firmware does, and op-5 through
the dispatcher jump pad `0x1007590c` delivers the "result of request 4" → trampoline
`0x101fcf6e` → shim `0x1020501c` → executor(mode 0) → rollback → StartLV 0x1e.
The transition table is stock data, the same on the camera; hence the camera survives
because **the mode-change gate `0x101fb1ca` discards the mode 0 request when the byte
`0xc23879b0+1 != 0`**, and in the emulator nobody raises this byte
(the writers are found, they stay silent in the run). Step 24: find the driver of byte +1
(subscribers `0x410005b`, the machine `[x+0xc]==5`, the shooting UI path). There are still
no commands to the sensor (channels 6/8) — they will appear after the rollback is passed.

### What remains for open gate (in order)

1. **Emulator:** untangle the capture startup chain: the sub-action `0x101f5e78(4)`
   (notification 0x61 → bit 2 of group `0xc23877a4`), the following sub-actions; restore
   honest delivery of event 0x12 (MCU response 13 → `0x101f688e`); then the RAW/MIPU engine
   responses, the RAW drain, the TG pulses (cross-checked with z7-qemu: IRQ99 `0x20380024`,
   IRQ102 `0x20100020`, `0x014a0000`) until data appears in channels 6/8.
2. **Find the commands to the sensor:** traces of channels 6/8, `0x2c080000`, TG for 4K/1080p/S14;
   isolate the words that set the row count/window. Check whether the sequences lie
   in flash memory outside the EG (like the resource bank `0x38` of the Z7).
3. **Camera:** check S14 per the protocol (whether the 1080p field of view changes).
4. **3:2 video at 1080p level** (if type 3 controls the readout): reconcile the ISP stages,
   the encoder size, the video tables, the timings/files, MOV.
5. **3:2 video at 4K level:** a new sensor mode at 3728 rows (from step 2), the ISP resize
   row (≈4000×2663), the geometry/statistics tables, an encoder at ~3600×2400@24/25p, the container.
6. **Verification on the camera** of every step; record hardware results separately from emulation.

### How to reproduce

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython emulator/readout_geometry_lab.py --output reports/readout-geometry-repeat.json
& $nikonPython emulator/lv_assist_probe.py --init-image-memory --output reports/lv-assist-repeat.json --trace-mmio --seconds 6 --device-env Z50_EXMCU_SYSTEM_R8=echo --device-env Z50_EXMCU_SERIAL_IDLE_TEST=1
& $nikonPython -m unittest discover -s emulator -p 'test_*.py'
```

QEMU after generator edits: [`emulator/prepare_z50.py`](../../../workspace-2026-12-16/emulator/prepare_z50.py), then [`emulator/build-windows.sh`](../../../workspace-2026-12-16/emulator/build-windows.sh)
(see [`emulator/README-RU.md`](../../../workspace-2026-12-16/README-RU.md)). The stock (`57e834fa…`) and S13 (`b3cb6829…`) firmwares
are unchanged; S14 (`44bd4e23…`) is a separate file.

---

## Step-by-step log

Research state: **30.10.2026**. There is no installable build with open gate yet.
Neither the reading of the full sensor height in video nor the encoding of such a frame
is proven. In this work the source of the readiness `0x3400` was found and verified; with an
explicitly supplied KeptData response CAPST exits the loop and performs the deferred mode
request. Steps 9–19 are below; the brief summary is at the top of the file.

## Where to read the code

- The general index of C and disassembly (document not included):
  160 exports, 158 distinct **SHA-256/address** pairs. This is an index of the entire
  existing export of the target, not a decoding of the whole firmware. The number of
  unidentified functions is unknown.
- The machine-readable atlas (document not included): provenance, Ghidra warnings,
  call candidates and links to evidence.
- Function annotations (document not included): a dictionary for further additions.
- Commented pseudocode of the capture readiness (document not included):
  the event values, the fields of the two data sections, the error/readiness branches
  and the CAPST wait.
- The new Ghidra export (document not included):
  19 functions and entries, including the Thumb→ARM transition of the flags service.
- Related recording constraints (document not included): the source tables
  and addresses. Correction: the actual quality menu input is `0xb04`, while `0x151c` is
  a derived property; the description of `menu_property_151c` in the old JSON is historical.

All addresses refer to the **decoded EG**, loaded at `0x10020000`.
A Thumb pointer has bit 0 set; the instruction address in reports is usually even.

| Entry | SHA-256 |
|---|---|
| stock `firmware/extracted/z50-eg-stock.bin` | `57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1` |
| S13 `output/install-safe/EG1630SD.BIN` | `b3cb6829f6d1b2f3236670922fffa1247a903ead44d0ce08c89856dc6cdeb894` |

The hashes are computed over the files. The hardware confirmation of S13 from [AGENTS.md](../../../AGENTS.md) concerns the
High/Normal/Low menu and the recording of those variants, **not open gate**.

## What has been established about CAPST

The function entry is **`0x101e500e`, not `0x101e5010`**. Before PUSH there is a required
load of the event base. A search at `0x101e5010` gave an empty result; for the correct
Thumb pointer `0x101e500f` a reference `0x101e5200` was found.

This is `DataServiceKeptData.c`, the name preserved in ROM. At initialization
`0x101e50dc → 0x10068a6c` registers the handler in `0xc18fb598`.
During boot `0x100689c8(2)` binds the callbacks to the KeptData service.
The registry `0x11367e7c` contains family `0x10`, handler `0x1008e93b` and
the codec interface `0x10242571`. This is a branch separate from the system family 1
with unanswered requests 8 and 10. The real MCU exchange was not traced.

```mermaid
flowchart TD
    A["KeptData: body id 1, 240 bytes"] --> B["0x10242608: decoder"]
    B --> C["type 3 → 0x1008e93a"]
    C --> D["0x10068996: event 0x03020001"]
    D -->|"body[4] = 1"| E["0x03020005: two data sections"]
    E --> F["0x03020008: readiness"]
    F --> G["0x101e500e → 0x10172710: 0x3400 := 1"]
    G --> H["CAPST exits via 0x101fe9ae"]
    D -->|"body[4] != 1"| I["0x03020007: error flag 0x100"]
```

The decoder copies 232 bytes from `body+8`. The dispatcher interprets the header as
the offsets and lengths of the two sections. The client passes the sections to the DataService
`0x32/0x33`. The readiness notification follows the client call, without checking its result.
Therefore even `0x3400=1` does not prove the correctness of the stored data or calibration.

In the test the data is synthetic, the section lengths are zero. The debugger calls the stock
decoder and dispatcher; SPI, the MCU and the physically stored data are not modeled by this.
There is no direct debugger write to `0x3400` in these runs.

| Check | Observation | Limit of the conclusion |
|---|---|---|
| Negative response, QEMU (document not included) | `0x03020007`; the `0x3400` getter returns 0 | CAPST is not released by this response |
| Positive response, QEMU (document not included) | `0x03020005`, `0x03020008`; setter `0x3400=1`; PC `0x101fe9ae` | The former loop was passed |
| Response + the former APPCTL fixture (document not included) | `0x10201516` executed, StartCameraLiveView returns `0x1e` | The queue works, live view did not start |
| Stacks after these actions (document not included) | CAPST waits for an event; candidates `0x101731c7/0x10172e2b` | These are stack words, not a full unwinding of calls |
| Mode request stages (document not included) | The state machine `0xc2387d10` passed the chain of stages up to `0x10201328`; then the main fields were zeroed | The cause of the unfinished power transition is not proven yet |

In the last run the stage calls observed were:
`0x10201456 → 0x10201422 → 0x10201402 → 0x102013e2 → 0x102013ac →
0x1020139e → 0x10201374 → 0x10201362 → 0x1020134c → 0x10201328`.
The common executor is `0x101fa654`, stage selection is `0x1020146e`.
The LV ban mask `0xc181b368` remained 2. This is the next concrete
boundary of the research, not a reason to re-trace the `0x3400` wait.

Two early runs produced **emulation errors**, not a camera failure:
`kept-data-qemu-negative.json` — the selected CPU 02 context was not reached;
`kept-data-qemu-negative-cpu1.json` — the output pointer was mistakenly directed into ROM,
then the exception handler tried to write into unmodeled flash.
Fixed by using CPU 01 and an output pointer inside a temporary RAM buffer.
The old reports are preserved. In the following five QEMU runs `emulation_error` is absent.

## What needs to be connected for open gate

| Area | Known | What still to prove |
|---|---|---|
| Menu and mode resolution | `0xb04 → 0x1014cdb6 → 0x151c`, the size/FPS parameters `0x151f/0x1521` | A separate consistent 3:2 mode; do not remove the forced 1 in 4K |
| Recording configuration | `0x10255532`, the difference menu HIGH=1/native HIGH=0 | The size/FPS/quality of the new mode are consistent |
| Capture control | 13 modes; `0x1041834c`, the field `+0x1d9` of the collector `0x103387de` | The recipient that actually programs the sensor |
| Sensor and SIF/TG | Tables of the full area and 16:9 exist | The full height is read continuously at the chosen FPS; the real register protocol |
| ISP and DMA | Geometric tables, services, MMIO candidates | The source window, scaling, stride, the buffer sizes/count and frame completion |
| Encoder | The rows `0x106459cc`, `0x10276b42/0x10276bec`, service `0x10292d32` | Support of the new geometry and real completion of encoding |
| Timing and files | `0x1026ee8e`, `0x1026ee52`, start `0x1026cb6e` | The new mode indexes all tables correctly and passes the boundaries |
| MOV/MP4 | `0x10277d18`, MOVFS and further services | Correct SPS, container geometry, timestamps, decodable frames |

The working definition of the goal: video with the full sensor field of view in height and
3:2 proportions, if necessary with a reduced output frame. This does not
necessarily mean recording each of the 5568×3712 effective pixels to a file.
Changing only the encoder size may stretch the old 16:9 window.

The preliminary candidate **3456×2304, up to 30p** fits only within the
H.264 Level 5.1 limits on frame/macroblock rate: 31,104 and 933,120 MB/s against
36,864 and 983,040. The values are checked against the [FFmpeg table](https://www.ffmpeg.org/doxygen/8.0/h264__levels_8c_source.html)
for [H.264](https://www.itu.int/rec/t-rec-h.264). This is a calculation, not a proven
capability of EXPEED, the sensor, the buffers or the encoder profile. The native output 5568×3712
at the same level already fails on the macroblock count per frame.

## How to use Ghidra and the alternatives

For the current project it makes sense to keep Ghidra as the main tool:
there is a reproducible import, scatter RAM, addresses and hardware-verified old patches.
It supports [headless scripts](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/RuntimeScripts/support/analyzeHeadlessREADME.md)
and [analysis/decompilation tuning](https://ghidra.re/ghidra_docs/GhidraClass/Advanced/improvingDisassemblyAndDecompilation.pdf).
My assessment: right now precise boundaries, types and traces will give more than replacing the tool.

A real example: the first KeptData exports contained an erroneously huge C block
with `halt_baddata`. For version v4 the Thumb wrapper `0x10036334` and
the ARM entry `0x10036338` of the flags service are explicitly marked; the warning about invalid instructions disappeared.
`Z50Inspect.java` got a recomputation of function bodies after all targets are declared.
The early exports are preserved but excluded from the current atlas.

IDA/Hex-Rays provides [ARM decompilation](https://docs.hex-rays.com/8.5/user-guide/decompiler/limit)
and a [microcode API](https://ida-domain.docs.hex-rays.com/ref/microcode/);
Binary Ninja — [several IL levels](https://dev-docs.binary.ninja/dev/bnil-overview.html)
and [type handling](https://docs.binary.ninja/guide/types/).
They can be used as an independent check of a difficult function. There has been no comparative
run of this firmware in them; there are no grounds to claim they are better here.
None of them will automatically restore the missing peripheral data,
original names or the physical capabilities of the sensor.

The annotation order: address and ISA → boundaries → calling convention → fields/units →
references/indirect calls → verification on stock code → the source of evidence.
An unverified field stays `unknown`, a hypothesis is marked separately.

## Reproduction and checks

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython emulator/kept_data_lab.py --output reports/kept-data-repeat.json
& $nikonPython -m unittest discover -s emulator -p test_kept_data_lab.py -v
& $nikonPython -m unittest discover -s emulator -p test_recording_lab.py -v
./tools/decompile_z50.ps1 -Output reports/ghidra-capture-ready-repeat -Targets tools/ghidra/capture-ready-targets.txt
& $nikonPython tools/build_firmware_atlas.py --output reports/firmware-atlas-repeat
```

The native test stand was run on stock and S13: stock (document not included),
S13 (document not included). On each: three parses up to the observable
callback, one rejection of an over-long packet, two stops at the service
boundary, one return without service; **0 emulation errors**. Service boundaries
do not count as successful initialization. Five new tests and 16 recording tests passed.

The stock/S13 recording test stand (document not included):
**0 rejected / 40 unknown_after_start_gate / 0 emulation_error**.
Ten stock modes and two quality request values were checked, not the new 3:2
and not all three items of S13. These 40 results do not prove recording.

An example of a positive QEMU probe (for the negative one, zero `body[4]` by replacing
the prefix with `0100000000000000`; do not overwrite the saved reports):

```powershell
$nikonPayload = '0100000001000000' + ('00' * 236)
& $nikonPython emulator/storage_probe.py `
  --device-env Z50_EXMCU_TEST_DEVICE=1 --device-env Z50_EXMCU_SYSTEM=1 `
  --point 0x101e500e --point 0x10068996 --point 0x101fe9ae `
  --call-with 0x10242608:S,0xf0,S+0xf0@01 --call-payload $nikonPayload `
  --call-with 0x1008e93a:0xc18da08c@01 `
  --call-with 0x10172412:0x3400,0,0@01 `
  --seconds 2 --call-wait 1 --task-stacks `
  --prefix kept-data-repeat --output reports/kept-data-qemu-repeat.json
```

`S+0xf0` is the place for the output pointer inside the saved temporary buffer.
The packet body is 240 bytes; four more bytes are reserved for the pointer. `--task-stacks`
reads address candidates from the stacks after the actions. All calls are recorded
as fixtures; the existing MCU hypotheses also remain in the log.

## Step 9: the capture service and SIF (statics, 30.10.2026, stock `57e834fa…`)

**The stage where the mode state machine stands.** `0x10201328` is not a "completion"
but a wait. It calls `0x10204d0e(obj, 1, 0x7fffffff, 0)`: if the byte `obj+0`
has bit 0 set, `obj[+0x14] & 0x7fffffff` is returned. A non-zero value → stage 4
and `obj[+0x18], obj[+0x1c] = 0, 0x2774`; zero → code 1 ("wait").
The previous stage `0x1020134c` sends the byte `obj+0x90` through
`0x10147abe → 0x1013b5fe` (a queue with handler `0x1013ae8d`) and returns 2.
Hence the state machine waits for a response to this request. Who sets the bit in `+0x14`
was not found. The units of `0x2774` (10100) are unknown. This is a conclusion from
disassembly, without a new trace.

**The service table.** reports/service-ids.json (document not included):
156 services from ROM `0x11e0a688`. For S13 the table matches
(service-ids-s13.json (document not included)). The generator is
`tools/dump_service_table.py`. Important for capture: CaptureSensorService `0x02020000`,
CaptureStateControlService `0x04110000`, FrontEndService `0x041a0000`,
ImageProcessDriver `0x41070000`, IpuDriver `0x41080000`, PpcDriver `0x41090000`,
SifDriver `0x410a0000`, ExsDriver `0x410b0000`, SifService `0x43010000`,
PipelineService `0x43090000`. Message ownership is determined by the high half:
for example, the live view request `0x04100060` belongs to PtpCommandService.

**FrontEndService.** Messages `0x041a00xx` load from literal pools in two areas:
`0x1020a000…0x1020d000` (next to the CaptureStateControl mode state machine,
the probable sender) and `0x100ac000…0x100bb000` (the probable implementation of the service).
The latter has no direct MMIO addresses: it is a top level above the drivers.
The direction of messages from literals alone is not proven.

**ISC — probably not readout.** Module `0x10219000…0x1021c000`: a task with the flags
`IscDvPwr/IscDvSwe/IscDvExS/IscDvMon/IscDvOut` (`0x1021afee`), the timers `TPISCYC1/2`,
a lot of floating-point computation; nearby there is the string ` not support ISC.`
Hypothesis: this is sensor clearing (frequency sweep). Then the module
is unrelated to open gate. The hypothesis is unverified; ISC is not finally
excluded from the candidate list.

**SIF (`0x2b000000…`).** ISR `0x1033030c` reads and clears the status `0x2b000008`,
passing the owner `0x410a0001` (SifDriver). The Ghidra export (document not included)
contains 24 entries `0x1033030c…0x10330f5a` and 12 calling functions `0x102a8fe0…0x102a9906`.
All exported SIF functions work with enable bits, masks and status
(`0x2b000000/04/08/0c/10`, the blocks by `_DAT_10330b5c/_DAT_10330b60/_DAT_10330fe8`).
**Among them there are no window registers, row counts or frame sizes.** The reads of the
register packet `0x2b2001d8…0x2b2001e8` (`0x10331358`) and `0x2b200200…0x2b20022c`
also look like status. Hence the conclusion: the readout geometry is set not by this
code but by another driver or by commands to the sensor itself. This narrows the search,
but does not find the window.

~~Correction to step 1: the earlier "`0x2c0a…`/`0x2c08…`" was not confirmed.~~ **Cancelled in
step 14:** `0x2c0a0000 + channel·0x100` — 11 serial channels (the Z50 descriptor table
in RAM `0xc1801ec4`), `0x2c080000` — a separate block. SIF is
`0x2b000000…`, not the serial channels.

The search scripts of this step (temporary, not in the project): references to strings and literals,
`movw/movt` pairs, ADR, BL targets. These are candidates, not an exhaustive list of references.

## Step 10: the readout type and its geometry (30.10.2026)

A search for geometry constants (`movw`/literals/modified immediates: 3128, 3144,
3712, 3728, 5568, 5600, 3918…) gave about 55 places
(the Ghidra export of 28 functions (document not included)).
False match: `0x102aae9a…` (`0xe74…0xea0`) — the H.264 encoder register
offsets with base `0x24070000` (written via `0x102bf612 → 0x102bed04`), called
from the codec service. This block will be useful for the encoder geometry, but not for the sensor.

**The readout type selector** `0x1010160a(state)` → the byte `state+0x1402`
(written by CaptureService: `0x10140d36`, `0x10145d36`, `0x10145f7a`). The area is taken
from `state+0x490`. The packet `{type, area, …}` for FrontEndService is assembled by `0x1007b1c6`.
Verified by executing stock code on a synthetic state
(stock (document not included), S13 (document not included),
the results are identical):

| Input (`[0]`=1 — video) | Type |
|---|---|
| `+0x491=2` (4K) | 8 |
| `+0x491=1` (1080p) | 9 |
| `+0x491=0` | 10 |
| `+0x492∈{0,1}` | 11 |
| the same at `[4]≠0` | 4 / 5 / 6 / 7 |
| `[0]=0` (photo) | 3 |
| `[1]≠0` | 14 |
| `[0x10]≠0` and `[0x2b90]≠0` | 12 |

The meaning of the field `[4]` is not established. Types 4/5 resemble live view video by size.

**Geometry by type** (the stock `0x1017fc28`, `0x1017fc94`, `0x1017fd1c`, table
`0x101016a2` → ROM `0x1136e8b0[type·0xa0 + area·0x20]`, 8 words):

| Type, area | Sensor area | Frame | Multipliers | Offset |
|---|---|---|---|---|
| 8 (4K), 2 | **5600×3174** | 3976×2236 | 5/7, 5/7 | (12,16) |
| 9/11 (1080p), 2 | **5600×1058** | 1856×1044 | 1/3 (pairs 1/1·1/3 and 1/3·1) | (5,7) |
| 3 (photo LV), 0 | **1864×1242** | 1388×926 | 1/4 (pairs 1/3 and 3/4) | (5,3) |
| 3, 2 | 1864×1242 | 1388×780 | the same | (5,76) |
| 0, 0 / 0, 2 | 5600×3728 | 5568×3712 / 5568×3128 | 1 | (16,8) / (16,300) |

These are coordinate conversion functions (AF, faces, frames), not sensor register writes.
Unproven hypothesis: the first pair of multipliers is the decimation at readout,
the second is the resize in the ISP. Under this hypothesis 4K reads the 16:9 strip of 3174 rows
from the sensor without decimation, 1080p — every third row of the 3174, photo LV — 1/3 on both axes
of the entire height 3728.

**What this means for open gate.**

- **1080-class 3:2 — the most realistic path.** Full-height 3:2
  readout at live view speed already exists (type 3, 1864×1242). One option is video
  from this readout (for example, 1620×1080 or 1864×1242 → encoder ≤ 1920 in width).
  Unverified: the frame rate of type 3 in video, the ISP→encoder path for 3:2, the encoder
  resolution, timings/files/MOV. Sharpness below 1080p: there the decimation is vertical only.
- **4K-class 3:2** requires a new 5600×3728 readout without decimation at video rate:
  17.5% more rows than 4K (3174). No such type exists in the tables. Types 0/0xc —
  full frames for photo, video rate is not proven for them. The sensor registers are needed.

Generator: [`emulator/readout_geometry_lab.py`](../../../workspace-2026-12-16/emulator/readout_geometry_lab.py), test [`emulator/test_readout_geometry_lab.py`](../../../workspace-2026-12-16/emulator/test_readout_geometry_lab.py).

## Step 11: the 4K path from ROM data and the 4K open gate budget (30.10.2026)

**The sensor output mode table** — ROM `0x11d9c210` → RAM `0xc188ebfc`
(scatter `0x11d0d614 → 0xc1800000`), header `0x0e8015c0` = 5568×3712,
11 entries of 15 words: `[W, H, flag, 0…, divisor, 6 grid fields]`.
Getter `0x101cedd8(i)`; the number is chosen by `0x10174ebc`:

| Entry | Size | When |
|---|---|---|
| 0–5 | 1864×1242 | photo LV, by frame rate |
| 6, 7 | **5600×3174** | 4K video (7 — at subindex 6) |
| 8, 9 | 5600×1058 | 1080p video |
| 10 | 5600×1058 | slow-motion shooting |

The consumers (`0x10174f48`, `0x10192e06`, `0x101cb58a`, `0x101cb6ae`, `0x101de7ea`)
divide the size by the block grid — this is statistics setup (exposure, white balance, AF),
not sensor programming (export (document not included)).
The adjacent table `0xc188ee90` (`0x101cedf2(i, j)`, 0x20 bytes each) — the windows of the same statistics.

**The ISP stage table** — ROM `0x11e07dc4` → RAM `0xc18fa7b0` (read by `0x100d27c8`),
entries `[input W,H, offset X/2, Y/2, output W,H, W,H]`:
LV 3:2 1398×932 → 1388×926; LV 16:9 1398×932 → 1388×780 (Y offset 76);
**4K 4000×2268 → 3976×2236 (offset 12,16)**; 1080p 1866×1058 → 1856×1044.

Hence the 4K path is now: **sensor 5600×3174 → resize ×5/7 → 4000×2268 →
crop 3976×2236 → encoder 3840×2160**. Found from data and consistent with the native
results of step 10; not observed on the camera.

The false matches of this step: `0x102bf7d0` (`0xa40…0xddc`) and `0x102aae9a`
(`0xe4c…0xea0`) — encoder registers `0x24070000`. EXS is USB (`ExsTopDriver.c`).
TL4 stands in the IRQ table next to PCIe. ISC — see step 9.
Sensor control by exclusion remains with the `SIO_0…SIO_10` ports (IRQ names
107–128) or I2C; the SIO driver is unnamed, its MMIO base not found.

**The 4K-level 3:2 budget** (a calculation, not a measurement):

| Mode | Rows | Pixels/s from the sensor | Relative to 4K30 |
|---|---|---|---|
| 4K 30p (now) | 3174 | 5600·3174·30 = 533 M | 1.00 |
| 3:2 30p | 3728 | 626 M | 1.175 |
| **3:2 25p** | 3728 | **522 M** | **0.98** |
| **3:2 24p** | 3728 | **501 M** | **0.94** |

By pixel throughput, 3:2 at 24/25p is no heavier than the current 4K30. The row time is unknown.
If the 4K mode fits 3174 rows into 33.3 ms, the same rows give 3728 rows
in ≤ 39.1 ms: less than a 25p frame (40 ms) and 24p (41.7 ms), and for 30p not guaranteed.
The full RAW photo readout time diverges across external sources
([Thom Hogan, zsystemuser](https://zsystemuser.com/z-mount-cameras/z-camera-articles/sensor-read-out-speeds.html):
24.6 ms in the search results, 46.6 ms in the page retelling for Z50/Z fc/Z50 II); this is a photo
mode, not video. A 4K rolling shutter figure for the Z50 was not found.

The H.264 Level 5.1 encoder: ≤ 36,864 MB/frame, ≤ 983,040 MB/s. 3840×2560 — 38,400 MB, does not pass.
**3600×2400** — 33,750 MB, at 25p 843,750 MB/s: passes; at 30p — 1,012,500, does not pass.
3456×2304 passes even at 30p. The 3600×2400 frame buffer is 4% larger than 3840×2160 —
the layout `0x10276b42` must be checked separately.

**What will have to be changed for 4K open gate** (in dependency order):

1. **Sensor: a 3728-row window instead of 3174.** The blocker. The code or data that
   translates readout type 8 into commands to the sensor was not found. Without them the rest is useless.
2. ISP: the resize row (`0xc18fa7b0`): input 4000×2663 (×5/7 of 5600×3728), crop,
   for example, 3976×2650 or fitted to the encoder.
3. New type/area: selector `0x1010160a`, geometry `0x1017fc28/fc94/fd1c`
   (constants in code), the scale row `0x1136e8b0`, the statistics entry `0xc188ebfc`.
4. Encoder: size, buffers `0x10276b42`, registers `0x24070000`, SPS, the MOV/MP4 container.
5. Video tables: the mode row `0x106459cc`, the mode number `0x1041834c`, timing and files,
   the menu. The already known contracts from `reports/video-map.json`.

Items 2–5 are EG patches with known addresses. Item 1 decides whether the project is possible at all.

## Step 12: all the paths to 3:2 together (30.10.2026)

A full-height 3:2 frame source already exists in the camera in three places: photo (5568×3712),
photo live view (type 3, 1864×1242) and interval shooting shots. Video currently takes
only the 16:9 strip (3174 rows). The paths differ in what has to be done.

| Path | Firmware | Real time | Sound | 3:2 resolution | Main constraint |
|---|---|---|---|---|---|
| A. Photo burst → stitching on a PC | not needed | no | separate recorder | up to 5568×3712 | ≤ 11 fps (Z50 spec) and the burst buffer; this is not 24/25p video |
| B. Time-lapse movie in 3:2 | a crop and encoder patch | no | no (that is how the mode is built) | ≤ ~3600×2400 (level 5.1) | not checked whether the mode takes 3:2 shots or the 16:9 strip |
| C. HDMI in photo mode → external recorder | not needed | yes | open question | ≈ 1620×1080 inside 1920×1080 | on-screen labels, the presence of sound and of a clean output are unverified |
| D. Video from the photo LV readout (type 3) | patches of the type, ISP, encoder, tables | yes | yes | ≈ 1864×1242 → ~1620×1080 | the frame rate of type 3 in video and the ISP → encoder path are unverified |
| E. 3:2 at 4K level | all the D patches + the 3728-row sensor window | yes | yes | up to ~3600×2400 @ 24/25p | the sensor programming code not found (step 11) |

**A — photo stitching.** Technically anything can be stitched (ffmpeg, sound — a separate
track with manual synchronization). But video needs ≥ 24 fps continuously. The Z50 by
spec shoots up to 11 fps, and the burst is limited by the buffer. The full sensor readout for
photo is 24.6…46.6 ms according to different retellings of one source, that is, the sensor itself would give
20–40 fps, but processing 20.9 MP JPEG/RAW in EXPEED 6 is limited to 11 fps. The C30/C15
modes exist on the Z50 II (a different processor); the Z50 does not have them; this is not transferable by firmware.
Result: the outcome would be an 11 fps frame-by-frame animation with pauses for buffer clearing, not open-gate video.
The mechanical shutter wears out in the process; the silent (electronic) mode is an option.

**B — time-lapse.** The camera already assembles a MOV from shots; there is no sound in this mode.
If the mode takes photos (3:2) and then crops them to 16:9, for a 3:2 time-lapse the sensor
does not need to be touched, only the crop/scale and the encoder geometry. This is the cheapest
firmware experiment with 3:2, but it does not give regular video.

**C — HDMI.** Photo live view is already full-height 3:2. If the Z50 outputs it over HDMI
without labels, an external recorder will give real-time 3:2 without firmware
(a picture with black bars inside 16:9, about 1080 rows). This is an assumption.

**D and E** are described in steps 10–11.

### Checks on the camera (without new firmware)

1. Time-lapse movie: does the shutter counter grow and is the shutter audible on every frame?
   Does the MOV frame contain what is above and below the 16:9 strip in the photo viewfinder?
2. HDMI in photo mode to a recorder or capture card: the signal format, whether there are labels
   (the DISP button), the picture proportions, whether there is sound.
3. H+ burst in silent mode, JPEG Basic: the actual fps and the number of frames before slowdown.

The results of these checks are user observations from the camera; they must not be replaced by model conclusions.

## Step 13: the experimental build S14 (30.10.2026)

`output/install-safe/EG1630SE.BIN` (SHA-256 `44bd4e23…`) = S13 + 2 bytes:
the selector `0x1010160a` in 1080p gives type 3 instead of 9/5. The step `S14` in `tools/build_safe.py`
verifies the bytes before the edit, the CRC and the reverse patch. Natively: 1080p → 3, 4K → 8
(report (document not included)); the S13 recording test stand = S14
(report (document not included)). Question to the camera: does the type number
lead to the sensor readout. Protocol — `output/install-safe/INSTALL-RU.md`, section S14.
The result on the camera is a separate user observation.

Why not "just change the numbers": the found tables with 3174 rows (statistics,
geometry, ISP) describe a frame that has already arrived; the sensor receives its mode
by other commands (probably row/timing registers), and this code was not found.
S14 checks whether the path to those commands starts with the type number.

## Step 14: what is useful in the WonderLantern projects (30.10.2026)

A GitHub code search by the user's link requires signing in; without signing in and across the
repositories "WonderLantern open gate" — 0 results. Open repositories (search "WonderLantern"):
`WonderLantern/WonderLantern-z6` (shutter sound, long exposures, frames; kernels from the card),
`ha1vk/wonder-lantern-z50-firmware` (shutter sound only), `tylermcm/WonderLanternZ7`,
`WonderLantern/z6-qemu`, `WonderLantern/z7-qemu`, `s3lemming/z9-qemu`.
**Open gate is implemented in none of them.**

The most useful is [z7-qemu](https://github.com/WonderLantern/z7-qemu) (locally
`upstream/z7-qemu`, the last commit on GitHub 28.10.2026): Z7 C3.80, EXPEED 6 like the Z50,
**photo live view brought up to RAW → ISP → LCD** with explicitly supplied startup
assistance (`tools/interactive.py`, `boot_shooting`). The protocol of the sensor itself is not modeled there either.

**The Z7 recipe (Z7 addresses, not Z50!):** image memory initialization, the power report
(`0x43090010`), the system state (`0x03040002`), power bit `0x200`, waiting for services;
disabling the MVD schedule in RAM; diagnostic settings `0x3dc/0x3dd`, an empty correction
table `0x29e`; **the KeptData notification `0x03020008`** (the same event as the Z50
`0x101e500e`, step 8); the shooting mode notification `0x05040016`; parameter `0x180c`;
the default calibration branch; the 2-byte sensor version; StartLV. In QEMU — the pair of EXMCU
capture GPIOs (request `0x65`, completion `0x54`, IRQ 65), TG pulses (IRQ 87).
Our jam (steps 7–9) is the same class of problem; the recipe sets the order, but the Z50
addresses must be searched anew (by their own rule: do not carry addresses over by family name).

**The EXPEED 6 block map according to the Z7 model, cross-checked against the Z50 code references:**

| Block (Z7) | Z50: where in the code |
|---|---|
| SIF `0x2b000000` | ISR `0x1033030c` (step 9) |
| Serial channels `0x2c0a0000+ch·0x100`; ch 0/1 MCU, ch 6/8 "configuration traffic", ch 9 LCD | RAM descriptors `0xc1801ec4+ch·0x60` (ROM `0x11d0f4d8`); ch 6 → `0xc1802104`, ch 8 → `0xc18021c4` |
| `0x2c080000` (not described in the Z7 model) | `0x100d7d80…0x100d88f0`, next to the TG code |
| TG/sequences `0x20063000…`, start/stop `0x200632d0…e4`, channel timings `0x200600c8…0x200602cc` | `0x20063000`: `0x100da100…`; `0x20060000`: `0x101173cc…` |
| `0x20062000…0x200625c8` (not described in the Z7; by appearance preprocessing) | setters `0x100d8918…0x100d9238` (export (document not included)), wrappers `0x100e4600…0x100e4d00`, users `0x100f8000…0x100fb900` |

**Where to look for commands to the sensor:** channels 6/8 (`0x2c0a0600`/`0x2c0a0800`) and the block
`0x2c080000` are the first candidates; the row count is still not found.

**The plan that follows from this:**
1. Carry over to the Z50 the startup assistance order from z7-qemu (searching for analogs by the events
   `0x03020008`, `0x05040016`, `0x43090010`, the parameters `0x3dc/0x3dd/0x29e/0x180c`).
2. Start photo live view in the QEMU Z50; log the writes into `0x2c0a0600/0800`,
   `0x2c080000`, `0x20060000…0x20064000`.
3. Compare 4K ↔ 1080p ↔ S14: the changed words are exactly "who sets the mode".
4. We cannot check the z7-qemu sources against the Z7 firmware: the Z7 firmware is not available locally.

## Step 15: carrying the live view startup over from z7-qemu (30.10.2026)

**The Z7 firmware.** With the user's permission the official `Z_7_0380.bin` was downloaded
(downloadcenter.nikonimglib.com, fw/558; SHA-256 `07cf1951…` matched `nikon-fw-key-tool`),
kept locally in `firmware/z7-download/`, not published. `tools/extract_z7.py`
decrypts it with the same decoder; the main module matched the z7-qemu reference
(`e6df1764…`, 33,052,088 bytes) → `firmware/extracted/z7-eg-stock.bin`.

**The Z7 → Z50 mapping.** `tools/find_homologs_z7.py` (the votes of unique
10-byte windows, report (document not included)) and `tools/map_constants_z7.py`
(ID translation by code locations, report (document not included)). An independent
check of the method: KeptData `0x101e2c4e → 0x101e500e` and the "waiting for services"
`0x1005cbf8 → 0x1005d136` matched the addresses found in steps 7–8 without the Z7.
False candidates with 1–2 votes were corrected manually from the disassembly:

| z7-qemu step | Z7 | Z50 | Check |
|---|---|---|---|
| bank 8 byte read / write | `0x101c9a2c` / `0x101c9a5e` | `0x101c3cdc` / `0x101c3cfc` | manually (the auto-candidate was an error) |
| property `0x180c` := 1 | thunk → `0x101d61ee` | `0x1041e100(0x1a0c, 1)` | ID by 4 code locations; the setter is known |
| default calibration | `0x10122912` | `0x101209b8` | pattern + literal `0xc18faf34` |
| "power report" `0x43090010` | `0x101f9cca` | `0x101acbbc` | **a semantic analog only** |
| shooting mode `0x05040016` | `0x1005d4c0` | `0x1005da10` | the same table (base `0x05040011`) |
| StartLV | `0x10521d84` | `0x10535f2c` | byte-by-byte, calls `0x101f7052` |
| power bit `0x200` | `0x101b493e` | `0x101acb5a`, structure `0xc1f94b84` | byte-by-byte |
| MVD schedule | `0xa18fb73c` | `0xc18fbee4` (16 period/phase pairs) | via the reader `0x102064d8` |

The setting numbers `0x3dc`, `0x3dd`, `0x29e`, `0x1021` are the same on the Z50; `0x180c` → `0x1a0c`.

**The NOR flash model (new in QEMU, optional `Z50_NOR_FLASH=1`).** Writing the settings
of bank 8 saves them to flash by the driver from RAM (`0xc29e0000`, a copy of ROM `0x11e0f040`):
autoselect `aa/55/90`, CFI `0x98`, buffered write `0x25…0x29`, erase `0x80…0x30`,
DQ7 polling. `prepare_z50.py` got exactly this protocol on the ranges
`0x10000000–0x1001ffff` and `0x12020000–0x13ffffff`; ID/CFI 64 MiB, sector 128 KiB,
instant completion — recorded hypotheses. Unknown cycles still
stop the emulation. Observation: the first wrong candidate erased three sectors
`0x12960000…` and wrote a text log there, simultaneously output to UART `0x2c090000`.
Without `Z50_NOR_FLASH` the behavior is the old one (regression (document not included)).

**The recipe result** ([`emulator/lv_assist_probe.py`](../../../workspace-2026-12-16/emulator/lv_assist_probe.py),
S13 (document not included)): 0 emulation errors; the capture readiness indicator
`APPCTL+0x2f8 = 3` — the condition z7-qemu waits for before StartLV — was reached on the Z50
(in one run without the power steps it was 0 — the result depends on the task order).
StartLV `0x10535f2c` returns 3: `StartCameraLiveView` waits 10 s and returns `0x1e`.
The LV ban `0xc181b368` remains `0x2`. **Live view is not started.**

Where the `0x2` is held: the mask setter `0x1005c7f4(obj, index, flag, bits)` (flag 0 —
clear). Direct calls clear bits only for indexes 1 and 2; the bit `0x2` of index 0
is set by the starting state via method `+0x88` (`0x1006b944`). The clearing call
of index 0 with bit 2 was not found, neither directly nor among the calls of `[vtable+0x88]` with constants.

## Step 16: the live view ban `0x2` cleared (30.10.2026)

**The structure.** `0x1005cf30(APPCTL, №, …)` switches the power state machine: `APPCTL+0x138` —
the state number, `+0x134` — the object from the table `0xc181b3e8` (the objects are in initialized
data; No.0 `0x1006b92a` starting, No.1 `0x1006ac4e`, No.2 `0x1006bc44`, No.3 `0x1006a96e`,
No.4 `0x1006af26`, No.5 `0x1006b878`, No.6 `0x1006a04c`, No.7 `0x1006ab40`, No.8 `0x1006a148`).
The state machine events (`0x10099ec8`) are received by the APPCTL method `+0x84` = `0x10058c08(obj, code, value)`;
at **code 1, value 0 and `+0x138 == 1`** it calls `0x1005c7f4(obj, 0, 0, 2)` — the only
found clearing of the bit `0x2` of index 0. State No.1 on entry sends (1, 0) only if
`fnA0() = (int8)APPCTL+0x2b0 ≠ 0` and `fnAC() & 3 == 3` (`APPCTL+0x2f8`, the readiness indicator —
the same condition z7-qemu waits for); otherwise it sends 4. The common method `+0x60` (`0x1009a206`)
in states No.0 and No.8 defers requests while the mask index 0 ≠ 0.

**The cause of the earlier jam — the fixture order.** `0x02000001` (`0x1005d136`) was sent earlier
than readiness appeared, so No.1 exited on event 4, and after KeptData the state machine sat in No.8
with the ban. In the `lv_assist_probe.py` recipe `0x02000001` was moved after all the readiness steps.

**Result** (trace (document not included), repeat (document not included)):
the mask `0xc181b368` = 0, the deferred request executor `0x1005ea8e` ran, no
emulation errors. `StartCameraLiveView` still waits and returns `0x1e`. The accesses to the capture
blocks (SIF `0x2b0000`, TG `0x2006xxxx`, channels 6/8, `0x2c0800`) are identical before and after clearing
the ban (the trace (document not included) against `lv-assist-v3`): this is initialization,
not programming of the live view mode. Live view is not started.

Also checked, and gave nothing new for the firmware work: the GitHub search "z30 nikon" (13 repositories;
besides the already used `wonder-lantern-z30` and `z30-qemu` — apps for recipes, photo
transfer and development), `terraseraph/nikon-remote`, `xtresno/nikon-z8-studio` (USB/PTP live view
~1024 px — a possible "3:2 without firmware" path, unverified on the first-generation Z50),
`YCX81/z8-qemu` (Z8, EXPEED 7; open gate in its task list is not implemented).

## Step 17: what StartCameraLiveView waits for (30.10.2026)

- `0x101f7052 → 0x101f5e78(3)`: sends a request to the module via the callback `+0x24`
  and waits for **bit 4** of the flag `0xc23877a4` for up to 10,000 ms; the bit is set by the response handler
  `0x101f7ffa(code, status)` (code 2 → bit 4). In the trace the handler is not called.
- The request goes `0x04100060 → 0x1005e1ea → APPCTL 0x04000000 → the `+0x60` of the current state`.
  After step 16 the power state machine is in **No.8** (`0x1006a148`), whose `+0x60` is the common
  `0x1009a206`: with a zero mask it defers nothing and **does not execute** the request
  (trace (document not included)). Live view is handled by the states with their own `+0x60`.
- No.8 corresponds to an unfinished capture mode change. The mode request `0x10201516`
  executes; the stage state machine `0xc2387d10` at `0x1020134c` sends the byte `+0x90 = 3`
  via `0x10147abe → 0x1013b5fe` (the callback `0x101fcd41` — the receiver of capture service
  messages); CaptureService `0x1013ae8c` accepts and passes it to the FrontEnd (`0x100758e4`) or
  defers it when busy. Stage `0x10201328` waits for a bit in `+0x14` with bit 0 of the byte `+0`;
  both are zero (dump (document not included)).
- The optional overlay models (`Z50_EXMCU_CAPTURE_SYNC_TEST`, `_NO_LENS`, `Z50_TG_PERIODIC_TEST`,
  `Z50_ISP_BOUNDARY_TEST`, `Z50_IMAGE_PROCESS_TEST` — hypotheses inherited from the Z30)
  are enabled together: TG pulses and the sending of the channel 10 sequence are present, the stage state
  machine received only `0x04150001` and keeps waiting (report (document not included)).
  No stops on unknown MMIO; the MCU requests 8/10 are still unanswered.

## Step 18: the mode change completes in the emulator (30.10.2026)

- `0x1013ae8c` (CaptureService) writes the callback into slot 1 (`0x100758e4`) and passes the
  request to `0x1013ae60`. A request byte ≥ 2 (ours is 3) **does not go to the FrontEnd**: it completes
  immediately with result 0 by the message `0x04150001` to `0x101fcd40`. Natively (Unicorn, the RTOS
  locks `0x10172f3e/44/5a` skipped and logged): `0x04150001` puts `0x50000001` into the queue
  `0xc2388568` and wakes the task with flag `0x4000` (`0xc23885bc`).
- The stage state machine `0xc2387d10`: executor `0x101fa654` calls the stage from `+0xc`;
  result 2 adds the stage bit (`+8`) to the expected ones (`+0x14`); `0x101fa682(obj, kind, bits, mask)`
  clears the arrived bits and restarts the executor.
- Trace (report (document not included), Ghidra (document not included)):
  `0x10201456 → 0x10201422 → 0x10201402 → 0x102013e2 → 0x102013ac → 0x1020139e →
  0x10201374 → 0x10201362 → 0x1020134c` (request 3, bit `0x100`) `→ 0x10201328`; response
  `0x101fa682(obj, 0x20, 0x100)`; repeat `0x10201328`; no stages further, the object is zeroed.
  **The mode change completes in the emulator**, but the power state machine remains in No.8, and
  `StartCameraLiveView` still returns `0x1e`.

## Step 19: the capture starts to be configured (30.10.2026)

**Why the state machine went to No.8.** The `{1,5}` live view request is handled by states No.1, No.4, No.7
(own `+0x60`: under the condition they send event 8 and return 1); No.2/3/5/6 write property `0x1b`;
No.8 has the common `+0x60`, and with a zero mask APPCTL simply answers with a refusal via `APPCTL+0x130`
(Ghidra (document not included), No.8 (document not included)).
No.8 is the main state (settings, events 5/7), not a "mode change".

**Where mode 3 comes from.** The mode request assembler `0x10099f5e` maps argument 0/1 → 0, 2 → 1,
3/4 → 3; CaptureService `0x1013ae60` for a byte ≥ 2 answers immediately without the FrontEnd (the mode without
capture). The power mode `+0x108` is computed by `0x1006bb7e` from the system report: at `msg[1]=0`,
`msg[0xc]&1`, `msg[0x14]=2` (or the word `+4 & 0x18` and `msg[0x14]=2`) — 1; at `msg[1]=1` and
`msg[0x14]≠1` — 3. The z7-qemu report on the Z50 gives 3 (dump (document not included)).

**Recipe changes** ([`emulator/lv_assist_probe.py`](../../../workspace-2026-12-16/emulator/lv_assist_probe.py), the hypotheses are marked in the code):
the system report with `msg[1]=0, msg[0xc]=1, msg[0x14]=2`; the notification `0x05040016` with argument
**0** instead of 2 from the Z7 (with 2 → request 3 and No.8; with 0 → No.2 and the capture startup,
comparison (document not included)/1 (document not included)); the overlay models
`Z50_EXMCU_CAPTURE_SYNC_TEST=1` (GPIO request `0x04282018` bit 8 → response `0x04282014` bit 7,
IRQ 65 after 100 µs) and `Z50_TG_PERIODIC_TEST=1`.

**Result** (trace (document not included), repeat (document not included)):
the power state machine in No.2, the live view module `0xc18c0e1c = 0x1b`, the response to the module `0x101f7ffa(0, 0x1b)`.
The capture synchronization worked; after it the firmware configures for the first time: the TG channel timings
`0x200600c8…0x200602cc`, the RAW/IDMAC engine `0x20068000…0x200682e0`, the block `0x20065400…0x20065524`,
the sequences `0x200632xx`; channel 8 `0x2c0a08xx` is configured (format `0x3b`, 8-bit words,
divisor `0x4c8`, threshold `0x808`), but **no data was transferred into channels 6/8**. The accesses to the capture
blocks: 276 against 106 without these changes. `StartCameraLiveView` still `0x1e`;
the MCU requests 8/10 unanswered; no stops on unknown MMIO.

## Step 20: the sensor version, the MCU dialog and the first link of the StartLV failure (30.10.2026)

**The sensor version check — a removed blocker.** The Z7 check `0x1012254a` (called from
the readiness aggregator `0x10178f2c`) has the homolog **`0x1012060c`** on the Z50 (13 votes,
the same literal `0xc18faf34`): `ptr = *(0xc18faf34+0x14)`, version = `(b[+0xe0014]<<4) | (b[+0xe0015]>>4)`
(on the Z7 — `+0xbe014`), **only 0x23 is accepted** (`<9` → error 0x400, otherwise 0x200).
The caller on the Z50 is `0x10109cf0` (next to `10109cd8_capture_power_start`). With erased
flash (`0x13e80000`, bank 0x3b) the version is 0xFF0 → refusal. The `ramwrite` fixture in
[`emulator/lv_assist_probe.py`](../../../workspace-2026-12-16/emulator/lv_assist_probe.py) writes the bytes `02 30` into the RAM copy at `ptr+0xe0014`
(ptr = `0xcaf7ed80` in the runs); this is the byte analog of the z7-qemu `sensor-version-fixture`
(`0470` at `+0xbe014`, 0x47 expected). The check is done: point `0x1012062c` with `r1=0x23`.

**The MCU family-1 dialog completed to the end** (model edits in [`emulator/prepare_z50.py`](../../../workspace-2026-12-16/emulator/prepare_z50.py)):
request 8 (5 bytes, selector via tbb `0x1024431c`) — response id 9, decoder `0x1024437e`
puts the mapped byte into `0xc18da465`, event 0xe; request 10 (8 bytes of flags) —
response id 0xb, decoder `0x1024440e`, event 0x10; request 12 (1 byte, boolean) —
response id 0xd of length 5, decoder `0x10244492` expects length 5, puts body[4] into
`0xc18da466`, event 0x12. Variables: `Z50_EXMCU_SYSTEM_R8=echo` (return the request
byte; the decoder restores the selector) and `Z50_EXMCU_SYSTEM_R12` (default 1).
In the `lv-ver23b`/`lv-serial23` runs the UNMODELED list is **empty**, the dialog passed three times
(selectors 0xa → 0x9 → 0x8); MCU channel traffic is visible for the first time: ch7 cmd5, ch9 cmd2,
ch17 cmd3, **ch10: command 1 (151 bytes) ×3, command 11 (151 bytes), 0x84, 0x13**.

**The MCU serial line.** EXMCUSRV accepts a bit stream: the receiver `0x102f9a8d`
(registered in `0x102f9b10` into the list `0xc1d891f4+0x20`, period 0x14) samples
GPIO `0x04282014` **bit 6** (descriptor `0xc1803534`) into the 64-bit shift `0xc180b1a0+0x18`
and triggers at ≥50 consecutive one-samples (the low word 0xFFFFFFFF and the low
18 bits of the high word all ones), calling the callback `0x102fe533`; clocking —
the bit-bang loop `0x101d927a/0x101d92b2` (bits 13/17 via `0x042811/0x042812`
set/clear, reads `0x2016c010`). The model `Z50_EXMCU_SERIAL_IDLE_TEST=1` holds bit 6
high (the hypothesis "line at rest"); in the run the shift register filled with ones,
the trigger flag set. The loop continues as a background service.

**The first link of the StartLV failure found.** `StartLV 0x10535f2c` → `0x101f7052` →
the action 3 handler **`0x101f7134`** (called from `0x10346774`/`0x10536862`):
returns 0x1e if the state byte `0xc18c0e1c+2` ≠ 2 or the busy byte `+5` ≠ 0.
The transition into state 2 is made by `0x101f688e` (unconditionally writes 2 and notifies 0x5c);
it is called by the event 0x12 handler — that is, the MCU response to request 12. Delivery
of event 0x12 was not observed in emulation (the response was queued, the flag `0xc18da466`
remained 0; the dispatcher table `0x101fb158` covers only ids 0…0xb), so
a **diagnostic** fixture `ramwrite:0xc18c0e1e:02` ("state := 2") was added,
marked in the recipe as a short-circuit of the hypothesis, not as a fix.

**Result** (lv-ver23 (document not included),
lv-ver23b (document not included), lv-serial23 (document not included),
lv-state2b (document not included)): with the state fixture the StartLV failure
shifted **0x1e → 0x1c**. 0x1c — the timeout of the sub-action `0x101f5e78(4)`: notification 0x61,
then waiting for bit 2 of the flag group `0xc23877a4` (10000 ticks) — a link of the asynchronous
capture startup chain (the FrontEnd involvement). The firmwares were not changed (S13
`b3cb6829…`, stock `57e834fa…`); the QEMU overlay was regenerated and rebuilt;
29 tests pass.

## Step 21: why the capture service rolls back from live view (30.10.2026)

**Tools.** [`emulator/storage_probe.py`](../../../workspace-2026-12-16/emulator/storage_probe.py) got the recipe steps `wait:SEC` (the firmware
runs freely, points are recorded) and `dump:ADDRESS:LENGTH` (a memory snapshot between steps).
`emulator/lv_assist_probe.py --honest-wait N` replaces the diagnostic write
`ramwrite:0xc18c0e1e:02` with a free run and captures APPCTL and `0xc18c0e1c` right before StartLV.

**Event 0x12 is delivered honestly, but later.** With `--honest-wait 30` the firmware itself calls
`0x101f688e` (from the dispatcher `0x101fb158`, event 2, value 0): `+3: 1 → 2`, `0x101f81aa(2)`,
notification 0x5c (lv-honest21 (document not included)). The diagnostic state fixture
is no longer needed.

**The response to 0x61 (statics).** `0x101f5e78(4)` sends `0x04100061`; `0x1005e1ea` turns it
into APPCTL `0x04000000 {2,5}` (0x60 → `{1,5}`, 0x61 → `{2,5}`). The state request handlers
(the `+0x5c` slot of the tables `0x11d28…`): No.2 `0x1006bc86` and No.3 `0x1006a9f2` answer `{2,5}`
with `0x101f7ffa(1, 0x1b)` → bit 2 of group `0xc23877a4`; No.0/No.8 have the common `0x1009a206`, which does not answer →
timeout 0x1c. Hence the 0x1c of the previous step: by StartLV the power state machine was in No.8.

**The rollback trace** (lv-honest21b (document not included),
c (document not included), d (document not included)). The state number is
the byte `APPCTL+0x138`, the switcher `0x1005cf30`. The sequence of capture service modes
(the byte `0xc23879b0`, executor `0x101fb53c` → check `0x101fb1ca` → `0x101fb350`):

1. mode 1 → mode 2; event 2 → `0x101f688e` (service := 2) → the power state machine No.2 → **No.3** (5, 0xb);
2. the No.3 entry → `0x10203d10` → into the queue `0x1020179e` → the request for **mode 0xb** (live view);
3. `0x101fb350(0xb)`: notification 0xa, timeout `0x13ec` in `0xc23879b0+0x10`, the
   CaptureService request `0x10147b4c` → `0x10143a44` → `0x10143628(4)`, then `(5)` →
   an **immediate** response `0x04150004` to `0x101fcd40`;
4. immediately after it — the request for **mode 0** (`0x101fb53c(0, 2)`) → event 0 → `0x101f68d4`
   (service := 0, notification 0x5c with value 0) → the power state machine No.3 → No.1 → No.8 → **No.0** (7).

By StartLV the service is again 0, the power state machine in the starting No.0, the LV ban `0x2` is in place again →
StartLV returns 0x1e. The FrontEnd step 0xb (`0x10143628`, the transition by the table `0x10075ac8`
from the byte `0xc18c05f8+1`) answers immediately without touching the sensor; its result and the choice of mode 0 —
the next link. There are still no commands to the sensor (channels 6/8).

## Step 22: the live view rollback mechanism found (30.10.2026, S13 `b3cb6829…`)

**The capture startup trace captured in full** (points on `0x101fb53c`/`0x101fb350`/`0x10143628`/
`0x101fcd40` in the honest `--honest-wait` run; reports `reports/lv-step22.json`,
`lv-step22-post.json`, `lv-step22-state.json`, decompilations `reports/ghidra-step22*`):

1. the request for **mode 1** → `0x101fb350(1)` registers the receiver `0x101fcd41`, places the
   FrontEnd request; the handler `0x10143628` performs **op 0** (state 0→1) and
   **op 0x13** (1→0x11); the result — the notification **`0x04150003`**;
2. the receiver `0x101fcd40` on `0x04150003` publishes the shim `0x10205027` → the request for
   **mode 2** (the 1→2 transition passed as stock);
3. the No.3 entry of the power state machine requests **mode 0xb** (argument 2): `0x101fb350(0xb)`
   writes the **watchdog** limit `0x13ec` into `0xc23879b0+0x10` and calls `0x10147b4c`
   (places the op-4 request; along the way, if `0xc18c065c==0`, also request 2 with value 1);
4. **op 4**: state `0x11` → by the RAM transition table `0xc18c09b0+state·20+op` →
   `0x0a`; case 0xa calls the completion gate `func_0x101432fe(0)`;
5. **op 5**: state `0xa` → the table gives `0x00`; case 0 (the old state `0xa`)
   sends "request 4" with value 0 — the notification **`0x04150004`** goes to the
   receiver right from `frontend_request_send` (BL `0x10143680`, LR `0x10143685`);
6. the receiver on `0x04150004` publishes the shim **`0x1020501d` = `0x1020501c`:**
   `movs r1,#2; mov r2,payload; movs r0,#0; b.w 0x101fb53c` — **executor(mode 0,
   arg 2)** — this is what rolls back live view. Then service := 0, the power state machine
   No.3→No.1→No.8→No.0, StartLV answers 0x1e.

**The meaning of the notifications:** `0x0415000N` — the FrontEnd "result of request N". The receiver
(`0x101fcd40`, decompilation in `reports/ghidra-lv-wait`) maps N onto the shims:
3 → mode 2, **4 → mode 0 (rollback)**, 1 → … That is, the instant answer "request 4 is ready"
without real setup of the path is treated as "there is nothing to start live view with".

**The gate that decides the fate of op-4** (`reports/ghidra-step22/10143628_frontend_op_handler.c`):
in state `0xa` `func_0x101432fe(0)` is called. A non-zero result → the
completion path (the continuation queue `0x1013f481`). Zero → "request 4" is placed, and op-5
sends `0x04150004` → rollback. This is the next concrete question: what does
`0x101432fe` check and why is it empty in the emulator. The transition table — RAM `0xc18c09b0`
(row = state·20, column = op); its ROM source is not found yet.

**The mode watchdog ("CapStWD")** — structure `0xc23879b0`: `+0xc` counter (+=100 per
tick), `+0x10` limit (`0x13ec` = 5100 ticks for 0xb, "L\x04" = 0x44c for 1/2/3/5/6/9/a),
`+0x40` byte, `+0x44` tick callback `0x101fed60`, `+0x48` period 100, `+0x4c` name
"CapStWD". The tick posts the handler `0x101febf4`: if the counter ≥ the limit — by the current
mode (tbb) it calls the rollback shims (`0x10205026`→mode 2, `0x10205012`→4,
`0x10205008`→2, `0x10204fec`→8, `0x101fc4b0`→8/0xa, `0x1020501c`→0) with a
payload from the ROM table `0x1131329c`. For 0xb, by statics, an exit without rollback
(the rollback is done by the notification `0x04150004`).

**The deferred call scheduler** (now understood): queue `0xc2387fbc`, nodes of
9 words, post `0x1005fc8c(fn, a, b, dedup)` with deduplication by `fn` (`+0x5a8`),
dispatcher `0x1005fd88` — `blx` by `node[0]`; the tail shims give the observed
LR `0x1005fd97`. Post wrappers: `0x1005fdf8` (asynchronous, `r2 ≤ 0x20`),
`0x1005fe38` (handler table `0xc2388574+id·4`).

**The PREPRO exception (a new gap, not always reproducible).** In two runs out of
four (`lv-step22-post`, `lv-step22-state`, then also with the `0x1a0b` fixture) the
PREPRO task crashed: data abort, a read of `[4]`, PC `0x100c6f4e`, LR `0x10127701`. The cause per
the decompilation (`reports/ghidra-step22c`): the lazy allocation of the correction table buffer
`0x101276ea(0, 0x29, 0x18f000)` (7 channels × 0x39000; when the empty correction
`0x29e==1` is chosen it is filled with 0xff) → gate `0x101222e2`: at `[0xc18db65c+0x24] == 0`
it returns `[0xc261edbc + idx*4] != 0`. In the emulator **the resource buffer
table `0xc261edbc` (81 entries) is empty** — nobody registered the capture buffers — the gate
returns 0 → NULL → dereference. This is a separate resource system (pools of 0x68
bytes in `0xc1f1dbe4`), not the one at `0xc1889338` used by `--resource`. In the runs without the crash
PREPRO does not reach this code.

**The resource buffer registrar found (an addition to step 22).** The registration loop is
`0x10121e88` (entry `0x10121cde(config)`): for all 81 resources it takes the handle from
the ROM config `[class table][idx]+0x10`, writes it into `0xc261edbc+idx·4` and calls
`0x100e4c88(handle, idx)`. The class table is chosen by the byte `0xc261ef00`:
`0x11369cbc` (class 0), `0x11369e30` (1), `0x11369fa4` (2), `0x1136a118` (3).
The class config is applied by `0x1013b05c(class)` (via `0x1013afd8`/`0x1013aefe`) —
they call `0x1013b540`, `0x1014562c`, `0x10145e44`, `0x10148dce` — and the wrapper
`0x10149d68()` (calls `0x1014918c`). On the camera this happens in the FrontEnd service
before the PREPRO buffer request; in the emulator it never happens (a watchpoint on writes to
`0xc261edbc:0x144` during the whole boot — zero writes, `reports/watch-restable.json`).
Experiment: the honest fixture `0x10149d68` in the recipe before the free run
(`lv-step22-state1a0b-r4`). Result: **the PREPRO exception is gone**
(`r4`/`r5`, `emulation_error: null`; the fixture returns 0), but when `0x1a0b := 1` is set at
the beginning of the recipe the mode chain **gets stuck after op-0 of mode 1**
(op 0x13 and mode 2 do not arrive): the property `0x1a0b` is read also at an early
startup stage (`0x10142fe8`, mode 1), so it must be set at the native moment —
after the modes 1→2 are passed, before the 0xb request (`lv-step22-stage-r6`).
**The outcome of the r4–r6 experiments:** the fixture `0x10149d68` removes the PREPRO exception, but
itself stops the mode progress after op-0 of mode 1 (also in r6, where `0x1a0b`
was set later — hence the cause is its side effects, not the property). Conclusion:
the class config and the resources must be applied by the **native chain** of FrontEnd operations
(the candidates — the class change operations in cases 0x10/0x11 of handler `0x10143628`),
not by a direct fixture; the order and the moment are a question of step 23.

## Step 23: the rollback happens on the camera too — the executor gate must discard it (30.10.2026)

**A correction to step 22:** the op-4 completion gate `0x101432fe(0)` in the emulator **passes
all checks natively** (points on the results in the honest run
`reports/lv-step23-gate.json`): property `0x1a0b` = **1** (read by the getter
`0x10165834`), `0x101ca3fc` = 1, `0x1007c3a0` = 0 (≠1), `0x1007c3f6({0})` ≠ 1 —
the result `0x101437b0` r0 = **1** (success). The hypothesis of step 22 about an empty `0x1a0b`
is withdrawn; the fixtures `0x1a0b`/`0x10149d68` from r4–r6 are not needed for this.

**The full native sequence after the 0xb start** (points
`reports/lv-step23-shim.json`):

1. op-4 (0x11 → 0x0a) → the gate succeeds → continuation `0x1013f481` is queued;
2. the flag barrier `0x1013c876`: `0xc18c05f8+0x5c |= bits`; when all bits
   `0x1b` are collected and `+0x25 != 1` and `+0x40 != 0` → **the sending of "result of request 5"**
   (`0x10075912(5,0)` in `0x1013c89e`) — the stock signal "capture activation ready";
3. at flags `0x1f` — a reset and **the call of op-5** (`movs r0,#5; b.w 0x10143628` in
   `0x1013c8d8`) — both barrier paths converge here;
4. op-5: state 0xa, the transition table gives T[0xa][5] = **0x00** → case 0
   (the old state 0xa) → "result of request 4" with value 0;
5. "result of request N" is delivered by the **dispatcher jump pad `0x1007590c`** (the
   table at `_DAT_10075ac0`): for request 4 this is the trampoline `0x101fcf6e` → the publication of shim
   `0x1020501d` (the "unreachable code" puzzle solved — the path is dynamic, through
   the jump pad, the trace LR `0x10143685` matches the sending point);
6. shim `0x1020501c` → executor(mode 0, arg 2) → rollback.

**The transition table — stock data.** RAM `0xc18c09b0` is copied by the loader from
ROM `0x11d0d614+0xc09b0` (scatter entry 0x14000, coverage checked); the stock
value T[0xa][5] = 0x00 — **the same on the camera**. Hence op-5 and "result of request 4"
happen on the camera too; LV survives there because **the mode 0 request is discarded
by the mode-change gate `0x101fb1ca`**: the transition into 0 is allowed only from states 1/2,
and from 3/6/0xb — only when the byte `0xc23879b0+1 == 0`. In the emulator byte +1 is zero →
the rollback passes. On the camera it must be non-zero at that moment. The writers of byte +1:
`0x101fb0ec` (in the function with the checks `0x100631ea()==3`, `0x101484fc`) and `0x101fefa8`
(at the byte `[x+0xc] == 5`); decompilations — `reports/ghidra-step23b`.

**A consequence for open gate:** the next checkpoint — find what raises
`0xc23879b0+1` on the camera (probably the completion of request 2 / a successful class setup
in `capture_service_lv_start`), reproduce it in the model and make sure the
mode 0 request is discarded while the chain continues the capture setup.

**The dynamics of the byte +1 writers (lv-step23-substate):** both known writers
(`0x101fb0ec` — `[r1+1] = r2` with notification `0x410005b`; `0x101fefa8` — writes
`+1` and a parallel `+0xc`, then a mutex and an update of the frame structure via
`0x10170e74`) **do not trigger even once in the emulator** during the honest run; byte +1
remains 0. The condition of writer B — the byte `[x+0xc] == 5`. The structure `0xc18c0fd8+8 = 1`,
so the "notification 10" in `capture_mode_transition(0xb)` triggers in the emulator too
— the difference is not in it.

## Step 24: byte `0xc23879b1` — the switch of the real capture path (30.10.2026)

**Behavioral confirmation.** The fixture `ramwrite:0xc23879b1:01` (byte +1 := 1
right after "wait application service", everything else stock):
- **without the fixture** the run goes the light path: op-0 → op-0x13 → `0x04150003` →
  mode 2 → 0xb → ops 4/5 → instant response → rollback; the PREPRO exception —
  a lottery (~50%);
- **with the fixture 4 runs out of 4** (`reports/lv-step24-substate1/2.json`,
  `lv-step24-sub1c/d.json`) crash **deterministically** right after op-0:
  op-0x13 does not arrive — `func_0x10142fe8(0)` at byte +1 = 1 goes into the REAL
  capture setup branch, PREPRO requests the correction table buffer
  (`0x101276ea(0, 0x29, 0x18f000)`) and crashes on the unregistered resource
  (PC `0x100c6f4e`, LR `0x10127701`).

**Conclusion:** byte `0xc23879b0+1` is the sub-state of the capture mode; on the camera it
is non-zero in live view, and it is exactly this byte (not the property `0x1a0b`) that switches the chain
from the "instant response" to the real setup. The writers of the byte — `0x101fb0ec`
(notification `0x410005b`) and `0x101fefa8` (the machine `[x+0xc]==5`); what invokes them
on the camera — a question of step 25.

**The first gap of the real path — the capture resource buffer system:**
- the handle table `0xc261edbc` (81 entries) — zero writes during the whole boot
  (watchpoint, `reports/watch-restable.json`);
- the registrar — the loop `0x10121e88` (entry `0x10121cde(config)`): the handle from
  the class ROM config `[table][idx]+0x10` → `0xc261edbc+idx·4` + `0x100e4c88`;
  the class config is applied by `0x1013b05c`/`0x10149d68` — but resource **0x29 is absent
  from all four class tables** (`0x11369cbc/e30/fa4/a118` — checked
  line by line), its handle comes from somewhere else;
- the pool table `0xc1f1dbe4` (entries of 0x68) — BSS, built at runtime; writing
  the handle with a fixture without a pool does not help (the allocator reads an empty descriptor);
  the call `0x100e4c88(0x29,0x29)` from the debugger blocks (waits for a mutex) and crashes
  in InitTask (`0x100e4cae`) — `reports/lv-step24-fix-sub1/2/3.json`;
- fabricating a pool descriptor by hand = substituting an unmodeled service —
  **we do not do this**. The honest path: find the native owner of the pool table and the moment
  of registering resource 0x29 (candidates: the memory service
  initialization `0x100e4xxx`, the handler `0x042e0001`, serviceAdjustment/NonVolatile).

**The semantics of gate `0x101fb1ca` refined empirically:** a return of 0 →
the mode-specific path of the executor (tbb by the requested mode, all branches —
a quiet return = the request is dropped), a return of 1 → the common transition. For (current=0xb →
requested=0) in the emulator the gate lets it through (byte +1 = 0); on the camera byte +1 ≠ 0
and the combination with the real op-0 path explains why the rollback is not performed there.
The byte-by-byte tbb decode of the gate diverges from the runtime — trust the dynamics, not
the statics (recorded in `reports/lv-step24-tbb.json`, `lv-step24-exec.json`).

## Step 25: the PREPRO exception eliminated honestly; the real capture path reached (30.10.2026)

**The resource buffer system taken apart:**
- the pool table `0xc1f1dbe4` (entries 0x68) — BSS, built at runtime; watchpoints
  from reset and after the checkpoint — **zero writes** during the whole boot
  (`reports/watch-pool-reset.json`, `watch-pooltable.json`); the scatter table
  does not cover it (taken apart completely, 7 entries);
- `pool_register(0x100e4c88)(config, idx)` builds the pool descriptor from the ROM config:
  pool[4] = config[4] (the region base), pool[8]/[0xc] = config[1]/[2], type = the byte
  config+0x14, the free list is built by `0x101907aa/ae`, then 2 semaphores
  (`reports/ghidra-step25/100e4c88_pool_register_100e4c88.c`);
- the ROM memory map (0x1136a470+): the PREPRO region — base **0x8a450800**, span
  **0x402000**, 0x18f000 for the 7×0x39000 correction tables, the second area
  0x8a852800 = 0x8a450800 + 0x402000 (the caller's math adds up);
- the PREPRO config = **0x1136a49c** — NOT in the class tables; found by a reference search:
  the fixed pool table `0x11369b48` (index 0x28) points to it,
  used by the memory service (`0x1012180c` — the region intersection check,
  `0x101218f8`, `0x10122320`, `0x1012352c`).

**The honest fixing (native calls, nothing substituted):**
1. `0x100e4c88(0x1136a49c, 0x29)` — the native registration of the resource 0x29 pool
   (returned 1; the fixture order matters: handle → pool);
2. writing the handle `0x8a450800` into `0xc261edbc + 0x29*4` (exactly the value that
   the native registration loop takes from config+0x10).
Result: **PREPRO allocates the correction buffer (0xc2b4d910), the tables are built,
the exception is gone** (`reports/lv-step25-realpath2.json`, `exceptions: []`;
a `PREPRO-buffer-use` hit with lr `0x101ee521` — the buffer address translation).

**The real capture path reached.** With the byte `0xc23879b1 = 1` (before the chain):
op-0 → `func_0x10142fe8(0)` goes into the real branch `0x10149778` (the capture
class is computed, `0x10121d4a` applied — the native class-config applier) → PREPRO buffer → op-0x13 (twice) → **a stop at the next gap**:
completion requires the responses of the capture engines (RAW/MIPU/ISP/TG — known
plan items). No rollback, but no completion either: `reports/lv-step25-realpath3.json`.

**Step 25 summary:** the real path crash is eliminated by the native pool registration;
the real path is reproducible; the next gap — the capture engines (their responses and
TG pulses), after which commands to the sensor (channels 6/8) are expected.

## Step 26: the op-0x13 driver decoded — the real path waits for slot 10 (30.10.2026)

**Driver `0x10140e18`** (called from the service queue, r0 = the queue item
`0xc237f8xx`, NOT a FrontEnd structure): calls the op handler (op 0x13 or 5 — by
the request bytes), then switches by the **`[+9]` byte of the request item** (tbb):
- **type 0** (the light path): "request 3" → its completion sends `0x04150003` →
  trampoline → mode 2 — this is how the rollback works;
- **type 2** (the real path): `func_0x101eb042`, the class check `byte[+0x25]`
  (2/3 = real capture), `func_0x10140c10()`, then **take slot 10**
  (`frontend_request2_api(10)` = the one-shot slot `0xc23874fc+40`); if empty —
  the continuation `0x10140f0c` does not start → **a stop of the real path**;
- type 4 → "request 0x1f".

**The slot 10 writer** — wrapper `0x10143c98`: `frontend_request_store(10, req[4])`
(the completion receiver) + a tail call of **op-9**; it is called through the
CaptureService request mechanism (no direct BL/branches — through dispatch tables).
On the camera slot 10 is filled at the op-9 start; in the emulator the chain does not
reach op-9.

**The real path empirics** (`reports/lv-step26-light.json` = the run with byte +1):
driver ×2 (a type 2 request), op-0x13 → state 0x11 → a repeated op-0x13 →
state 0 (T[0x11][0x13] = 0), dispatcher → the class branch → slot 10 empty →
stop. No exceptions.

**The next gap:** slot 10 + the op-9 chain (requests to the RAW/MIPU/ISP engines,
TG pulses). After them, commands to the sensor (channels 6/8) are expected.

## Step 27: slot 10 → the continuation starts; further on — engines (30.10.2026)

**Slot 10 reconnaissance** (`reports/lv-step27-slot10.json`, a logged fixture):
slot 10 was seeded = `0x101fcd41` (exactly what wrapper `0x10143c98` puts from
`[req+4]` — the mode receiver). Result:
- driver case 2 ran in full: the class checked, `func_0x10140c10()`
  executed (the counters +0x50/+0x54 of the FrontEnd structure, semaphore `0x10172348`,
  the loop `0x10124388`/`0x1013b2f0`/`0x1013f160` over the capture configuration);
- **the continuation `0x10140f0c` started** — as an EVENT handler: the mechanism
  `0x10082c50(handler, evt)` (a handler table + flag + `0x10172e60` =
  setting the flags of an event group — the same family as the CapStWD tick),
  dispatcher `blx` to `0x10140f0c` (lr `0x10082c4d`), the continuation returned;
- the chain went silent without exceptions: the next steps require
  the captured driver context and **the responses of the capture engines**
  (RAW/MIPU/ISP/TG) — a synchronous frame path that QEMU does not have
  (0 transfers in `sensor_source.py`).

**Decoded along the way:** the op-9 API `0x10147b18(buffer, receiver)` — this is
**"request 2"** (applying the class config): forwarder `0x1013b56c` stores
`item[+4]` into slot 2, calls the apply gate `0x1013b52a` (sets
`0xc18c05f8+0x64 = 1`, `0x10124388`, `0x1013b2f0`, **`0x1013b05c(config)`** —
the native applier), then delivers `0x04150002`. Not slot 10.

**Step 27 summary:** the entire software path of the real capture startup is traced
to the event mechanism; every next step requires hardware models (the engines
RAW/MIPU/ISP/TG — synthetic responses per the zr-qemu scheme). No more
software blockers found.

## Step 28: the slot and API map of CaptureService — the blueprint of the capture machine (31.10.2026)

**The map is built** ([`research/slot-map-step28.md`](slot-map-step28.md)):
- the wrapper family `0x10143a38…0x10148da6`: "slot N (the receiver of request N) +
  a tail op M" — 43 links; slots are taken one-shot, results
  are delivered by the trampolines `0x1007590c/912` (`r0 |= 0x04150000; bx r2`);
- the API table `0x10147b18…0x10147cae` with literal pools `0x10147d54–84`
  (API → wrapper): op-4/LV = `0x10147b4c`→`0x10143a45`, op-5 = `0x10147b80`,
  modes 1/3/5/6/10 = `0x10147b3a/b98/baa/bbc/bd6`, "request 2" (the class config) =
  `0x10147b18`, **the op-10 start (slot 10) = `0x10147bf8`→`0x10143c97`**;
- **the chain mechanism is data-driven**: the completion of op-N takes the receiver from slot N
  and calls it; `0x101fcd40` = this dispatcher (the notifications `0x0415000N` —
  its calls). The pointers of the next stages lie in the fields of the request blocks
  (`req[4]`), so there are no API literals in ROM — they arrive through data from
  the shooting UI thread. APIs without BL callers (`0x10147bf8`+) — stages
  called this way.

**A consequence:** slot 10 is empty because the camera calls the op-10 start through
a request field from the shooting UI — a single fixture cannot reproduce this,
the native order of stages is needed. This is the honest boundary of the current stage: further —
either tracing the shooting UI thread (which requests with which fields), or
engine models (the zr-qemu scheme).

## Step 29: the full trace of slot writes — slot 10 is never filled (31.10.2026)

**The `frontend_request_store` trace in the real path** (`reports/lv-step29-stores.json`,
byte +1 = 1, all the fixtures of step 25): during the whole run — **exactly two writes**:
- **slot 3 ← 0x101fcd41** (lr `0x10143a3d`, the slot 3 wrapper; set by the
  mode 1 start — API `0x10147b3a` sets wrapper `0x10143a32`, it stores the receiver
  and as a tail starts op-0) — the receiver of "request 3", through which the light path
  gets `0x04150003` → mode 2;
- **slot 12 ← 0x101fcd41** (lr `0x10143cb5`, the slot 12 wrapper) — the
  receiver of "request 12" (0x0415000C — the class==4 branch of the driver).

**Slot 10 is never written** — the op-10 start (`0x10147bf8`) is not called,
the slot 10 wrapper (`0x10143c98`) is not executed. The real path chain
stops before the shooting UI thread starts its stages.

**The honest conclusion:** the remaining gap is not a single function and not a hardware model
for now, but **the stage-sequence level**: on the camera between op-0x13 and op-10
the shooting UI thread makes its calls (request blocks with stage pointers in
fields). This can be reproduced honestly in two ways: (a) drive the native UI
(virtual buttons/menus `control_z50.py` — entering shooting mode as a user),
(b) trace the UI thread on the camera. Single fixtures end here —
further progress requires a UI-level model.

## Step 30: the real path programs the capture; the sensor channel is reachable (31.10.2026)

**The MMIO trace of the real path** (byte +1 = 1, all the fixtures of step 25,
`reports/lv-step30-mmio.json`, `--trace-mmio`): the firmware **programs
the capture hardware** — for the first time in the emulator:
- **the serial engine `0x2c0a0000`: 6799 writes** (1220 non-zero) — commands
  to the sensor through FIFO `0x2c0a0000` (the sensor version string
  "20 6.0.00 Z05" is visible in the stream), the peripheral registers of the channels (+0x0c/+0x10/+0x34/+0x4c —
  the clocking/timing configs of channels 0–8);
- TG `0x20010034…0x20070030`: 3454 writes; RAW/IDMAC `0x2406–0x2407`: 1028;
  IRQ102 `0x20100000+`: 139; IRQ99 `0x2038–0x203c`: 6; SIF `0x2b000000`: 5;
- no exceptions.

**The sensor channel is reachable and logged** — commands to the sensor go through FIFO
`0x2c0a0000`; they can be extracted and differentiated.

**The 1080p vs 4K diff** (`reports/lv-step30-mmio-1080/4k.json`): the FIFO stream
(4662 values) and all 49 peripheral registers are **identical** — the captured
stream = sensor initialization, independent of the video mode. The window
readout commands come later — in the op-9/10+ stage, which the chain does not reach
(the slot 10 / stage-sequence gap, steps 28–29).

**Step 30 summary:** the path "firmware → serial engine → sensor" works in
the emulator and is fully logged; the channel of commands to the sensor is found
(`0x2c0a0000`). What remains until the window diff: run the stage chain up to
programming the readout (the step 29–30 variants) — then the 4K/1080p/S14 diff
will give the window commands for 3:2.

## Step 31: the capture register model in QEMU — infrastructure and a lesson (31.10.2026)

**The model added** (`prepare_z50.py`, opt-in `Z50_CAPTURE_TRACE=1`):
it logs all firmware writes into the capture blocks — TG `0x2000–0x2008`,
RAW/IDMAC `0x2400–0x2408` (minus platform-save window), the IRQ controllers
`0x2010`/`0x2038–0x203c`. The writes pass on into the standard handler
(the behavior is unchanged); reads are not intercepted.

**The lesson of holding values:** the first version of the model HELD the writes
(a read returned what was written — "read-back"). This caused a boot
regression: the firmware writes a config into the TG register `0x20022300` and polls it
(258 thousand reads) expecting the hardware to modify the status; holding
returned the firmware-written value instead of the hardware response →
`Checkpoint not reached: 0x100208e4`. The model was moved to writes-only
tracing; a control run without the model confirms that the cause is
the holding. **Recorded in the log**: the TG registers — self-clearing /
hardware-updated; simple holding for them — a substitution of an unmodeled
response.

**The real path with the model** (`reports/lv-step31-capture-trace.json`):
mode-exec(1) → fe-op(0) → fe-op(0x13)×2 → slot10-cont×2 — clean,
without exceptions. The model logged 58 writes into the TG block `0x20000000+`
(the writes going through `z50_unknown_access`); the bulk of the TG/RAW programming
goes through dedicated QEMU handlers, not through unknown.

## Step 32: the TG polling decoded (31.10.2026)

**The polling of `0x20022300`** (pc `0x100208e0`) — a generic "wait for bits" function in
ARM mode (fn `0x100208d4`):
- `r0` = the register address (`0x20022300`), `r1` = the expected mask, `r2` = the timeout;
- polls until `(reg & mask) == mask`; returns 0 on success;
- `r3` = the iteration counter; on exceeding it — a timeout.

There are no direct BL callers — it is called through the callback function mechanism
or by tail calls from the class configuration code. The expected mask is not determined
without a dynamic trace of the caller.

**What this means for the engine models:** the TG model must know which mask
the firmware expects in `0x20022300` after the configuration write and set
the corresponding bits. This is the next concrete question.

## Step 33: the polling arguments not captured (31.10.2026)

Point Z1 at `0x100208d4` (the entry of the ARM "wait for bits" function) did not trigger
neither with `Z50_CAPTURE_TRACE=1` nor without: the function is called through a mechanism,
where PC is not equal to the entry address (a tail transfer, an event handler,
or inline in ARM mode). A different approach is required:
- disassemble the full calling context of the ARM function (find
  the function start and its caller);
- or capture r1/r2 through a watchpoint on the stack at the moment of the
  `0x20022300` read.

## Step 34: the TG polling mask found, the TG-ready model implemented (31.10.2026)

**The mask found** (ARM disassembly of the caller `0x10020834`):
`r1 = 1` (bit 0), `r0 = r4 + 0x31c` (`0x20022300`), the timeout from the
literal pool. After success the caller writes 1 into `[r4, #0x31c]` and `[r4, #0x21c]`.

**The TG-ready model** added to `Z50_CAPTURE_TRACE`: a read of `0x20022300`
returns bit 0 = 1 (the hypothesis: the class config completes immediately).
Result: the real path works cleanly (mode-exec(1) → fe-op(0) →
fe-op(0x13)×2 → slot10-cont×2), but TG-ready **does not advance the chain
further** — the blocking factor is not in the TG polling, but in slot 10 / the stage
sequence (steps 28–29).

## Session summary

The full map of the capture machine is traced (steps 22–34); the real path is enabled,
reproducible and programs the sensor; the TG polling is decoded and modeled.
The remaining barriers: slot 10 (the stage sequence) → the engine models
RAW/MIPU/ISP/TG → op-9/10 → commands to the sensor → the window diff → the open gate build.

## Step 35: slot 10 seed → 969 capture writes → a CAPSVC exception at dispatch (31.10.2026)

**Experiment** (`reports/lv-step35-slot10-trace.json`): slot 10 seeded
`0x101fcd41` + `Z50_CAPTURE_TRACE=1`. Result:
- **969 writes into the capture blocks** logged by the model: TG 893, IRQ102 66,
  IRQ99 6, RAW 4 — the firmware really programs the engines;
- **a new CAPSVC exception**: PC `0x01D1FC3C` (RAM), LR `0x10140EF7`
  (inside the op-0x13 driver!), R0 = `0x0415000A` (request 10 result),
  R2 = `0x01D1FC41` (garbage from RAM), DFAR = 0.

**The cause:** after consuming slot 10 the driver takes the next slot (0x1f),
sends `0x0415000A` via `0x1007590c` (`r0 |= 0x04150000; bx r2`) —
but r2 = the value from the uninitialized slot 0x1f = garbage from RAM.
A single seed of slot 10 cannot reproduce the full chain — a
**sequential registration of handlers** is needed (each wrapper stores its own
into its own slot before the previous op completes).

**Summary:** the gap is not a single slot, but **the whole registration chain**.
The RAW/MIPU/ISP/TG engine models (the zr-qemu scheme) or tracing the UI thread —
the only ways forward.

## Step 36: TG-ready + zeroing the slots + slot-10 — the chain does not advance (31.10.2026)

**Experiment** (`reports/lv-step36-tgready-slots.json`): the TG-ready model
(bit 0 in `0x20022300`) + zeroing the whole slot area `0xc23874fc..0xc2387560`
+ slot 10 = `0x101fcd41`. Result: mode-exec(1) → fe-op(0) → fe-op(0x13) →
slot10-cont → **the CAPSVC exception** (PC `0x01D1FC3C`, R2 = `0x01D1FC41` —
garbage from RAM).

**The cause:** zeroing the slots before the chain does not help — the firmware itself
fills the slots during the boot and the fixtures, and by the moment the driver processes them
the slots hold not zeros but values from the boot context. The dispatcher `bx r2`
jumps to the address from slot 0x1f, which contains garbage.

**Conclusion:** the gap is not in the initial slot state, but in the **absence
of the native UI thread**, which must fill the slots with valid handlers
in the correct order. This is a fundamental architectural gap requiring
either (1) full modeling of the UI level or (2) modeling of the whole
hardware pipeline (engines → IRQ → the slots are filled from the IRQ completion handlers).

## Final open gate status (this session)

Open gate does not work in the firmware. For a working open gate it is necessary
(at minimum): the RAW/MIPU/ISP/TG engine models (the zr-qemu scheme), an IRQ delivery
model, modeling of the stage chain. This is a multi-session project
of QEMU C-modeling. The entire accumulated map is documented in this file
(steps 22–36) and [`research/slot-map-step28.md`](slot-map-step28.md).

## Correction to the step 28 map: API 0x10147bf8 → the slot 11 wrapper

Disassembly of `0x10147bf8` showed: it sets the wrapper `0x10143c96`,
which stores into **slot 11** (0xb) and sets the byte `+0x25 = 1` (the class).
Not slot 10! The map in [`research/slot-map-step28.md`](slot-map-step28.md) needs refinement —
the API literal pool → wrapper pairs do not always correspond to the expected slots.
An exact wrapper↔slot binding requires a dynamic trace of all
`frontend_request_store` calls (step 29 already showed: slots 3 and 12).

## Final status

Open gate does not work in the firmware. To work, modeling of the
hardware pipeline (TG/SIF/ISP/RAW-DMA/IRQ) in QEMU C code is needed —
a multi-week project. All findings are documented in this file
(steps 22–37) and [`research/slot-map-step28.md`](slot-map-step28.md).

**Earlier:** find the notification of the mode change completion (the final stage near
`0x10201300`: `0x1005f8f0`, `0x101660f4(1)`, `0x101fe362(0, 0)`; the APPCTL messages `0x2000003`
etc.) and the transition of the power state machine from No.8 into the state that handles live view.

**Earlier:** trace request 3 in the FrontEnd (`0x100758e4` and the FRONTEND task),
find the response it expects (probably the MCU/TG capture synchronization or the MCU responses 8/10)
and its analog in z7-qemu; then trace channels 6/8, `0x2c080000` and TG for 4K/1080p/S14.

**Earlier:** find out what `StartCameraLiveView` waits for after the ban is cleared
(the APPCTL `0x04000000 {1,5}` handler in state No.8, the CaptureStateControl mode request,
stage `0x10201328`, the unanswered MCU requests 8/10), then trace channels 6/8,
`0x2c080000` and TG for 4K/1080p/S14.

**Earlier notes for live view:** find the exit of the starting power state that clears bit 2
of index 0 (a write point on `0xc181b368` in dynamics, then an analog in the Z7 —
in z7-qemu this ban is cleared, so its clearing can be matched), and
the unanswered MCU requests 8/10. After that — tracing `0x2c0a0600/0800`,
`0x2c080000`, `0x20060000…0x20064000` for 4K/1080p/S14.

**For 4K open gate:** find the sensor programming. Paths: (a) the MMIO
base and the SIO driver (by the registration of IRQ 107–128 through the wrappers `0x10036000`/`0x1015c41c`),
then the data it transfers at the type 8 ↔ 9 change; (b) dynamics in QEMU — only
after live view is started (step 8/9); (c) check whether the sensor sequences
lie outside the EG (128 KiB flash, NOR), as with the Z9/ZR.

0. Trace the packet of `0x1007b1c6` (6 calls `0x1007b550…0x1007dec8`) downward:
   which code converts `{type, area}` into the sensor/SIF/ISP setup. Check,
   whether there is a table of 17 types with the row counts 3174/1058/1242 there.
   Then: what prevents using type 3 in a video mode (the conditions in `0x1010160a`,
   the FrontEnd checks, the encoder sizes and the recording tables).
1. Statics: find the driver that programs the sensor. Candidates: CaptureSensorService
   (`0x02020000`, the literal `0x02020000` is used by `0x10113c90` and `0x101cb1e8`), ExsDriver,
   IpuDriver/PpcDriver, the block `0x102bf840…` (field writes into `0xa60…0xa7c`/`0xc40…0xc64`).
   The success indicator: the values 3128/3144/292/3712 or their
   mode-dependent derivatives.
2. Dynamics: trace the response to the stage request `0x1020134c` — who sets
   the mask bit `0xc2387d10+0x14`; then `0x1005f354` and the APPCTL handler.
A parallel logical question — which real exchange produces the initial
APPCTL `0x02000001`. The KeptData response did not create this message within the checked window.
The responses 8/10 cannot be declared the cause of the remaining blocking without such a trace.

After a natural mode transition: capture the 4K/1080p and photo/live view differences
in SIF/TG/ISP, find the window source, then reconcile the geometry, the encoder and MOV.
It makes sense to build the experimental EG with open gate after these checks.
Hardware confirmation requires additional upper/lower scene areas
in the recorded file, correct proportions, frames and timings, and not only
a new number in the menu or a size read from a table.

## Step 37: a scripted slot sequence — no exceptions, but the chain does not grow (31.10.2026)

**Experiment** (`reports/lv-step37-scripted.json`): 9 slots (10, 0x1f, 0x23,
4–9) seeded with the receiver `0x101fcd41` between short wait:3 windows.
Result: **no exceptions** (unlike step 35), the chain passes
mode-exec(1) → fe-op(0) → fe-op(0x13)×2 → slot10-cont×2 — but **no further**.

**The cause:** the slots give "what to call" (the receiver), but not "what to do next"
(the UI thread context). After the receiver is called the dispatcher processes the
notification, but the next step requires context (which class, which
configuration — all of this is passed through the UI thread, which does not exist).

**Final conclusion:** open gate requires modeling of the hardware pipeline
(TG → SIF → ISP → RAW DMA → IRQ) in QEMU C code — a multi-week project.
All findings are documented (steps 22–37).

## The next boundary (next session)

Modeling the capture hardware pipeline in QEMU:
1. The TG model: status `0x20022300` → bit 0 after the config write + VD/IRQ pulses
2. The SIF model: receiving synthetic RAW (from `sensor_source.py`) → data into the ISP banks
3. The RAW DMA model: transferring data into the encoder buffers
4. The IRQ controller model: delivering the completions (`0x2010`, `0x2038`)
5. Integration: the firmware passes the polling → stages → op-9/10 → commands to the sensor

## Correction to steps 35–37 (31.10.2026)

The "garbage" `0x01D1FC41` in slot 0x1f and register R2 was our own pointer:
the scripts of steps 27/35/36/37 wrote the bytes `41fcd101` (= `0x01d1fc41`) instead of
`0x101fcd41`. The conclusions of steps 35–37 ("the slots are filled by the UI thread, a multi-week
project is needed") are invalid. With the corrected pointer the step 37 scenario runs without
exceptions; the firmware accesses serial channel 8 of the sensor
(`0x2c0a0800`: 148 commands, polling `0x2c0a0814`).

## Step 38: the SDES model from z6-qemu (31.10.2026)

The Z50 at capture startup requests the SDES mode: `0x20065504 = 0x8000` (mode 2,
`0x100d99e2`), enables the sequence status `0x2006550c = 0xf3`. In z6-qemu
(Z6, the same EXPEED 6) the mode completion is confirmed by IRQ87 (status `0x40000`
for mode 2, `0x400` for mode 0), the end of the sequence — IRQ92 after
the first RAW write. Carried over under `Z50_SDES_MODEL=1`. In the step 37 scenario:
3 requests — 3 confirmations, the firmware handler `0x101173e8` reads and
clears `0x40000` itself, no exceptions, the firmware path changes (996 writes instead of
1003). Without the flag the trace is the same (1003, the same SHA).

The honest LV startup scenario (`lv_assist_probe.py --init-image-memory --honest-wait 30`,
reports `reports/lv-sdes-off2.json` / `lv-sdes-on2.json`): no exceptions in both
cases; with `Z50_SDES_MODEL=1` the firmware requests the SDES mode once and receives
a confirmation, but `StartCameraLiveView` still `0x1e`, the power state machine in No.8.
The SDES confirmation is necessary, but not sufficient. Without `--init-image-memory` the
PREPRO task crashes (`0x100c6f4e`: the pool `0x29` from `0x100e4dcc` is not created, NULL+4) — the
flag is mandatory for this scenario. 114 tests, no skips.
