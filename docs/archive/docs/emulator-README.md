## Current: the contracts S87–S90-r1, 2026-11-04

[Русская версия](emulator-README.ru.md)
> Archival document. Original: %USERPROFILE%\Desktop\ori\work\nikon-z50, 2026-10-30 to 2026-11-04.

[The evidence map and the boundaries of the model](OPEN-GATE-STATUS-20261104.md).
`downstream_contract_lab.py` executes the real consumers of T1/T2, of the buffers,
of the IMP rectangle and of the reduced copies from the selected EG. The new C-check
of the rectangle replaces the recognition of one broken S76 set. This is a configuration
check: the pixel processing of the IMP, the 0x2020 commands, the encoder and the MOV closing
remain not implemented. A conflict-free result means `recording_outcome=unknown`.

S90-r1 was verified at the level of the native function boundaries and of the boot in QEMU;
the hardware verification is expected. Do not present tests with substituted services
as the execution of a real encoder, OS waits or SD. Launch via `../run-python.ps1`
from the project root as `./run-python.ps1 emulator/recording_lab.py ...`.

## The historical v8 audit, 2026-11-01

A verified build with a backup was installed. [The results and the unfinished Т1–Т7](../emulator/AUDIT-V8.md), [the real open gate resolution](../emulator/OPEN-GATE-REAL-RESOLUTION.md), [the seven studied repositories](../emulator/REPOSITORY-NOTES.md). Diagnostics: `output/diag-s58-r1/EG1630TV.BIN`.

# Nikon Z50 C2.60 video debugging

## Current: the background task and SD check, 2026-10-31

`diag_task_probe.py` executes the logger of the selected EG with the real SMP core
of T-Kernel in QEMU. It reproduced the S26 error: the task creation succeeds,
but instead of a start `0x10035e70` is called (`0x800a0200`); the task does not run.
S27 uses `0x10036444` (`0x80030200`), distinct slot names,
`tk_exd_tsk`, an early closed control file and checks of the written bytes.

The S27 evidence: two native runs (../reports/diag-s27-native-pixels.json — not included in the repository),
the verification of the 530800-byte file from FAT (../reports/diag-s27-native-summary.json — not included in the repository).
The kernel/file APIs are not substituted. The call of the spawner from the debugger, the synthetic
descriptor and the optional pixels are explicitly declared as fixtures; the sensor/ISP/encoder
do not become healthy from passing this test.

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython emulator/diag_task_probe.py --firmware output/diag-s27/EG1630SW.BIN --mounted-sd --sd-image emulator/.local/sd-4g.img --synthetic-pixels --repeat 2 --seconds 18 --output reports/my-s27-kernel.json
```

Every run creates a new copy of the virtual card; its path and the extracted
WK/WT are recorded in JSON. Do not run QEMU instances in parallel. Without `--synthetic-pixels`
an empty QEMU pool gives a correct metadata log, not fake frames.
The current report and method ([../research/TKERNEL-S27-RU.md](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md) — document not included).
The extended Z50 manual ([../research/Z50-FIRMWARE-MANUAL-RU.md](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md) — document not included) and
18 related T-Kernel chapters (../reports/tkernel-library/INDEX.md — not included in the repository).

## A historical review of the native S16-r1 checks

S16-r1 and the output boundaries ([../research/OPEN-GATE-S16-RU.md](../../../workspace-2026-12-16/docs/research/OPEN-GATE-S16-RU.md) — document not included): the new firmware
`output/open-gate-s16-r1/EG1630SG.BIN`, SHA-256 `aeb9739c8e54e5fe7f90cfbc412ac7b9e0a5d221d336edf72193f9dd8cb9e70a`.
`capture_packet_lab.py` executes the selector and the full packet assembler of the selected
EG, then the geometry functions. `isp_selection_lab.py` executes the separate ISP selection path
**before** the configurator. [`tools/verify_open_gate.py`](../../../workspace-2026-12-16/tools/verify_open_gate.py) checks the selected
bytes, the inherited menu and the connected recording chain for the three qualities.
None of these benches delivers pixels or produces MOV/MP4.
The QEMU model was not changed; the sequence of steps 34–37 remains unfinished.
TG-ready was implemented earlier, so the old description of it as the next
blocker in [`SESSION-FINAL-RU.md`](../../../workspace-2026-12-16/docs/research/SESSION-FINAL-RU.md) is historical.

## The historical state of the full QEMU, before steps 22–37

The current continuation of open gate: step 20, the sensor version 0x23 and the MCU dialogue ([../research/OPEN-GATE-RU.md](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md) — document not included).
The live-view recipe is `lv_assist_probe.py`: a sensor-version fixture (`02 30` at
`ptr+0xe0014`, ptr = `*(0xc18faf48)`), the full MCU family-1 dialogue (the variables
`Z50_EXMCU_SYSTEM_R8=echo`, `Z50_EXMCU_SERIAL_IDLE_TEST=1`), a diagnostic recording
of the service state. `StartCameraLiveView` fails with 0x1c; no commands to the matrix yet.
The entry of the KeptData handler is **0x101e500e**, not 0x101e5010. A verified positive
fixture sets 0x3400 by the stock code; the mode request executes, but live view
does not start yet. There is a native bench `kept_data_lab.py`, a negative control,
QEMU traces and the common C/ASM index (../reports/firmware-atlas/INDEX.md — not included in the repository).
The former steps 7/8 below describe the state before this check.

## What is verified now

`recording_lab.py` executes the code of the **selected EG image** in Unicorn:

1. `0x1014cdb6`: the check of the selected quality, the property event `0x151c`.
2. `0x10255532`: the recorder configuration, the conversion of the resolution/FPS numbers,
   a forced HIGH in 4K if it is stored in the image.
3. `0x103543c4`: the reading of the video mode row, including the real S8 hook.
4. `0x1026ee8e` and `0x1026ee52`: the computation of the available time and the number of files.
5. `0x10276bec`: the transfer of the parameters into the block for the encoder.
6. `0x1026cb6e`: the real start-check code up to the refusal `0x1026cc36` or
   the first call to the next service `0x1026cc4a`.

This is a connected bench of functions, not a continuous boot of the camera. Between the calls
the bench passes the results into known structure fields. The initialised RAM
is taken from the scatter table of the image. The recorder and card states are set explicitly.
Only the service boundaries listed in JSON are substituted: the mutex, the start lock,
the reception/delivery of the property event. `memcpy`, row selection, arithmetic, branches
and parameter assembly are executed from the firmware. A memory fault/timeout is an error,
not a hidden substitution of a successful result.

| Result | Meaning |
|---|---|
| `native_start_rejected` | The firmware really chose a refusal in the given scenario; the address and the path are in JSON |
| `unknown_after_start_gate` | The verified functions passed; further recording is unknown |
| `emulation_error` | An unsupported execution, memory, structure or instruction limit |

`recording_started` remains `null`, `movie_written=false`. The bench does not produce
H.264/MOV and does not replace EXPEED with the computer's encoder.

## Running the comparison

From the project root, PowerShell:

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython emulator/recording_lab.py --all-safe --free-gib 256
& $nikonPython emulator/recording_lab.py --firmware output/install-safe/EG1630S8.BIN --mode 4k30 --free-gib 1 --output reports/s8-small-card.json
& $nikonPython emulator/recording_lab.py --firmware output/install-safe/EG1630S5.BIN --no-card --output reports/s5-no-card.json
& $nikonPython tools/export_video_map.py
& $nikonPython -m unittest discover -s emulator -p test_recording_lab.py -v
```

`--firmware` and `--mode` can be repeated. By default both qualities,
ten modes are checked. An extracted EG of the first-generation Z50 C2.60 is needed, not an encrypted
update package. The CRCs, the layout and the original indexing function are checked. The deepest
changes of this function will require a new model contract.

The report recording-lab.md (../reports/recording-lab.md — not included in the repository) contains 260 scenarios for 13
images. In the neighbouring JSON — the SHA-256, the inputs, the output structures, the exact values,
the list of the substituted services and the path of the start-check instructions.

The result on a 256 GiB card: D2/S1/S2/S3 reject the ordinary long modes;
S4 rejects all 20 checked combinations; S5–S9 pass this check.
On a small card S1/S4 can pass: the limiting factor becomes the free space.
This reproduces the earlier described behaviour of the camera.

## The virtual card, the RAW source and the buttons in QEMU

Run the QEMU instances sequentially: the model reserves a lot of RAM.
Two instances at once with Ghidra exhausted the memory on this computer;
that is a host launch error, not a firmware failure. Do not confuse it with the start check.

```powershell
# They create new local files; existing ones are not overwritten.
& $nikonPython emulator/create_sd.py emulator/.local/my-sd.img
& $nikonPython emulator/sensor_source.py emulator/.local/my-sensor.raw

& $nikonPython emulator/boot_z50.py --image s8 --sd-image emulator/.local/my-sd.img --sensor-raw emulator/.local/my-sensor.raw --prefix my-s8
& $nikonPython emulator/control_z50.py --image s8 --sd-image emulator/.local/my-sd.img --keys menu,status --interactive --prefix my-controls
```

The card is 512 MiB, MBR and FAT32. QEMU connects it via SDHCI; `snapshot=on`
preserves the base file. The controller shows the presence of the card (`present-state`
bit 16). This is separate from a successful FAT mount and a MOV write: the current
Z50 boot did not prove them. The large/small free volumes for the time calculation
are set in the functional bench `--free-gib`; they are not attributed to this 512 MiB card.

The RAW is a deterministic test picture 2780×932, LE16, stride 5568, 12-bit
values. It is connected to the existing experimental ingress of QEMU taken from the Z30.
Its format and the hardware protocol of the Z50 are **not confirmed**. The transfer happens
only at the expected register configuration by the guest; the ISP completion IRQs are
not faked. `sensor_evidence.raw_transfers=0` in a verified run means
the pixels have not reached the firmware yet. `--preview-pattern` is a separate feed
of a ready NV16 preview; it bypasses the matrix and does not serve as a recording check.

The virtual remote: `menu`, `quality`, `up`, `down`, `ok`, `high`, `normal`,
`status`, `probe`, `quit`. The buttons call the stock APIs in the InitTask context;
this is not an emulation of the microcontroller behind the physical buttons. Up/down/OK are linked to the events
`0x247/0x248/0x270` via the quality-page tables. `probe` launches a separate
functional test of HIGH/NORMAL, not the record button of a real camera.

A verified limitation: `normal` returns without changing the property `0x151c`,
therefore `input_effect_verified=false` and the exit code is 1. `quality` in the current
UI state does not return within 10 seconds; this is preserved in the audit. A direction
command without an observable state change has an unknown result.
The remote does not draw the Nikon menu by itself: a PNG is saved only at a real
GPU frame. In the verified new runs there are no frames.

The logs are in `emulator/.local/<prefix>/`. At a repeated launch a timestamp is added to a busy
prefix: old frames are not presented as new ones. `--observe-seconds 10`
in `boot_z50.py` continues the execution after the checkpoint. `boot.json` separates its achievement from
a hardware verification. `session.json` contains every action and the registers.

After changing the C model it can be rebuilt locally:

```powershell
& $nikonPython emulator/prepare_z50.py
$env:CHERE_INVOKING='1'
$env:MSYSTEM='MINGW64'
& ./.toolchain/msys64/usr/bin/bash.exe -lc 'cd <workspace-path-in-msys-form> && bash emulator/build-windows.sh'
```

`prepare_z50.py` is the overlay generator. The bootloader changes are preserved in it;
the generation must not lose the support of the research SHA/sizes.

**The NOR-flash model (2026-10-30, optional).** `--device-env Z50_NOR_FLASH=1` enables
the protocol of the stock flash driver (RAM `0xc29e0000`): auto-selection, CFI, a buffered write
`0x25…0x29`, sector erase, reset — on `0x10000000–0x1001ffff` and `0x12020000–0x13ffffff`.
The ID/CFI (64 MiB, a 128 KiB sector), the erased initial state and the instant completion are
hypotheses, printed by the line `Z50_NOR_HYPOTHESIS`; the operations are `Z50_NOR_PROGRAM/ERASE`.
Without the variable the behaviour is the former one. The live-view launch recipe transferred from z7-qemu:
[`emulator/lv_assist_probe.py`](../../../workspace-2026-12-16/emulator/lv_assist_probe.py) (details — [`research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md), step 15).

## Running a recording in the full QEMU: `record_probe.py`

```powershell
cd emulator
& $nikonPython record_probe.py --image s8 --sd-image .local/sd-lab.img --seconds 20 --output ../reports/record-probe-s8.json
& $nikonPython record_probe.py --image stock --sd-image .local/sd-lab.img --seconds 20 --output ../reports/record-probe-stock.json
```

The probe boots the firmware and sets `0x151c` (HIGH=1 / NORMAL=0). Then it passes
to the real recording-control task **MOVS_RM** (`0x1026cc80`) a request of 0x70
bytes, the same one the recorder builds: `0x1026cf3e` (preparation, event 1),
then `0x1026cf94` (start, event 2). Hardware breakpoints stand on the whole path;
the stages, the notifications `0x1048d092(0,id,status)` and the encoder parameter
block get into JSON.

How the path is arranged (verified by execution in QEMU):

1. `0x1026cb6e` — the start check; `0x1026cc4a` accepted / `0x1026cc36` refused.
   The default value `--recordable-ms 1500000` is below both limits
   (stock 1 799 000, S5+ 7 500 000). From 7 000 000 the stock rejects the request,
   and the comparison with the stock loses its meaning.
2. The multiplexer (`0x10277ef0` → `0x10277d18`) copies the request to itself into `ctx+0x7c`
   and opens the container `0x1028948a` with the path `request+0x1c`.
3. MOVFS (`0x10294be8`) puts the request into the queue of the task **MOVFS_R**
   (the handler `0x10294806`), the answer arrives by the callback `0x43060001`.
4. The encoder: the parameters `0x10276bec` (+8 max., +0xc average bitrate),
   the buffer layout, `0x10292d32` — the assignment to the codec service.
5. The notification `0x43040100` with status 0 — the preparation succeeded (stage 1).
6. The start `0x1026cfc0` → `0x10277276` sends event 2 to the encoder task and
   waits for flag 4. In stage 1 the task only memorises the postponed start and
   answers on the event `0x10`, when `0x10276a8c` receives the readiness from
   the codec service (`0x10291e92`/`0x10292a12`, the transport `0x1024ee..`).

The pitfalls where time was already lost:

- `0x01000152` and the like are kernel object IDs (the T-Kernel style, SVC #6).
  `0xffee0000` = `E_ID`. The task descriptor: `+0x00` the task ID, `+0x18` the name,
  `+0x20` the flag ID, `+0x2c` the handler. An empty descriptor = the task was not created.
- The checkpoint `0x100531bc` is passed only by thread 01. For a call on thread 02
  there is `call_on(..., '02', ...)` via the entry `0x10172d3e` (a delay).
- A woken task may run on another core even before the return of the guest call.
  Therefore the breakpoints are armed for the duration of the call (`traced_call`).
- NULL instead of the file path leads to a `strncpy` from address 0 in MOVFS and a jump
  into the exception handler (the PC in RAM near `0xc29e059x`). The path lies at
  `0x11e13400` beyond the end of the EG and survives the call. The firmware has its own
  journal `A:\CPUEXCEP.LOG`.
- The life cycle of the video mode (`0x1052fae8/af8/b22/b2e`, mode 3) and MOVFS
  (`0x1052f6de`) already run at the QEMU boot. The task of the recorder
  module (`0x10255f4a`, object `0xc18169e4`) is not created in QEMU, therefore
  the request is fed directly into MOVS_RM, bypassing the menu/recorder.

### The result as of 2026-10-30 (`reports/record-probe-*.json`)

| Image | 0x151c | Start check | Preparation | The encoder received, Mbit/s | Start |
|---|---|---|---|---|---|
| stock | 1 / 0 | accepted | `0x43040100`=0 | 144/120 (`…00449508000e2707…`) | waits for the codec service |
| S8 | 1 | accepted | `0x43040100`=0 | 180/150 | waits for the codec service |
| S8 | 0 | accepted | `0x43040100`=0 | 144/120, byte for byte as the stock 4K | waits for the codec service |

At this boundary the emulator still stops for **all** images: the codec
service (a separate processor/service) and the matrix → ISP pipeline are not modelled,
there are no frames. The codec model must return the readiness into `0x10276a8c` and then
deliver the stream to the multiplexer. Such an answer must be an explicit model
in the report, not a silent success. Important: S8 NORMAL feeds the codec the same
block as the stock 4K, which records on the camera. Therefore a single codec model
will not explain the S8 NORMAL refusal. It must be searched before MOVS_RM, in
the recorder and the UI with `0x151c`=0, and this path is not created in QEMU yet.

## Hints from the WonderLantern emulators (github.com/WonderLantern, read on 2026-10-30)

There is no Z50 and no Cortex-A9/EXPEED 6 there. The T-Kernel IDs, `0x151c` and 29:59 are
also not mentioned. What is useful:

- **zr-qemu** — the only one with a working video recording (ZR, EXPEED 7):
  the Nikon codec is not executed, the stream is made by x265/x264 on the host, the card is exFAT,
  the RAW comes from a static RGGB picture (`tools/make_cmos.py`), the state every
  2 s into `video-recording-live.json` via QMP. A model for our codec model.
- **z30-qemu** — the closest relative (dual-core, the host calls the firmware
  functions at the task checkpoints; this is our `upstream/z30-qemu`). In
  **wonder-lantern-z30** `docs/modules.md`: an inter-core service waits for the answer
  of the other core and hangs infinitely without it. There is no timeout, as with us.
- **wonder-lantern-z30** `docs/bitrate-slowmo-uncap.md`: the Z30 mode table
  `0x10713154` (30 records of 0x1C, +0x14/+0x18 the bitrate), the encoder opening
  `0x102DFBFE`, the 125 min limit `0x10290408` = 7 501 000 ms. Why 125 min:
  the index tables of 15 750 records, about 131 min. The codec is H.264 High CAVLC.
  The 1080p profiles: Balanced 84/70, 48/40 (as in our S7/S8); High 108/90, 72/60.
- **z6-qemu**: `probe.call_fixture` records the CPU of the call and of the return, because
  the function may return on another core. **z9-qemu**: the rule "do not turn an unknown MMIO
  into zero or success", QOM properties of the engine states, WFE/SEV between the cores.
- **z63-qemu**: keys via QMP `qom-set mcu-keys` (`menu`, `ok`, `movie`, …),
  TCG tracing plugins (`z63log`, `z63ftrace`). An idea for our
  `control_z50.py`: a real button via an MCU model instead of API calls.
- **nikon-fw-key-tool**: the decryption of the Z 50 firmwares (the old scheme); the packing
  only of Z 8/Z 9.

### The path through the recorder module (`--via recorder`)

```powershell
& $nikonPython record_probe.py --via recorder --image stock --firmware ../output/install-safe/EG1630SA.BIN --sd-image .local/sd-lab.img --seconds 12 --output ../reports/record-rec-s10.json
```

The recorder task is **MRAP_M** (the handler `0x10255f4a`, the object `0xc288fbd0`;
the object address is taken from the self-event `0x10255fb0`). The event `0x10` →
`0x10255b2c`: `0x10255756` assembles the state `0xc288fc70` from the snapshot
`0xc288fe10` (the flag `+0x50` = 1 is mandatory, otherwise the configuration is invalid),
then `0x102552cc(mode, 1, state, out)` — **the recording permission check**:
`out+0` = allowed/not allowed, `out+4` = the mask of reasons (`0x800` the general "not ready": the slot,
the RTC date, the flags `+0x88..+0x9c`; `1/4/0x10` — the state of the card slot `+0x78`/`+0x38`;
`2/8` — `+0x38`; `0x20/0x40/0x80` — `0x10256bdc(3/2/1)`). The quality is not read by this
check.

The result on S10 in QEMU: HIGH and NORMAL identically, a 4K configuration and native ★,
the refusal `0x801` (the card is not mounted by the firmware). To go further, a card is needed
that the firmware in QEMU sees as ready (SD → FAT → slot).

### The cause and the bypass: `0xb04` → `0x151c` (S11)

The menu item stores the selection in `0xb04` (the cell `0xc24e9708`). The callback
`0x1014cdb6` (the conversion description `0x1130931c`: `0xb04` → `0x151c`, depends
on `0xb01` the size and `0xb02` the frame rate) copies the value into `0x151c` (the cell
`0xc24df40c`) and in 4K 30/25/24p sets 1. In S6–S10 the patch `0x1014cdfa` removed this
coercion, `0x151c = 0` appeared in 4K, and the camera answered "Recording cancelled"
(the same message as at the old 29:59 wall). S11 keeps the coercion stock
and takes the lowered bitrate from `0xb04`. `recording_lab.py` now stores `0xb04`
(`MENU_QUALITY`), `record_probe.py` writes both cells.

### The camera: S10 4K "normal" does not record

S10 keeps the stock forced ★ and the identical bitrate, therefore everything
after the recorder matches between HIGH and NORMAL. Something that reads
`0x151c` outside the recorder blocks it. A candidate is the rule/expression engine in the data:
the headers `(the number of tokens, a pointer)`, the tokens are property IDs, constants and
the operations `0x400001xx/0x400003xx`. The expression `0x113092f4` (10 tokens):
`0x1a0c, 0xb04, 0x151c, 0xb01, 0xb02, 0x40000100, 0xb03, 0x1e14, 0x1e1c, 0x2`
(`0xb01` is the frame size, the menu rule `0x48` = "`0xb01` == 2", that is, 4K).
The next step: find the evaluator of these expressions and compute the result for
4K ★ and 4K "normal".

The files from the camera ([`tools/inspect_movie.py`](../../../workspace-2026-12-16/tools/inspect_movie.py), `reports/sample-movies.json`): all the
clips are H.264 High; 4K — level 5.1, 1080p — 4.1/4.2; GOP 15 (30p) and 30 (60p).
SPS/PPS do not depend on the quality: in 1080p "normal" 11.8 and ★ 40 Mbit/s give
the same SPS. The codec receives from the quality only the bitrate.

### A recording starts in QEMU: the frame timer (2026-10-30)

```powershell
& $nikonPython record_probe.py --image stock --firmware ../output/install-safe/EG1630SD.BIN --sd-image .local/sd-lab.img --seconds 15 --timer-hz 50000000 --output ../reports/record-probe-s13-timer.json
```

The encoder was waiting not for the codec but for a **hardware timer**. The encoder setup
registers the callback `0x10276b32` via `0x1048ce3c`, and `0x1048cd9a` arms
counter channel **10**: `0x100de914` → `0x1005b88a`, the configuration byte 0,
the terminal `0x1974ec`, the periodic mode. On firing `0x1048cd8a`
calls the callback `(1, 0)` → the event `0x10` to the encoder task → "encoding".
The period is 1 668 333 ticks = 1/29.97 s at 50 MHz.

The counter model from the Z30 clocked only the byte `0x31` (1 µs). The generator
`prepare_z50.py` now adds `z50_channel_tick`: byte 0 is clocked at the frequency
`Z50_TIMER_CLOCK0_HZ` (off by default, the hypothesis is written to the journal
`Z50_TIMER_HYPOTHESIS`). The probe passes it via `--timer-hz`
(`Session(device_env=...)`).

The result (S13, HIGH and NORMAL identically): channel 10 fires every 33.37 ms
(IRQ 182) → the callback → the encoder start returns → the multiplexer start →
**MOVS_RM in stage 2 ("recording is in progress")**, the notifications `0x43040100`=0,
`0x43040108`=3, `0x43040109`=0, `0x43040101`=0. The multiplexer is polled
about 23 times per second. After a few seconds the model stops at an
unknown register: `Z50_LAB_UNMODELED read 0x240704f0 pc=0x102bed0c`
(the accessor of the H.264 driver `0x102bed0a`: the base in `r0` + an offset from a literal;
nearby `H264EV1` `0x102bee20` and the task creation `0x102becde`). No frames,
no stream is encoded, no MOV is written.

**The next step — a model of the H.264 register block `0x24070000`:** the driver
protocol (`0x102bec..`/`0x102bed..`), the interrupt (`H264DINT`), the events
`ENCEVENT_H264BUFFER0/1_ENCODED`. The encoding is x264 on the host, like Wave5 in
zr-qemu. The model must mark itself as a model in the journal and in the report.

### The block `0x24070000`: the driver trace (`--h264-trace`)

`Z50_H264_TRACE=1` (the probe: `--h264-trace`) enables in the generator a register file
for reconnaissance only: writes are stored, reads return the stored value, every
access is logged as `Z50_H264_TRACE`. It encodes nothing. The window
`0x24074000–0x24074800` is excluded: it is the modelled platform-preservation
window, and the hook broke the boot.

The whole trace over 25 s of recording (S13, stage 2) is 20 accesses via the accessors
`0x102bed04`/`0x102bed0a`: a read `+0x4f0`, writes `+0xc00 = 0x800`,
`+0xc24 = 0x1ffeb0`, `+0x4fc = 0`, then a bitwise enabling
`+0x4f0: 0 → 8 → 0xa → 0xb → 0xf`. It resembles the enabling of the clocking and the reset
of subblocks, not the codec core. After that the firmware stays in recording and waits
for frames. The codec model makes sense to build together with the frame pipeline
(matrix → processing → encoder, where the events
`ENCEVENT_H264BUFFER0/1_ENCODED` fire). In QEMU this pipeline does not exist yet
(`sensor_source.py`: 0 transfers).

### The full MMIO journal around the recording start

```powershell
& $nikonPython record_probe.py ... --timer-hz 50000000 --h264-trace --device-env Z50_SERIAL_DMA_TRACE=1
```

Arbitrary device parameters are passed via `--device-env Z50_KEY=VALUE`;
in the code `extra_env={'Z50_MMIO_QUIET': None}` removes the "quiet" mode and gives
the full journal. The start mark is `Z50_COUNTER_START channel=10`.

After the recording start (S13, 8 s): `0x04281000` W ×2456 (pc `101d927a/92b2`),
`0x04282014` R ×774 (pc `101af104`), **`0x2016c010` R (byte, bit 1) ×614,
pc `0x1026931e`** — a poll in the recording module. The model returns 0; the purpose
of bit 1 (frame or data readiness?) is not confirmed. Also `0x2b000010` R ×253.
There are no commands to the matrix over the serial interfaces after the start, and none
at boot either: the capture pipeline (TG, matrix, RAW DMA, ISP banks) is not started
in QEMU, the live view is not real. Therefore the 4K readout mode cannot be
captured dynamically yet.

Without `--h264-trace` the run stops at `0x240704f0`, so for long runs this flag is mandatory.

### Step 1 (the card): what was found

- The card state for the recording module: a byte per slot in `0xc18e70ec` (the literal
  `0x1026eb70`). `1` — mounted, then `0x1026e7f8` requests the FS data
  via `0x1032e9d0`; `2` — another state; `0` — no card.
- It is written by the FS notification handler `0x1026e398(id, payload)` (the pointer in
  `0x1026eb8c`): `id 0x4390022` and `0x439002e` → 1, `0x4390023` → 2. The second
  receiver of the same IDs is `0x1007637c`. The sender was not found: the ID is not assembled
  via `movw/movt`, and in the literal pools of the code it exists only at the receivers.
- In QEMU the byte stays `0` both with a card image and without it. At the same time SDHCI
  shows an inserted card (`0x2a100024` = `0x01ff0000`; without a card
  `0x01fa0000`). Hence the software SD/FS stack of the firmware does not start
  the card initialisation, and the recorder sees the mask `0x801`.
- The protocol level of SD is around `0x102a9e22…0x102aa674` (the commands with
  a timeout of 2000). The addresses `0x102aa2d4/0x102aa270` in the model comment are
  places inside functions, not entries. Setting breakpoints on them is useless.
- The `A…Driver`/`B…Service` table near `0x11e0ae00` — the categories of the debug
  journal, not an initialisation table.

**Card detection via GPIO (by analogy with nikon-z62-qemu).** In the Z6 II
(also EXPEED 6) the card is detected by the GPIO resource `0x5B` = `04282014` bit 14,
active low. In the Z50 the pin descriptor `0x5B` is the same: `0x11c29b9c`,
the register `0x04282014`, bit 14. The Z30 model returned in this bit what
the firmware had written (`0xffff0001`, bit 14 = 1, "no card"). The generator now
in `z50_setup_access` sets bit 14 = 0 if an SD card is connected to
controller 0, and writes to the journal `Z50_CARD_DETECT … source=z62_qemu_analogue`.

The result: the bit is read as "a card is present", but the slot stays `0` both with 4 GiB and with
512 MiB. At boot the universal pin read `0x101af0fa` accesses
bits 6, 9, 11, 12, 13 of the register `0x04282014` and the bits of `0x04282018`/`…1c`,
and never reads bit 14. Probably the card is detected by an interrupt on
a pin change, not by polling. The next step: find the GPIO interrupt handler
for the resource `0x5B` and feed the "card inserted" edge in the model after
the boot. False leads: `0x101174c2` — the general configuration of the pins `0x56…0x5d`;
`0x102f2d04` → `0x102ae66c` — the event number `0x5b`, not a pin.

**GPIO interrupts and card insertion.** The pin descriptor (0x38 bytes): `+0` the resource,
`+4` the bit, `+8` the data register, `+0xc`/`+0x14`/`+0x18` the control registers, `+0x20`
"has an interrupt", `+0x24` the index, `+0x28` the IRQ, `+0x2c` the handler. The card
`0x5B`: index 7, IRQ `0x48` (72). The controller `0x0426f000`: `+0` the mask, `+8`
the pending, `+0x10` the reset by writing a one, `+0x14` the polarity, `+0x18` the mode;
IRQ = 65 + index. The driver methods: `0x101af224(desc, cfg)` configures
(reads the pin level, sets the polarity and the mode), `0x101af2ae(desc, masked)`
masks or unmasks; `0x101af0fa` reads the pin. The generator models
this controller if an SD card is connected: it stores the registers, writes the journal
`Z50_CARD_GPIO … pc= lr=`, and at the first unmasking of index 7 after
10 ms sets "pending" and IRQ 72 (`Z50_CARD_INSERT_EDGE`).

The result: at boot the firmware configures the indices 0, 2, 3, 4, 5, 6, 9,
the final mask `0x82`. It does not configure index 7 and does not unmask it.
The card interrupt enables the storage driver, and it is not started in QEMU.

**The storage initialisation is not called.** `0x10283f48` → `0x10290398`,
`0x1028f212`, the SD host initialisation `0x102a8ce4` (the resource `0x149`) — none
of them executes, neither at boot nor 20 s after. A direct call of `0x102a8ce4`
only from `0x10283f60`. There are no pointers to `0x10283f49` either in ROM or in RAM
`0xc1800000–0xc1c00000`. The block-device operation table `0x11d0eb80`
lies in a data section that is copied into RAM. The next step: the Ghidra call graph
of `0x10283f48` (indirect calls) and the condition under which the storage
module starts (a mode life cycle, like `0x1052fa42`, or a power or MCU event).

**A correction (2026-10-30, the second session): the storage starts, the card is held by the `CARD` module.**
The `0x10283f48` branch is not used in this boot; the working driver is another one
(`0x10252a78` attach, `0x1026b150` polling, the register `0x2b000010`). The blocking is higher:

- The handler of the `CARD` module `0x1023fb2a` (the descriptor `0x112b65ac`): the event `2` —
  initialisation, `3` — a card is present (`+0x10 = 1`), `0x12` with a non-zero argument —
  permission (`+1 = 2`). Only with both flags is `0x1023f85a` (start) called.
  In QEMU `2` and `3` arrive, and `0x12` — never.
- The events are the global bus `0x1005eb10(id, arg)` (asynchronously) and `0x1005eba6`
  (synchronously), the dispatcher `0x1005eb3a`. The event `0x12` is sent only by `0x10241768`
  upon the message `0x05020101` (the argument = `data[4]`, once).
- `0x05020101` is published by the power machine of the ExMCU driver `0x1005d4e0`, case 3
  (via `0x1005d426`). The entry into it is only the slot `+0x54` vtable `0x11d286d4`
  (`0x10058c08`). In QEMU `0x10058c08`/`0x1005d4e0` are not called at all.
- With `Z50_EXMCU_TEST_DEVICE=1` the firmware sends exactly one packet — family 1,
  version: `01010000 "02.60.00" … "Z 50"` (24 bytes, type 8, `0x10059a9c`), waits
  for flag 4 up to 1000 ms (`0x10059ae6`) and then sends nothing.
- The ExMCU reception: the check `0x1005c646`, the handler `0x100590ea` (byte 0 —
  the family 1…0x11, byte 1 — the channel 1…3, `+2` the length, `+0xfc/+0xfd` fragments),
  the family dispatcher `0x100592e6` over the table `0x11367d8c` (16 bytes: index,
  register, receive, codec). Family 1: receive `0x1005980e`, the codec in RAM
  `0xc18da4d0` (`0x1024331d…`). The MCU→EG commands 10…19: 17 → `st[0]`, flag 1;
  **18 → `st[1]`, flag 4 (the version answer)**; 19 → `st[2]`, flag 8; 15 — 8 bytes
  into `st+0x18`; 10/11/13 → the callback `0x10059587` (the IDs `0x03040001/2/3`),
  12/14/16 → `0x1005953d` (the flags `0x100…0x20000000` of the group `0xc2972274`).
  The state of family 1 is `0xc18fb1ac`.

**A debugger check (a substitution, not a model):**
`storage_probe.py --post-event 0x12:1` calls `0x1005eb10(0x12, 1)` and records it
in the `debugger_fixtures` of the report. The result (stock, 4 GiB, `reports/storage-permit.json`):
354 SD commands, 8178 reads and 4 block writes (`0x904800`), the FS notifications
`0x439002d`×2 and `0x439002e`, the slot byte `0xc18e70ec` = **1**. Hence SDHCI,
the SD driver and FAT work in QEMU, and only the permission from the MCU is missing.
This does not prove video recording and does not replace an MCU model.

**The card is written (2026-10-30, two errors of the QEMU SD model fixed).** At
mounting the firmware checks the writing (`0x1025fab2`): creates a file, writes 512
bytes, closes it. In QEMU the write returned `0x80005013`, the mount —
`0x04390088`, the medium status 2 → slot 3 → the recorder mask `0x8`. The reasons:

1. SDHCI raised "transfer completed" together with "command complete". The Nikon
   driver clears this early bit and waits for the real one. The generator patches
   `hw/sd/sdhci.c`: the write completes after the "programming" of the card (DAT0 busy),
   3 ms by default, `Z50_SD_WRITE_BUSY_US` (0 — disable), the journal
   `Z50_SD_WRITE_BUSY`. 200 µs is too little: the driver does not make it (icount shift=6).
2. `ACMD22` (`SEND_NUM_WR_BLOCKS`) per the SD specification returns the counter with the
   most significant byte first; QEMU — in host order. The driver saw `0x01000000` instead of 1 and
   repeated the write. The generator patches `hw/sd/sd.c`.

The result (`storage_probe.py --post-event 0x12:1 --sd-writable-copy`, stock,
4 GiB, `reports/storage-acmd22.json`): the write check `0x04390080`, the medium
status 1, the FS notification `0x04390022`, 41 block writes. The firmware itself
created `/NIKON001.DSC` (512 bytes), `/DCIM`, `/NIKON/Z_50` (`fat_list.py`).
`--sd-writable-copy` writes into a one-time copy `.local/<prefix>-sd-written.img`;
the source image is not opened for writing. The copy is deleted after the run (the list
of the created files is already in the report); `--keep-sd-copy` keeps it. At the start
old copies are deleted unless a running QEMU holds them. The base images
(`sd-lab.img`, `sd-4g.img`) are not touched.

The recorder (`record_probe.py --via recorder --card-permit --sd-writable-copy`):
slot 1, the mask `0x801 → 0x810`. The card is no longer the cause of the refusal. What remains: `0x10`
(slot 5, the remaining `+0xbc` = 0, `0x1026ee8e`) and `0x800` (`+0x18 = 0`, the flags
of the mode from `0x10256c84`, present before too). No MOV was written.

The card still requires the `0x12` event from the debugger: the MCU path is not modelled.
An analysis of family 1 (the codec `0xc18da4d0`): the wire-id → the index `id<0x10 ? id :
id<0x20 ? id-3 : id-0xf`. EG→MCU id 1 — the version (`0x102433da`); MCU→EG id 2 —
the MCU version (`0x10243418`, the length 0xe/0x18, type 10), id 3 — a status of 0x6a bytes
(`0x10243464`, bit flags), id 5 — type 0xc, id 9 — the state 0…10 (type 0xe),
id 0xb — type 0x10, id 0x11 — type 18, id 0x13 — type 0x13, id 0x15 — type 0xf.
`Z50_EXMCU_SYSTEM=1` (with `Z50_EXMCU_TEST_DEVICE=1`) answers the version with a packet
id 2 (`"02.10.00"`, `"Z 50"`) — the firmware accepts it (type 10 in `0x1005980e`).
`Z50_EXMCU_SYSTEM_PUSH=hex;hex` — packets for reconnaissance. Observations: id 0xb →
the firmware sends id 0xc (the length 1); id 5 and id 9 → a write into the NOR flash
(`0x10000aaa ← 0xaa`, AMD, the code from RAM `0xc29e052e`); the flash is not modelled,
QEMU stops. The values of id 5/9 are guesses; the model is not built upon them.

**Card permission from the MCU model, without the debugger (2026-10-30).** The chain: the status
of MCU family 1 id 3 (exactly 0x6a bytes, the codec `0x10243464` → type 0xb) →
`0x03040002` (`0x10059586`, a copy of 0x24 bytes) → the APPCTL message `0x02000000`
(`0x1005c8a8`, a copy into `+0x13c`) → the event 3 of the power machine (`0x10058c08` →
`0x1005d4e0`, `tbb` → `0x1005d664`) → `0x1005d426(obj, 0x05020101, data)` →
`0x10241768` → the event `0x12` to the `CARD` module. `Z50_EXMCU_SYSTEM=1` now after
answering the version sends this status with zero fields (the journal
`Z50_EXMCU_SYSTEM_STATUS … fields=zero hypothesis=1`; `Z50_EXMCU_SYSTEM_STATUS=0`
disables it). The field values are not modelled: the firmware is satisfied with the packet itself.

The check (`storage_probe.py --device-env Z50_EXMCU_TEST_DEVICE=1 --device-env
Z50_EXMCU_SYSTEM=1 --sd-writable-copy`, stock `57e834fa…`, 4 GiB,
`reports/storage-mcu-model.json`): no `debugger_fixtures`, the CARD events
`2, 0x12, 3, 0x13, 0x15`, slot 1, 383 SD commands, 41 block writes, created
`/NIKON001.DSC`, `/DCIM`, `/NIKON/Z_50`. Not modelled: the EG→MCU requests
of family 1 №8 (the length 5) and №10 (the length 8): no answer, in the journal
`Z50_EXMCU_SYSTEM_UNMODELED`. Video recording is not proven by this.
Note: the GPIO card model is disabled under `Z50_EXMCU_TEST_DEVICE` (both are on `0x0426f000`).
Ghidra: Thumb targets in `-Targets` are written with bit 0 (`0x1005d4e1 name`).

A GitHub search "nikon MCU" (5 repositories): `Pinksert/D90|D200|D300|D300S-firmware-analysis`
— a static analysis of the A images (the IO coprocessor) / B (the main one, Fujitsu FR),
CRC-16, the XOR decryption of the D300S. There is no EXPEED↔MCU protocol and no Z-series one.
All 9 repositories of the author are DSLRs on Fujitsu FR, except the `yiyin` fork. Applicable to the Z50:
- The CRC of the segments is CRC-16/XMODEM (`binascii.crc_hqx(data[:-2], 0)`, BE16 at the end),
  the same parameters as the Z50 module trailer.
- `NIKON001.DSC` in the card root is created by the D300 firmware too — the same as our Z50 in QEMU.
- `D300-emulator-analysis`: an emulation at the function level, uITRON event flags,
  the B→EXPEED bus bitwise (a command = the register | `0x80` read, LSB first,
  the heartbeat `0xA6` → 7 bytes). The same approach as ours: model the peripherals by protocol.
- Picture Control NP3 (`NCP\0`, a TLV chain) — the Z-series format; the curve is 257×BE16,
  the slider bytes `01 01`, otherwise the curve is silently discarded.
The rest (the A/B headers, the FR addresses, the D300S XOR keys, the D300 PTP) — DSLR only.

[NikonUnlock](https://github.com/summershrimp/NikonUnlock) (Z6/Z7, Z6 II/Z7 II):
the service mode via PTP (`0x94FD/FE/FF`, `F001` the entry, `F02D` the reading of the item8 block
`0x1FFFC`, `F030` the commit, `C102/C052` HDMI RAW); it does not patch the firmware. The Z50 is
not there; in the Z50 EG no `movw` with these codes were found (except `0xc102` in `0x1032b7ca`),
therefore for the emulator it is useful so far only as a USB/PTP reference.

**A review of GitHub "nikon z30" and "Nikon Z" (pages 1–11, except 8 and 10 — HTTP 429).**
Neither the MCU protocol (family 1, the boot) nor an SD-recording emulation exists in any of them.
Useful for the future:
- `ha1vk/wonder-lantern-z50-firmware` — a Z50 C2.60 patch (the same SHA-256
  `57e834fa…`), the shutter sound in silent mode; the files `SHUTTER.WAV`,
  `WL-SOUND.CFG` (PCM 8 kHz mono 16 bit ≤1.08 s). The hook addresses are not described.
- `PuzzleFF/zfc-patchkit` (Z fc C1.81, EXPEED 6): a mode table of 30×0x1C bytes
  (`+0` (h<<16)|w, `+4/+8` fps, `+0x14/+0x18` max/avg bps, the low word `+0x10`
  — the quality mask), the mapper `0x103543DC` (in the Z50 — `0x103543c4`). There are no caves
  ≥64 bytes; appending to the end of the module with a CRC recalculation was accepted by the camera; the trampoline
  `ldr.w pc, =addr`; a Thumb→ARM jump via a register caused a watchdog reset.
- `WonderLantern/nikon-fw-key-tool`: the container — a SHA-1 of the header, a catalogue
  of the modules (a name of 16 bytes, BE32 offset/length), each module ends with a BE16
  CRC (poly 0x1021, init 0 = `binascii.crc_hqx(data, 0)`), the XOR tables T1/T2/T3
  (not published); the Z50 is supported for decryption.
- `xtd1145/z6ii-fw-lab`: an MCU model of a Cortex-M4 (STM32F4: flash `0x08000000`,
  SRAM `0x20000000`, RCC `0x40023800`, GPIO `0x40020000+0x400*n`, USART
  `0x40004400/0x40011000`) — a template if running `ex1630_021000.bi` entirely.
- Nikon PTP (`laoziocean-code/z-cloud-ai`, the Z30 04b0:0452): `0x90CC/0x90CD`
  Picture Control, `0x9201..0x9203` live view, `0x920A/0x920B` video,
  `0x9207` shooting into SDRAM; the service mode (`nikon-z-region-unlock`, Z5/Z fc)
  — a settings block of ~128 KiB, byte 16 — the languages.

A 4 GiB image (in the Z6 II a 4 GiB one mounted, while a 512 MiB one did not):
`create_sd.py emulator/.local/sd-4g.img --size-mib 4096`.

**What is needed for a MOV in the emulator (in order):**
1. Card readiness for the firmware: the recorder sees the mask `0x801`;
   a FAT mount by the firmware is not confirmed. SD — the stock SDHCI of QEMU without
   a journal, an image with `snapshot=on`.
2. The H.264 core: the core registers are not found yet. `0x24070000` — only
   clocking and reset. Candidates: the status `0x2016c010`, the events
   `ENCEVENT_*` (the banks A/B, the buffers 0/1, VD).
3. A frame source: a model of the TG/VD and of the ISP banks with a synthetic picture
   (a static image or a repeat), like `make_cmos.py` in zr-qemu.
4. x264 encoding on the host and the delivery of the buffers 0/1 with an interrupt.

### Open gate: what is known (2026-10-30)

- The matrix: the full area 5656×3918, the effective one **5568×3712**, the offsets 72/198
  (`0x1136b184`). The video frame sizes 3840×2160 / 1920×1080 / 1280×720 nearby.
- The live view is read from the matrix by separate modes 1400×932 (3:2) and 1400×794
  (16:9), `0x1136b1c4…`. The tables 5568×3712 / 4176×2784 / 5568×3128 etc. in
  `0x11369af8`, `0x1136b2ac`, `0x1066f7b0` are photo sizes, not video modes.
- The readout mode for 4K is a sequence of matrix registers over
  a serial interface, not a size table. It still has to be found
  (the matrix task and TG, the sending via `0x2c0a….` and `0x2c08….`).
- The codec limitation: H.264 of level 5.1 (as the Z50 writes) allows a frame of up to
  36 864 macroblocks (~9.4 MP). 5568×3712 = 20.7 MP does not fit there.
  3:2 with a reduction, for example 3456×2304 (31 104 MB, 30p — 933 120 MB/s at
  the limit of 983 040), formally passes.
- Open gate needs: a new readout mode at the full height of 3712 lines
  (now for 16:9 about 3128), a setup of the processing and scaling for 3:2,
  a new row in the mode table (the frame size for the encoder and the container).
  There is no model of the matrix and the processing in the emulator; this cannot be checked without a camera.

**Open gate, research step 1 (2026-10-30, stock `57e834fa…`, statics only).**
- The video mode number: `0x1041834c(the rate 0x1521, the size 0x151f, 0x1572)` and
  the same `0x103e7fea`. Size 2 (4K): the rate 4/5/6 → the modes 0/1/2; size 1
  (1080p): the rate 0…6 → 3…9; `0x1572` = 1/2 (slow motion) → 10/11/12.
  13 modes in total. There is no separate 3:2 or full-height row.
- The number is written into the shooting parameters (`0x1040c626(0x18, n)` → the byte `+0x71`
  of the structure `0xc2020eb8`; the reading — `0x1040bdd4(id)`). Only the assembler
  of the shooting settings `0x103387de` reads it (the field `+0x1d9`); part of the fields there is rearranged
  into big-endian, i.e. the structure probably goes to another executor.
- `0x10413b0e`: the mode → a subindex (`0x1065e0c4`: 0…9 the same, 10/11/12 → 3/4/3) →
  the ID lists of 0x1f8 bytes (`0x10654c50` + type·0x30 + subindex·4). What these
  IDs are (the pipeline stages?), is not established.
- The size tables `0x11369af0` and `0x1136b150…` are photo and live view: the full
  matrix 5656×3918, the effective one 5568×3712 (the offset 72/198), the live view
  1400×932 (3:2) and 1400×794 (16:9), the "extended" 5600×3728 / 5600×3148.
  These are not matrix registers.
- There are no Sony-style "address/value" tables (`0x3xxx`) in the EG. There are two
  modules in the firmware: the EG and `ex1630` (the MCU), hence the matrix driver is in the EG,
  but in a different format. The candidates by the service table (`0x11e0a688`, records of 0x18 bytes):
  `CaptureSensorService` (id 2), `SifDriver` (probably the reception of the matrix data),
  `IscDeviceService`/the task `ISCDEV`, `FrontEndService` (`FRONTEND`, `PREPRO`).
- The next step: find where the structure of the assembler `0x103387de` goes, and
  the handlers of `CaptureSensorService`/`SifDriver`. The readout window
  (the lines) and the timings for each of the 13 modes should be there.

**Open gate, step 2 (2026-10-30, statics).**
- The output of the assembler is the global settings structure `0xc20210ac` (150 literals).
  The field `+0x1d9` is read only by the "old/new" comparisons (`0x1033cf48`,
  `0x1033e506`, `0x1033f108`): they set the reconfiguration flags. The driver receives
  the mode indirectly; the static trace breaks off here.
- The second core is **ARM926**: the blob `0x119ec030…0x11c32ef0` is copied into
  `0xc1000000` (the boot loader, the literals near `0x102f9a5c`), the communication via IPCU
  (`Arm926IpcuService.c`, `A926_COM_RX/TX`). Inside: Bluetooth (`CAM_*`),
  `SdDriver.c`, `I2cDriver.c`, `GpioDriver.c`, `UartDriver.c`, a debug console.
  There are no strings about the matrix: the EG configures the matrix.
- The interrupt name table `0x10552920` (a record of 0x20 bytes): `SIF_0…7`, `PPC_0…4`,
  `MIPU_0/1`, `IPU`, `IIP`, `IDMAC_0/1`, `JPEG_*`. SIF — 8 reception channels from
  the matrix. The IRQ numbers are not derived from the table.
- `movw` with the matrix sizes: `0x104aa246`/`0x104aa2b4` (3712/3132, the shift 0x1d0/0x3a0) —
  a recalculation of the 3:2 ↔ 16:9 coordinates (AF/faces?), not a readout. `0x102bf840…` —
  a writing of the structure fields (`+0x12…`) into the registers `0xa60…0xa7c`, `0xc40…0xc64`
  via a function pointer (the block is not identified; 3136…3160 there are offsets, not heights).
- Conclusion: the readout window was not found statically. Next — dynamics: in the emulator
  switch the mode (the properties `0x151f`/`0x1521`: 4K30 ↔ 1080p30) and compare
  the MMIO journals (`--trace-mmio`). The registers that change with the mode are
  the TG/SIF/matrix candidates. If the capture pipeline does not execute in QEMU at a mode change,
  first it must be made to start (a TG/VD model).

**Open gate, step 3 (dynamics, 2026-10-30).** `storage_probe.py --trace-mmio
--call-with 0x1041e100:0x151f,2 --call-with 0x1041e100:0x1521,4 --call-with
0x1041e100:0x151f,1 --call-with 0x1041e100:0x151f,2 --call-wait 6` (the setter
of the property `0x1041e100` → `0x101ec96e`, all returned 1; the phase marks — the offsets
of `devices.log` in `debugger_fixtures`; `reports/mode-diff.json`). In every phase
the same 4 timer registers are written (`0x04281138/140/238/240`) and
`0x04282014`, `0x2016c010`, `0x2b000010` are read. There are no writes into the capture blocks, no difference
between 4K ↔ 1080p: the capture pipeline is not started in QEMU, a mode change does not touch it.
The readout mode can be captured dynamically only after a TG/VD model on which
the firmware will start the capture (the live view). That is the next big step.

**The documents `wonder-lantern-z30/docs` (locally `upstream/wonder-lantern-z30`), what
is useful for the Z50.** There is nothing there about the matrix readout and the ISP video pipeline. All
the `aspect-*` documents are about photo cropping and live view. Useful:
- The method: isolated execution of the stock functions (Unicorn) on synthetic
  inputs and the transfer of the byte differences of a build into the ROM of a running QEMU via gdbstub.
  For geometry this is cheaper than a full emulator.
- The photo cropping lesson: changing the output size without changing the source window gave
  on the camera **a squeeze of the whole frame**, not a crop (the ISP fits the input into the output).
  For open gate: changing only the size in the video mode table is useless. The readout window
  or a source ISP window above 16:9 is needed.
- The Z50 video mode table `0x106459cc`: 30 records × `0x1C`, including the hidden
  720p (the records 20–23), like the Z30 `0x10713154`. The index and the copy: Z50
  `0x103542dc`/`0x103543c4` (Z30 `0x1035566c`/`0x10355754`).
- The encoder stores the maximum bitrate as 16 bits of "kbit/8": an overflow near
  536 Mbit/s, a safe limit near 400. The multiplexer: the index tables of
  15 750 GOP (about 125 min); slow motion has a fixed limit of 3 min.
- The Z30 → Z50 homologues (byte matches, votes): the size selector by the area
  `0x1020BFDA → 0x101e60f6` (42), the internal sizes `0x1020BFC8 → 0x101e60e4`
  (42), the offsets `0x1020C072 → 0x101e618e` (15), the live-view window `0x10197D78 →
  0x1017107a` (17), the entry of the processing requests `0x100EF7B8 → 0x100f7b02` (10),
  the context preparation `0x100EF6DE → 0x100f7a20` (6), the "mode 2" computation (the entry
  minus the fields, the Q16 scale) `0x1024C084 → 0x10224c58` (4, weak). These are candidates,
  not verified functions.
- The windows at the Z30 (and, judging by the tables `0x11369af0`, the same at the Z50): 3:2 `(0,0,5568,3712)`,
  16:9 `(0,292,5568,3420)` (3128 lines, the internal one `(16,300)`), 1:1 `(936,0)`.

**Open gate, step 4 (2026-10-30, Z50 statics).**
- The Z50 geometry getters — a set of short functions `0x101e60e4…0x101e61a0` over
  the tables in RAM `0xc18dbf38` (from ROM `0x11369af0…`): the internal size
  (`0x101e60e4(flag, area, size)`), the output one (`0x101e60f6(area, size)`),
  the offset (`0x101e618e(area)` = the base + `0xcc` + area·4) and others.
- **Video is bound to area 2 (16:9).** `0x10296c06` (near the video recording code)
  fills the metadata record `0x1028b18c(4, 0x1b, …)`: type 9 (or 0xc for the frame
  640×424), the internal and output size by area 0 and the offset
  `0x101e618e(2)` = `(0,292)` for ordinary video. These are the only calls
  of the getters with the constant "area 2". The others (about 60) take the area from
  a setting.
- The photo settings `0x501/0x502/0x503` (area, size, quality) are read near
  `0x103e8d78` and `0x103ebbf0`; this is not video. The Z30 derivative "shooting area"
  `0x189E` in the Z50, by the homology of four places, is `0x15a0` (6 mentions, no direct
  writes via `0x1041e100`).
- The hypothesis for open gate: the video pipeline takes the matrix window from the area-2 tables.
  If the matrix readout window is derived from it, open gate is a video mode with
  the area-0 window `(0,0)`/5600×3728 instead of `(0,292)`/5600×3144, plus an encoder size
  ≤ 36 864 MB (3456×2304). Not verified: who builds the window for the video pipeline
  from these tables, and whether the matrix can read 3728 lines at 30p.
- The next step: find the area-2 consumers in the video pipeline (who reads `0x15a0`,
  6 places: `0x1043fed4`, `0x1044010a`, `0x105412e6`, `0x105416c4` etc.) and
  play them isolated (Unicorn), as for photo in the Z30.

**Open gate, step 5 (2026-10-30).**
- `0x15a0` — a 0/1 setting (`CaptureCapability` `0x1014d36a`, the menu `0x1054…`),
  not a video window. The hypothesis about it as a derivative of the shooting area is withdrawn.
- `watch_probe.py` (new): watchpoints on reads via gdbstub (`Z3`),
  a PC/LR journal, `--set ID:VALUE` (the setter `0x1041e100`) between the windows,
  `--from-start`. A self-check: `0x04282014` — 200 reads (`pc 0x101af104`).
  The area tables in ROM: the offsets `0x1136b250 + area·4` (area 2 =
  `0x1136b258` = `(0,292)`), the internal 5600×3728/5600×3144 in `0x1136b270`/
  `0x1136b27c`/`0x1136b2f4`. From the reset and after a change of `0x151f` — **0 reads**
  (`reports/watch-area*.json`): nobody requests the geometry in QEMU, the live view
  and the capture do not start.
- The blobs that the EG copies at boot (the journal `Z50_COPY_COMPLETE`):
  `0x119ec030 → 0xc1000000` (ARM926), `0x11c5a700 → 0x80100000` (0x3540, the string
  `xevavc` — the AVC codec microcode), `0x11c5dc40 → 0x80100000` (0x57e30),
  `0x11cb5a70 → 0x80180000` (0x57a20, tables), `0x11c32ef4 → 0x80300000`
  (0x27800). The area `0x80xxxxxx` is the codec processor, not the matrix.
- The first copy `0x10000000 → 0xcc400000` (0x300000) starts with 128 KiB
  `0x10000000–0x1001ffff` that are absent from the update: this is the persistent flash
  memory of the camera; in the emulator it is erased (`erased_prefix=0x20000`, `0xFF`). The control
  of the shadow copy: `0x101aa94c…0x101aaa9e`, the address translation `0x101ee4ce`.

**The zr-qemu documents (`upstream/zr-qemu/docs`), what matters for the Z50.**
- For the Z9/ZR **the sensor program, the parameter tables and the calibration are not part of
  the main firmware** ("some sensor resource bodies are absent"). The emulator substitutes
  a synthetic ROM parameter image and, for example, a line time of
  16.667 µs (the factor 1200). Hence for the Z50 the main hypothesis: the matrix
  readout modes lie in the persistent flash memory (128 KiB under the EG and/or NOR),
  which is why they were not found in the EG. Then open gate requires either data from the flash memory
  of this camera, or EG code that itself substitutes the readout parameters.
- Their order of reviving the capture: "the source gateway → the active state of the processing →
  the full output bank", the DMA of the matrix frames, the MCU/GPIO peers with a confirmation
  of the request (CCOMP). The sequences to the matrix were not restored: the peers
  answer with empty RX of the needed shape.
- The methodology: the first unknown MMIO stops the run (PC, LR, address, width,
  value); do not turn the unknown into "0/success"; repeat a successful run without tracing;
  separate the functional progress from the physical timings.
  The ZR (EXPEED 7) records 4K HEVC and 6K R3D only with functional models,
  not with real matrix programming.

**Open gate, step 6: who reads the flash memory (2026-10-30).** `watch_probe.py
--from-start --watch 0x10000000:0x20000 --watch 0xcc400000:0x20000` (the ranges
`ADDR:LEN`, `reports/watch-flash.json`, stock, the MCU model). Over the whole boot
the processor reads from here only 4 bytes of `0x10000080` (`pc 0x101b7992`, the function
`0x101b7962`, `FirmwareManagement.c`: the bootloader version into the journal `0x2a02`). Nobody reads the shadow
copy `0xcc400000…`, including after the checkpoint. The DMA copying
(`Z50_COPY`) goes past the processor and does not count.
- Conclusion: at boot the matrix parameters are not taken from these 128 KiB. Two options remain:
  they are read only at the start of the capture or the live view (this never happens in QEMU),
  or they lie in another storage (a NOR at another address, an EEPROM over I2C,
  the OTP of the matrix itself). There are no calibration strings in the EG except the service names
  (`AdjustmentService`, `AdjustmentDataService`, `NonVolatileMemoryService`,
  `PixelMappingService`). The `OTP`/`calibration` strings belong to Wi-Fi.
- The writing into the flash memory (`0x10000aaa`, the AMD commands) is done by the firmware itself upon
  some MCU messages (id 5/9): the settings are stored through it.

**Open gate, step 7: why the live view does not start (2026-10-30).** The runs
`storage_probe.py --point …` with stock and the MCU model (`reports/lv-entries.json`,
`lv-call*.json`, `lv-lock.json`, `lv-id7.json`; Ghidra: `reports/ghidra-lv`,
`ghidra-power-state`, `ghidra-mcu-id7`, `ghidra-appctl-conv`).
- The live-view module `0x101f5e00…0x101f8400`, the state — the bytes `0xc18c0e1c`
  (+1, +2, +3, +8 …), all zeros after the boot. At boot it receives only
  the events `0x25, 0x11, 0x22, 0x04, 0x2e` (via `0x10201187`) and starts nothing.
- The debug call of the USB-control API `0x101f7052` ("StartCameraLiveView",
  a fixture) returns `0x1e` (a timeout of 10 s). The module sends the request `0x04100060`
  via its callback `+0x24` = `0x10058e6b` → `0x1005e1ea` → APPCTL
  `0x04000000` with the data `{1,5}`. The APPCTL handler `0x1005c8a8` passes it to the method
  `+0x60` of the current power-automaton state (`0x1009a206`).
- The request is postponed: in the prohibition mask `0xc181b090+0x2d8` the bit `0x2` stands;
  the method sets bit 0 in `+0x2e4` and copies `{1,5}` into `+0x2e8/+0x2e9`. The postponed
  request will be executed by `0x1005ea8e` when the mask becomes zero.
- The bit `0x2` is set by the entry into the current (initial) state `0x1006b92a`
  (`obj->fn88(obj,0,1,2)`). Its method `+0x14` handles the MCU status id 3 (hence
  the card event), the method `+0x18` (`0x1006ba4e`) moves the automaton further
  (`0x10099ec8(owner,4,…)`) only after the APPCTL message `0x02000001` (the table
  `tbb` `0x1005c91e`: index 1 → `0x1005c9b2`). This message does not arrive in QEMU.
- The codec table of family 1 (RAM `0xc18da4d0`, 12 bytes each, the index = id+1):
  MCU→EG id 2 (the version, type 10 → `0x03040001`), 3 (the status, 0xb → `0x03040002`),
  5 (0xc), 7 (0xd → `0x03040003`, 0x14 bytes of the bit flags of the buttons and switches,
  the byte `+0x1c` — the mode 0…3), 9 (0xe), 11 (0x10 → `0x03040004`), 14, 16, 18.
  EG→MCU: 1, 4, 6, 8, 10, 12, 13, 15, 17. The unanswered requests 8 (5 bytes) and
  10 (8 bytes) are the coders `0x1024431c` and `0x102443d2`; the answers to them are id 9 and id 11.
- The MCU→APPCTL converter `0x1005dc82` turns into APPCTL only `0x03040002 →
  0x02000000`. `0x03040003/4` merely raise the flags `0x200/0x1000` (`0x10172e60`).
  An id 7 packet with zeros (`Z50_EXMCU_SYSTEM_PUSH=07` + 0x57 zeros) reaches the firmware,
  but `0x02000001` does not appear. The sender of `0x02000001` is not found yet: it is not among
  the constants of the APPCTL converters (`ghidra-appctl-conv`).
- The next step: find the sender of `0x02000001` (a breakpoint on the sending of
  APPCTL `0x1005d116` with a filter by id), model the answers to the requests 8 and 10.
  Only after that will the firmware reach the programming of the matrix.

**Open gate, step 8: where the chain stands (2026-10-30).** The reports `reports/lv-power.json`,
`lv-post21*.json`, `lv-mode*.json`, `lv-queue.json`, `lv-drain.json`, `task-stacks.json`.
- `0x02000001` is sent by the method `+0x14` of the APPCTL object (`0x1005d136`). Nobody reads the pointer to it
  (`0xc181b0d4`) during the whole boot (`reports/watch-appctl-slot14.json`).
- The debugger fixture `0x1005d136(0xc181b090, buf)` goes further: the method `+0x18`
  sends event 4 to the automaton, then APPCTL `0x03000000`; the method `+0x3c`
  (`0x10099f5e`) puts the mode request into the queue `0x10203aba → 0x10201516`.
  The LV prohibition is not lifted by this, and the mode request does not execute.
- The reason: the queue of postponed calls `0xc2387fbc` (40 records, the counter `+0x5a0`)
  is served by the task **CAPST**, and it hangs in the polling loop `0x101fe99a…0x101fe9ac`:
  every 5 ms it reads the property `0x3400` and waits for a non-zero value. Found by the new
  `task_stacks.py` (the task table `0xc18fff98`, the stacks of the waiting tasks).
- The writer of `0x3400` (a candidate) is `0x101e5010` via `0x10172710`. Who must call it
  at boot is not established yet: this is the next step.
- The Z30-style power report (`0x101acbbc`, the analogue of the Z30 `0x101e37de`, the bit `0x200`)
  and the Z30 status via `0x10059586` do not give `0x02000001` in the Z50.

**NikonUnlock (github.com/summershrimp/NikonUnlock, read on 2026-10-30).**
A utility for Z6/Z7 and Z6 II/Z7 II via USB PTP (Windows WPD): the vendor codes
`0x94FD` (sending), `0x94FE`, `0x94FF` (reading), the internal commands `F001` (entering the
service mode), `F002` (exit), `F006`, `F02D` (reading a block of 0x1FFFC bytes),
`F02E`, `F030` (saving), `C101/C102/C051/C052` (HDMI RAW). The Z50 C2.60 has the same
PTP table `0x11387fe0` (`0x94FD/FE/FF`, the handlers `0x1053d675…`) and a table
of the internal commands `0x1138a154` (`F001…F037`, records of 0x1c bytes, no `C1xx` in it).
The `F02D` block is close in size to the settings flash memory `0x10000000…0x1001ffff`
(0x20000), which is erased in the emulator. This is a hypothesis: the correspondence is not verified.
A virtual USB for QEMU would require a model of the device USB controller and a bridge to
the host. It is cheaper to call the PTP handlers with the debugger, like the other fixtures.

### The codec model: what is already found (2026-10-30)

- The Ghidra name `0x10292d32 encoder_service_submit` is misleading: the path
  `0x10291e92`/`0x10292a12` → `0x1024edee` = `open(path, 0x301, …)`; this is a
  file service, not a codec.
- The encoder task: the handler `0x10276e4c`, the event object `0xc1f76c18`
  (`[0x10277440]`), the state `0xc1816a30` (`+0` the stage, `+1` the postponed start).
  The start `0x10277276` sends event 2 and waits for flag 4 (the object `[0x10277444]+0x34`).
  In stage 1 the task sets `+1 = 1` and answers only after the event `0x10`:
  `0x10276a8c(1, &ok)` → stage 2.
- The notification callback `0x1027710a` (the pointer in `0x10277448`) translates the message IDs
  (`0x420c0001` and the neighbours, the literals near `0x10277190`/`0x10277438`)
  into the task events: `0x80`, `0x100`, `0x40`, `0x800`, `0x1000`.
  The source of the event `0x10` is not found yet. The next step: find the sender
  of `0x10` to `0xc1f76c18`, the `H264Driver` and the `H264DINT` task, then
  a model by the zr-qemu scheme (a frame snapshot → x264 → the guest buffer → an interrupt).

## A GitHub search "qemu nikon" (2 pages, 12 repositories, 2026-10-30)

Nobody emulates the Z50 or a Cortex-A9 there. What is useful to us:

- **WonderLantern/zr-qemu**: video recording works, but the Nikon codec is not executed.
  The model `qemu/nikon-z9-wave5.h` (a Wave5-compatible VPU, MMIO `0x16010000`,
  the commands create `0x8`, sequence `0x200`, encode `0x100`, query `0x4000`)
  encodes on the host with x265/x264 (`qemu/nikon-wave5-codec.h`: ultrafast,
  zerolatency, no B-frames, CRF 18). The frame is taken from the RAM planes
  (NV12/NV21, 8/10 bit), the stream is written back into the guest RAM, the completion —
  the reason bits and an IRQ. The multiplexer, the MOV and the file system are executed by
  the firmware. The model marks itself as "authored, not measured silicon".
- **Fly-beep-256/z62_qemu** (Z6 II, two EXPEED 6): the entry point `0x10020000` on both
  engines, as with us; the timer exactly 48 MHz `floor(virtual_ns*48e6/1e9)`; a common
  RAM between the engines with one `RAMBlock`; the MCU (Cortex-M4) over the USART "bus"
  `0x04282014/18`; the buttons by the virtual time; the mode "0 debugger writes".
- **new-Beginner/nikon-z62-qemu**: SDHC FAT32 4 GiB "mounts naturally",
  the guest write goes into an overlay; the modules `eg1850_mas/sla`, `ex1850` (the MCU).
- **YCX81/z8-qemu**: MAIN = an EG module without the two CRC bytes; the decryption via
  `WonderLantern/nikon-fw-key-tool`; Ghidra on an "analysis ELF" from the firmware slices.
- **RdWing/z8-qemu**: "bounded native recording" via functional models;
  the buttons via the MCU path; `tools/virtual_recording_card.py`.
- **xtd1145/z6ii-fw-lab**: a "soak" run — 100 cold boots with thresholds
  (GPU upload ≥ 250 etc.); the hook `Z62_WLOG` in `physmem.c`/`memory.c` for
  a journal of the memory writes.

### The Z50 codec — not Wave5

The Z50 firmware has its own EXPEED H.264 driver, not a Chips&Media VPU:

- the driver table: `ExMcuDriver`(1), `GpuDriver`(2), **`H264Driver`(3)**, `ExternalIoDriver`(4),
  `DisplayDriver`(5) — near `0x11e0aec0`;
- the descriptor of the interrupt task **`H264DINT`** (priority 4, a stack of 0x1000) near
  `0x11e0c44c`, nearby `DBGCMD`, `DBGUART`;
- the events `ENCEVENT_H264BUFFER0_ENCODED` / `…BUFFER1_ENCODED` (`0x1052d0bc`)
  and `DECEVENT_H264BUFFER0/1_EMPTY` — a double buffer of the stream;
- the strings `H264EV1` (`0x102bee20`), `AVC Coding` (`0x1064599c`), `LVENC`.

Hence the Wave5 model from zr-qemu does not fit directly. What can be borrowed is the
scheme: a frame snapshot from RAM → x264 on the host → the stream into the guest buffer → the interrupt
"buffer N encoded". For this, the MMIO and IRQ of the Z50 H.264 block must be found:
the handler of the `H264DINT` task, the registers of the `H264Driver` and the codec service
that `0x10276a8c` awaits. The frames for the codec must come from the pipeline
matrix → ISP, and it does not exist yet either (`sensor_source.py`: 0 transfers).

## More readable code for AI

[Ghidra 12.2](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.2_build)
and JDK 25 are installed locally in `.toolchain/reverse`. The hashes of the official archives are checked and recorded
in `downloads.json`. The system Java/PATH are unchanged. Ghidra supports
[headless analysis and scripting](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/RuntimeScripts/support/analyzeHeadlessREADME.md).

```powershell
./tools/decompile_z50.ps1
./tools/decompile_z50.ps1 -Firmware output/install-safe/EG1630S8.BIN -Output reports/ghidra-s8
```

19 target functions and the ARM memcpy were exported for stock/S8; for S8 the added hook was also
found and analysed separately: `.c`, disassembly,
the calls, the INDEX and a manifest with the hash. The Ghidra projects are saved in
`output/ghidra-projects`, the settings — in `emulator/.local/ghidra-settings`.
The script checks the marker of the specific run: Ghidra sometimes returns exit 0
even after a postScript error. This is no longer presented as a successful export.

An example of a restored check meaning:

```c
// unsigned arithmetic: the values below 1000 are also rejected
if ((uint32_t)(record_start_state.recordable_ms - 1000) >= start_limit_word)
    reject_start();
// stock: 1798001; S5: 7499001
```

Ghidra does not restore the original names and does not recognise the purpose of all the fields by itself.
The names in the export are our annotations; the unknown fields are marked `unknown_*`.
There are decompiler warnings and incomplete indirect calls. The C must be cross-checked
with the instructions and the execution. Searching all the identical numbers also does not replace
searching their consumers; part of the matches lies in the data, and other constraints
may be computed without a literal.

## What remains for 4K with a lowered bitrate

The earlier explanation "it definitely blocks the encoder" was not proven. In S7 NORMAL
changes the native quality to 1; S8 keeps 0 and changes only the bitrate pair.
In the new bench both pass the start check; S8 passes 144/120 into the parameter block.
The user confirmed: on the camera S8 (SHA-256 `a5c5a819251ee87a…`), 4K NORMAL
does not record. This feedback is not cancelled by the success of the isolated function.

### 4K NORMAL is defined at Nikon; S7 already copies the 1080p logic

The section "HIGH → NORMAL" in `reports/recording-lab.md` (the function `quality_contract`)
compares HIGH and NORMAL in every mode:

- in 1080p NORMAL differs by one byte of the recorder configuration `cfg[12]`
  (the native quality 0→1); the mode row, the time and the number of files are taken from the tables;
- in the stock for 4K there is its own NORMAL row (the rows 1/3/5 of the table `0x106459cc`:
  the same frame, 72/60 Mbit/s) and non-zero q=1 records in the time tables
  `0x11382fb4` and the file counts `0x11383104`. "Not defined" is wrong for the data;
- S6/S7 in 4K change the same bytes as 1080p (`same_as_1080p = yes`). Repeating
  this transfer makes no sense: on the camera S7 4K NORMAL already does not record;
- in S8 the recorder configuration and the native mode for 4K NORMAL match HIGH,
  and the encoder parameter block matches the stock 4K byte for byte
  (`000201000f00000000449508000e270700000000`).

The property `0x151c` reaches the recorder only through the handler `0x102562a2`
(the byte `+5` of the snapshot `0xc288fe10`). Only `0x10255532` reads the byte `+5`, and for 4K
the forced HIGH `0x102556f0` acts there. What the S7 and S8 refusals have in common is
the state "4K and `0x151c` = 0", which the stock never creates. Not yet checked:
the other subscribers of `0x151c` outside the recorder module (the UI, the menu rules, the record button)
and the hook `0x103543c4` in S8 itself outside the bench (v7 also changed this reader and broke
the recording in all modes).

For the next stage, observations at the boundaries already marked in the map are needed:
the delivery of the UI event into a working configuration, the state `0xc1f76ec0`, the calls
`0x10276caa`/`0x10277d18`, the service answer after the parameter transfer, the start of the RAW DMA,
the encoder output and the file-write operations. Until these boundaries are
implemented/verified, the answer "recording works" for a new firmware is unavailable.
No new firmware with a promise of a 4K NORMAL fix was created in this work.
