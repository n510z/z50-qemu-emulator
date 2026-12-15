## The S158–S159 boot chain

[Русская версия](README.ru.md)
> Archival document. Original: emulator working directory, current as of 2026-11-04.

[Current results and limitations](../project/S159-STATUS.md): restoration of
settings and battery, the experimental orientation sensor, the bounded MCU
channel-13 exchange. Initial readiness does not mean a working menu or recording.
Standalone check: `boot_health.py --firmware <decoded-EG> --seconds 90 --lens-ack`.
The report saves the firmware/QEMU hashes, the model parameters and the unmet stages.

## Contracts S87–S90-r1, 2026-11-04

[The evidence map and the model limits](../docs/OPEN-GATE-STATUS-20261104.md).
`downstream_contract_lab.py` executes the real consumers of T1/T2, buffers,
the IMP rectangle and the downscaled copies from the selected EG. The new C check
of the rectangle replaces the recognition of the one broken S76 set. This is a configuration check:
IMP pixel processing, the 0x2020 commands, the encoder and the MOV closing
remain unimplemented. A result without conflicts means `recording_outcome=unknown`.

S90-r1 was verified at the level of native function boundaries and loading in QEMU;
hardware verification is still expected. Do not present tests with substituted services
as execution of the real encoder, OS waits or SD. Run via `../run-python.ps1`
from the project root as `./run-python.ps1 emulator/recording_lab.py ...`.

## Historical audit of v8, 2026-11-01

A verified build was installed with a backup. [Results and the unfinished T1–T7](AUDIT-V8.md), [the real open gate resolution](OPEN-GATE-REAL-RESOLUTION.md), [the seven studied repositories](REPOSITORY-NOTES.md). Diagnostics: `output/diag-s58-r1/EG1630TV.BIN`.

# Video debugging of the Nikon Z50 C2.60

## Current: background task and SD check, 2026-10-31

`diag_task_probe.py` executes the logger of the selected EG with the real SMP
T-Kernel kernel in QEMU. It reproduced the S26 error: task creation succeeds,
but instead of starting, `0x10035e70` is called (`0x800a0200`); the task does not run.
S27 uses `0x10036444` (`0x80030200`), separate slot names,
`tk_exd_tsk`, an early closed control file and checks of the written bytes.

S27 evidence: two native runs (`../reports/diag-s27-native-pixels.json`,
document not included), verification of the 530800-byte file from FAT
(`../reports/diag-s27-native-summary.json`, document not included).
The kernel/file APIs are not substituted. Calling the spawner from the debugger, the artificial
descriptor and the optional pixels are explicitly marked as fixtures; the sensor/ISP/encoder
do not become functional from passing this test.

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython emulator/diag_task_probe.py --firmware output/diag-s27/EG1630SW.BIN --mounted-sd --sd-image emulator/.local/sd-4g.img --synthetic-pixels --repeat 2 --seconds 18 --output reports/my-s27-kernel.json
```

Each run creates a new copy of the virtual card; its path and the extracted
WK/WT are recorded in the JSON. Do not run QEMU in parallel. Without `--synthetic-pixels`
the empty QEMU pool gives a correct metadata log, not fake frames.
The current report and method — [`../research/TKERNEL-S27-RU.md`](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md)
(document not included). The extended Z50 manual —
[`../research/Z50-FIRMWARE-MANUAL-RU.md`](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md) and the 18 related T-Kernel chapters —
`../reports/tkernel-library/INDEX.md` (documents not included).

## Historical overview of the S16-r1 native checks

S16-r1 and the output boundaries ([`../research/OPEN-GATE-S16-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-S16-RU.md),
document not included): the new firmware
`output/open-gate-s16-r1/EG1630SG.BIN`, SHA-256 `aeb9739c8e54e5fe7f90cfbc412ac7b9e0a5d221d336edf72193f9dd8cb9e70a`.
`capture_packet_lab.py` executes the selector and the full packet builder of the selected
EG, then the geometry functions. `isp_selection_lab.py` executes the separate ISP selection path
**before** the configurator. [`tools/verify_open_gate.py`](../../../workspace-2026-12-16/tools/verify_open_gate.py) checks the selected
bytes, the inherited menu and the connected recording chain for three qualities.
None of these stands delivers pixels or produces MOV/MP4.
The QEMU model was not changed; the step sequence 34–37 remains unfinished.
TG-ready was already implemented earlier, so the old description of it as the next
blocker in [`SESSION-FINAL-RU.md`](../../../workspace-2026-12-16/docs/research/SESSION-FINAL-RU.md) is historical.

## Historical state of the full QEMU, before steps 22–37

The current continuation of the open gate: step 20, the sensor version 0x23 and the MCU dialogue
([`../research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md), document not included).
The live-view recipe is `lv_assist_probe.py`: the sensor-version fixture (`02 30` at
`ptr+0xe0014`, ptr = `*(0xc18faf48)`), the full MCU family-1 dialogue (variables
`Z50_EXMCU_SYSTEM_R8=echo`, `Z50_EXMCU_SERIAL_IDLE_TEST=1`), the diagnostic recording
of the service state. The `StartCameraLiveView` failure is 0x1c; no commands to the sensor yet.
The KeptData handler entry is **0x101e500e**, not 0x101e5010. The verified positive
fixture sets 0x3400 by the stock code; the mode request executes, but live view
does not start yet. There is a native stand `kept_data_lab.py`, a negative control,
QEMU traces and the general C/ASM index (`../reports/firmware-atlas/INDEX.md`,
document not included).
The earlier steps 7/8 below describe the state before this check.

## What is verified now

`recording_lab.py` executes the code of the **selected EG image** in Unicorn:

1. `0x1014cdb6`: check of the selected quality, the property event `0x151c`.
2. `0x10255532`: recorder configuration, conversion of the resolution/FPS numbers,
   forced HIGH in 4K if it is stored in the image.
3. `0x103543c4`: reading of the video mode row, including the real S8 intercept.
4. `0x1026ee8e` and `0x1026ee52`: calculation of the available time and file count.
5. `0x10276bec`: transfer of the parameters into the block for the encoder.
6. `0x1026cb6e`: the real start check up to the rejection `0x1026cc36` or
   the first call to the next service `0x1026cc4a`.

This is a connected stand of functions, not a continuous camera boot. Between the calls
the stand passes results into known structure fields. The initialized RAM
is taken from the scatter table of the image. The recorder and card states are set explicitly.
Only the service boundaries listed in the JSON are substituted: mutex, start lock,
reception/delivery of the property event. `memcpy`, row selection, arithmetic, branches
and parameter assembly execute from the firmware. A memory failure/timeout is an error,
not a hidden substitution of a successful result.

| Outcome | Meaning |
|---|---|
| `native_start_rejected` | The firmware really chose rejection in the given scenario; address and path in the JSON |
| `unknown_after_start_gate` | The checked functions passed; further recording is unknown |
| `emulation_error` | Unsupported execution, memory, structure or instruction limit |

`recording_started` remains `null`, `movie_written=false`. The stand does not produce
H.264/MOV and does not substitute the EXPEED encoder with the computer's.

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

`--firmware` and `--mode` can be repeated. By default both qualities are checked,
ten modes. An extracted EG of the first-generation Z50 C2.60 is needed, not the encrypted
update package. CRC, layout and the original indexing function are checked. The deepest
changes of this function would require a new model contract.

The report recording-lab.md (`../reports/recording-lab.md`, document not included)
contains 260 scenarios for 13
images. The neighbouring JSON holds the SHA-256, the inputs, the output structures, the exact values,
the list of substituted services and the path of the start-check instructions.

The result on a 256 GiB card: D2/S1/S2/S3 reject the usual long modes;
S4 rejects all 20 checked combinations; S5–S9 pass this check.
On a small card S1/S4 can pass: the limiting factor becomes the free space.
This reproduces the earlier described camera behaviour.

## The virtual card, the RAW source and the buttons in QEMU

Run QEMU instances sequentially: the model reserves a lot of RAM.
Two instances together with Ghidra exhausted memory on this computer;
that is a host launch error, not a firmware failure. Do not confuse it with the start check.

```powershell
# These create new local files; existing ones are not overwritten.
& $nikonPython emulator/create_sd.py emulator/.local/my-sd.img
& $nikonPython emulator/sensor_source.py emulator/.local/my-sensor.raw

& $nikonPython emulator/boot_z50.py --image s8 --sd-image emulator/.local/my-sd.img --sensor-raw emulator/.local/my-sensor.raw --prefix my-s8
& $nikonPython emulator/control_z50.py --image s8 --sd-image emulator/.local/my-sd.img --keys menu,status --interactive --prefix my-controls
```

The card is 512 MiB, MBR and FAT32. QEMU connects it through SDHCI; `snapshot=on`
preserves the base file. The controller shows the card presence (`present-state`
bit 16). This is separate from successful FAT mounting and MOV writing: the current
Z50 boot has not proven those. Large/small free-space values for the time calculation
are set in the functional stand with `--free-gib`, not attributed to this 512 MiB card.

The RAW is a deterministic test picture 2780×932, LE16, stride 5568, 12-bit
values. It is connected to the existing experimental QEMU ingress inherited from the Z30.
Its format and the Z50 hardware protocol are **not confirmed**. The transfer happens
only when the guest expects the register configuration; the ISP completion IRQs are
not faked. `sensor_evidence.raw_transfers=0` in a verified run means
the pixels have not reached the firmware yet. `--preview-pattern` is a separate feed
of a ready NV16 preview; it bypasses the sensor and does not serve as a recording check.

The virtual console: `menu`, `quality`, `up`, `down`, `ok`, `high`, `normal`,
`status`, `probe`, `quit`. The buttons call the stock APIs in the InitTask context;
this is not an emulation of the microcontroller behind the physical buttons. Up/down/OK are connected to the events
`0x247/0x248/0x270` via the quality-page tables. `probe` runs a separate
functional test of HIGH/NORMAL, not the record button of the real camera.

Verified limitation: `normal` returns without changing the property `0x151c`,
so `input_effect_verified=false` and the exit code is 1. `quality` in the current
UI state does not return within 10 seconds; this is preserved in the audit. A direction
command without an observable state change has an unknown outcome.
The console does not draw the Nikon menu itself: a PNG is saved only for a real
GPU frame. In the verified new runs there are no frames.

The logs are in `emulator/.local/<prefix>/`. On a re-run, a timestamp is added to a busy
prefix: old frames are not passed off as new ones. `--observe-seconds 10`
in `boot_z50.py` continues execution after the checkpoint. `boot.json` separates reaching it from a
hardware check. `session.json` contains every input and the registers.

After C-model changes it can be rebuilt locally:

```powershell
& $nikonPython emulator/prepare_z50.py
$env:CHERE_INVOKING='1'
$env:MSYSTEM='MINGW64'
& ./.toolchain/msys64/usr/bin/bash.exe -lc 'cd /c/Users/$USERNAME/Desktop/ori/work/nikon-z50 && bash emulator/build-windows.sh'
```

`prepare_z50.py` is the overlay generator. The bootloader changes are preserved in it;
generation must not lose the support of the research SHA/sizes.

**The NOR flash model (2026-10-30, optional).** `--device-env Z50_NOR_FLASH=1` enables
the protocol of the stock flash driver (RAM `0xc29e0000`): auto-selection, CFI, buffered write
`0x25…0x29`, sector erase, reset — on `0x10000000–0x1001ffff` and `0x12020000–0x13ffffff`.
ID/CFI (64 MiB, 128 KiB sector), the erased initial state and instant completion are
hypotheses, printed with the line `Z50_NOR_HYPOTHESIS`; the operations are `Z50_NOR_PROGRAM/ERASE`.
Without the variable the behaviour is unchanged. The live-view launch recipe carried over from z7-qemu:
[`emulator/lv_assist_probe.py`](../../../workspace-2026-12-16/emulator/lv_assist_probe.py) (details in [`research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md), step 15).

## Starting recording in the full QEMU: `record_probe.py`

```powershell
cd emulator
& $nikonPython record_probe.py --image s8 --sd-image .local/sd-lab.img --seconds 20 --output ../reports/record-probe-s8.json
& $nikonPython record_probe.py --image stock --sd-image .local/sd-lab.img --seconds 20 --output ../reports/record-probe-stock.json
```

The probe boots the firmware and sets `0x151c` (HIGH=1 / NORMAL=0). Then it passes to
the real recording control task **MOVS_RM** (`0x1026cc80`) a request of 0x70
bytes, the same one the recorder builds: `0x1026cf3e` (preparation, event 1),
then `0x1026cf94` (start, event 2). Hardware breakpoints stand along the whole path; the JSON receives the stages, the notifications `0x1048d092(0,id,status)` and
the encoder parameter block.

How the path works (verified by execution in QEMU):

1. `0x1026cb6e` — start check; `0x1026cc4a` accepted / `0x1026cc36` rejected.
   The default value `--recordable-ms 1500000` is below both limits
   (stock 1,799,000, S5+ 7,500,000). From 7,000,000 the stock rejects the request,
   and the comparison with stock loses meaning.
2. The multiplexer (`0x10277ef0` → `0x10277d18`) copies the request into its own `ctx+0x7c`
   and opens the container `0x1028948a` with the path `request+0x1c`.
3. MOVFS (`0x10294be8`) puts the request into the queue of the task **MOVFS_R**
   (handler `0x10294806`), the reply arrives with the callback `0x43060001`.
4. The encoder: parameters `0x10276bec` (+8 max., +0xc average bitrate),
   buffer layout, `0x10292d32` — assignment to the codec service.
5. The notification `0x43040100` with status 0 — preparation succeeded (stage 1).
6. Start `0x1026cfc0` → `0x10277276` sends event 2 to the encoder task and
   waits for flag 4. In stage 1 the task only memorises the deferred start and
   answers on event `0x10`, when `0x10276a8c` receives readiness from
   the codec service (`0x10291e92`/`0x10292a12`, transport `0x1024ee..`).

Pitfalls where time was already lost:

- `0x01000152` and similar — kernel object IDs (T-Kernel style, SVC #6).
  `0xffee0000` = `E_ID`. Task descriptor `+0x00` task ID, `+0x18` name,
  `+0x20` eventflag ID, `+0x2c` handler. An empty descriptor = the task was not created.
- The checkpoint `0x100531bc` passes only on thread 01. To call it on thread 02
  there is `call_on(..., '02', ...)` through the entry `0x10172d3e` (delay).
- A woken task may run on another core before the guest call returns.
  Therefore breakpoints are armed for the duration of the call (`traced_call`).
- NULL instead of a file path leads to a `strncpy` from address 0 in MOVFS and a jump
  to the exception handler (PC in RAM near `0xc29e059x`). The path lies in
  `0x11e13400` past the end of the EG and survives the call. The firmware has its own
  journal `A:\CPUEXCEP.LOG`.
- The lifecycle of the video mode (`0x1052fae8/af8/b22/b2e`, mode 3) and of MOVFS
  (`0x1052f6de`) already execute during the QEMU boot. The module task of the
  recorder (`0x10255f4a`, object `0xc18169e4`) is not created in QEMU, therefore
  the request is fed directly into MOVS_RM, bypassing the menu/recorder.

### Result as of 2026-10-30 (`reports/record-probe-*.json`)

| Image | 0x151c | Start check | Preparation | Encoder received, Mbit/s | Start |
|---|---|---|---|---|---|
| stock | 1 / 0 | accepted | `0x43040100`=0 | 144/120 (`…00449508000e2707…`) | waits for the codec service |
| S8 | 1 | accepted | `0x43040100`=0 | 180/150 | waits for the codec service |
| S8 | 0 | accepted | `0x43040100`=0 | 144/120, byte for byte like stock 4K | waits for the codec service |

At this boundary the emulator still stops for **all** images: the codec service
(a separate processor/service) and the sensor → ISP path are not modelled,
there are no frames. The codec model must return readiness in `0x10276a8c` and then
deliver the stream to the multiplexer. Such a reply must be an explicit model
in the report, not a silent success. Important: S8 NORMAL feeds the codec the same
block as stock 4K, which records on the camera. Therefore a single codec
model cannot explain the S8 NORMAL rejection. It must be searched before MOVS_RM, in
the recorder and the UI with `0x151c`=0, and that path is not created in QEMU yet.

## Hints from the WonderLantern emulators (github.com/WonderLantern, read on 2026-10-30)

There is no Z50 or Cortex-A9/EXPEED 6 there. The T-Kernel IDs, `0x151c` and 29:59 are not
mentioned either. The useful parts:

- **zr-qemu** — the only one with working video recording (ZR, EXPEED 7):
  the Nikon codec is not executed; the stream is made by x265/x264 on the host, the card is exFAT,
  the RAW comes from a static RGGB picture (`tools/make_cmos.py`), the state every
  2 s goes to `video-recording-live.json` via QMP. The template for our codec model.
- **z30-qemu** — the closest relative (dual-core; the host calls firmware functions
  at task checkpoints; this is our `upstream/z30-qemu`). In
  **wonder-lantern-z30** `docs/modules.md`: the inter-core service waits for the reply
  of the other core and without it hangs forever. No timeout, same as ours.
- **wonder-lantern-z30** `docs/bitrate-slowmo-uncap.md`: the Z30 mode table
  `0x10713154` (30 records of 0x1C, +0x14/+0x18 bitrate), the encoder opening
  `0x102DFBFE`, the 125 min limit `0x10290408` = 7,501,000 ms. Why 125 min:
  the index tables of 15,750 records each, about 131 min. Codec H.264 High CAVLC.
  1080p profiles: Balanced 84/70, 48/40 (as in our S7/S8); High 108/90, 72/60.
- **z6-qemu**: `probe.call_fixture` records the CPU of the call and of the return, because the
  function may return on another core. **z9-qemu**: the rule "do not turn an unknown MMIO
  into zero or success", QOM properties of the engine states, WFE/SEV between cores.
- **z63-qemu**: keys via QMP `qom-set mcu-keys` (`menu`, `ok`, `movie`, …),
  TCG tracing plugins (`z63log`, `z63ftrace`). An idea for our
  `control_z50.py`: a real button through the MCU model instead of API calls.
- **nikon-fw-key-tool**: decryption of Z 50 firmwares (the old scheme); packing
  only Z 8/Z 9.

### The path through the recorder module (`--via recorder`)

```powershell
& $nikonPython record_probe.py --via recorder --image stock --firmware ../output/install-safe/EG1630SA.BIN --sd-image .local/sd-lab.img --seconds 12 --output ../reports/record-rec-s10.json
```

The recorder task is **MRAP_M** (handler `0x10255f4a`, object `0xc288fbd0`;
the object address is taken from the self-event `0x10255fb0`). Event `0x10` →
`0x10255b2c`: `0x10255756` assembles the state `0xc288fc70` from the snapshot
`0xc288fe10` (flag `+0x50` = 1 is required, otherwise the configuration is invalid),
then `0x102552cc(mode, 1, state, out)` — the **recording permission check**:
`out+0` = allowed/not allowed, `out+4` = the mask of reasons (`0x800` a general "not ready": slot,
RTC date, flags `+0x88..+0x9c`; `1/4/0x10` — the card slot state `+0x78`/`+0x38`;
`2/8` — `+0x38`; `0x20/0x40/0x80` — `0x10256bdc(3/2/1)`). The quality is not read by this
check.

The result on S10 in QEMU: HIGH and NORMAL identically, the 4K configuration and native ★,
rejection `0x801` (the card is not mounted by the firmware). To go further a card is needed
that the firmware in QEMU sees as ready (SD → FAT → slot).

### The cause and the workaround: `0xb04` → `0x151c` (S11)

The menu item stores the choice in `0xb04` (cell `0xc24e9708`). The callback
`0x1014cdb6` (the conversion description `0x1130931c`: `0xb04` → `0x151c`, depends
on `0xb01` size and `0xb02` frequency) copies the value into `0x151c` (cell
`0xc24df40c`) and in 4K 30/25/24p sets 1. In S6–S10 the patch `0x1014cdfa` removed this
coercion, `0x151c = 0` appeared in 4K, and the camera answered "Recording canceled"
(the same message as with the old 29:59 wall). S11 leaves the coercion stock,
and takes the lowered bitrate from `0xb04`. `recording_lab.py` now stores `0xb04`
(`MENU_QUALITY`), `record_probe.py` writes both cells.

### Camera: S10 4K "normal" does not record

S10 keeps the stock forced ★ and the identical bitrate, so everything
after the recorder is the same for HIGH and NORMAL. Something that reads
`0x151c` outside the recorder is blocking. A candidate is the rules/expressions engine in data:
headers `(token count, pointer)`, tokens — property IDs, constants and
operations `0x400001xx/0x400003xx`. The expression `0x113092f4` (10 tokens):
`0x1a0c, 0xb04, 0x151c, 0xb01, 0xb02, 0x40000100, 0xb03, 0x1e14, 0x1e1c, 0x2`
(`0xb01` — frame size, menu rule `0x48` = "`0xb01` == 2", that is 4K).
Next step: find the evaluator of these expressions and compute the result for
4K ★ and 4K "normal".

The files from the camera ([`tools/inspect_movie.py`](../../../workspace-2026-12-16/tools/inspect_movie.py), `reports/sample-movies.json`): all
the clips are H.264 High; 4K — level 5.1, 1080p — 4.1/4.2; GOP 15 (30p) and 30 (60p).
SPS/PPS do not depend on the quality: in 1080p "normal" 11.8 and ★ 40 Mbit/s give
the same SPS. The codec receives only the bitrate from the quality.

### Recording starts in QEMU: the frame timer (2026-10-30)

```powershell
& $nikonPython record_probe.py --image stock --firmware ../output/install-safe/EG1630SD.BIN --sd-image .local/sd-lab.img --seconds 15 --timer-hz 50000000 --output ../reports/record-probe-s13-timer.json
```

The encoder was waiting not for the codec but for a **hardware timer**. The encoder setup
registers the callback `0x10276b32` via `0x1048ce3c`, and `0x1048cd9a` arms
counter channel **10**: `0x100de914` → `0x1005b88a`, configuration byte 0,
terminal `0x1974ec`, periodic mode. On firing, `0x1048cd8a`
calls the callback `(1, 0)` → event `0x10` to the encoder task → "encoding".
The period 1,668,333 ticks = 1/29.97 s at 50 MHz.

The counter model from the Z30 clocked only byte `0x31` (1 µs). The generator
`prepare_z50.py` now adds `z50_channel_tick`: byte 0 is clocked at the frequency
`Z50_TIMER_CLOCK0_HZ` (off by default, the hypothesis is written to the log
`Z50_TIMER_HYPOTHESIS`). The probe passes it via `--timer-hz`
(`Session(device_env=...)`).

The result (S13, HIGH and NORMAL identically): channel 10 fires every 33.37 ms
(IRQ 182) → callback → the encoder start returns → the multiplexer start →
**MOVS_RM in stage 2 ("recording")**, notifications `0x43040100`=0,
`0x43040108`=3, `0x43040109`=0, `0x43040101`=0. The multiplexer is polled
about 23 times per second. After a few seconds the model stops on an
unknown register: `Z50_LAB_UNMODELED read 0x240704f0 pc=0x102bed0c`
(the accessor of the H.264 driver `0x102bed0a`: base in `r0` + offset from a literal;
nearby `H264EV1` `0x102bee20` and the task creation `0x102becde`). No frames,
no stream encoded, no MOV written.

**The next step — a model of the H.264 register block `0x24070000`:** the driver
protocol (`0x102bec..`/`0x102bed..`), the interrupt (`H264DINT`), the events
`ENCEVENT_H264BUFFER0/1_ENCODED`. Encoding — x264 on the host, like Wave5 in
zr-qemu. The model must mark itself as a model in the log and in the report.

### The `0x24070000` block: the driver trace (`--h264-trace`)

`Z50_H264_TRACE=1` (probe: `--h264-trace`) enables, in the generator, a register file
for reconnaissance only: writes are stored, reads return what was written, every
access is logged as `Z50_H264_TRACE`. It encodes nothing. The window
`0x24074000–0x24074800` is excluded: it is the modelled platform-save window,
and intercepting it broke the boot.

The whole trace over 25 s of recording (S13, stage 2) — 20 accesses through the accessors
`0x102bed04`/`0x102bed0a`: a read of `+0x4f0`, writes `+0xc00 = 0x800`,
`+0xc24 = 0x1ffeb0`, `+0x4fc = 0`, then bitwise enabling
`+0x4f0: 0 → 8 → 0xa → 0xb → 0xf`. It looks like the clock and reset enabling of
sub-blocks, not the codec core. After that the firmware stays in recording and waits
for frames. The codec model makes sense to build together with the frame path
(sensor → processing → encoder, where the events
`ENCEVENT_H264BUFFER0/1_ENCODED` fire). In QEMU this path does not exist yet
(`sensor_source.py`: 0 transfers).

### The full MMIO journal around the recording start

```powershell
& $nikonPython record_probe.py ... --timer-hz 50000000 --h264-trace --device-env Z50_SERIAL_DMA_TRACE=1
```

Arbitrary device parameters are passed via `--device-env Z50_KEY=VALUE`;
in code, `extra_env={'Z50_MMIO_QUIET': None}` removes the "quiet" mode and gives a
full journal. The start marker is `Z50_COUNTER_START channel=10`.

After the recording start (S13, 8 s): `0x04281000` W ×2456 (pc `101d927a/92b2`),
`0x04282014` R ×774 (pc `101af104`), **`0x2016c010` R (byte, bit 1) ×614,
pc `0x1026931e`** — polling in the recording module. The model returns 0; the purpose
of bit 1 (frame or data readiness?) is not confirmed. Also `0x2b000010` R ×253.
There are no commands to the sensor over the serial interfaces after the start, and none
at boot either: the capture path (TG, sensor, RAW DMA, ISP banks) is not started in QEMU,
the live view is not real. Therefore the 4K read mode cannot be captured dynamically yet.

Without `--h264-trace` the run stops at `0x240704f0`, so for long runs this flag is mandatory.

### Step 1 (the card): what was found

- The card state for the recording module: a byte per slot in `0xc18e70ec` (literal
  `0x1026eb70`). `1` — mounted, then `0x1026e7f8` requests the FS data
  via `0x1032e9d0`; `2` — another state; `0` — no card.
- It is written by the FS notification handler `0x1026e398(id, payload)` (pointer in
  `0x1026eb8c`): `id 0x4390022` and `0x439002e` → 1, `0x4390023` → 2. The second
  receiver of the same IDs is `0x1007637c`. The sender was not found: the ID is not assembled
  via `movw/movt` and in the literal pools of the code it exists only at the receivers.
- In QEMU the byte stays `0` both with the card image and without it. SDHCI shows
  an inserted card (`0x2a100024` = `0x01ff0000`, without a card
  `0x01fa0000`). So the software SD/FS stack of the firmware does not start
  card initialization, and the recorder sees the mask `0x801`.
- The SD protocol level is near `0x102a9e22…0x102aa674` (commands with a
  2000 timeout). The addresses `0x102aa2d4/0x102aa270` in the model comment are
  places inside functions, not entries. Setting breakpoints on them is useless.
- The table `A…Driver`/`B…Service` near `0x11e0ae00` — debug-log categories,
  not an initialization table.

**Card detection via GPIO (by analogy with nikon-z62-qemu).** In the Z6 II
(also EXPEED 6) the card is detected by the GPIO resource `0x5B` = `04282014` bit 14,
active low. The Z50 pin descriptor `0x5B` is the same: `0x11c29b9c`,
register `0x04282014`, bit 14. The Z30 model returned in this bit what the
firmware had written (`0xffff0001`, bit 14 = 1, "no card"). The generator now
in `z50_setup_access` sets bit 14 = 0 if an
SD card is connected to controller 0, and writes to the log `Z50_CARD_DETECT … source=z62_qemu_analogue`.

The result: the bit reads as "card present", but the slot stays `0` with both 4 GiB and
512 MiB. At boot the universal pin read `0x101af0fa` accesses
bits 6, 9, 11, 12, 13 of register `0x04282014` and the bits of `0x04282018`/`…1c`,
and never reads bit 14. Most likely the card is detected by an interrupt on
the pin change, not by polling. Next step: find the GPIO interrupt handler
for resource `0x5B` and feed the "card inserted" edge in the model after
boot. False trails: `0x101174c2` — a common setup of pins `0x56…0x5d`;
`0x102f2d04` → `0x102ae66c` — the event number `0x5b`, not a pin.

**GPIO interrupts and card insertion.** The pin descriptor (0x38 bytes): `+0` resource,
`+4` bit, `+8` data register, `+0xc`/`+0x14`/`+0x18` control registers, `+0x20`
"has interrupt", `+0x24` index, `+0x28` IRQ, `+0x2c` handler. Card
`0x5B`: index 7, IRQ `0x48` (72). Controller `0x0426f000`: `+0` mask, `+8`
pending, `+0x10` reset by writing one, `+0x14` polarity, `+0x18` mode;
IRQ = 65 + index. Driver methods: `0x101af224(desc, cfg)` configures
(reads the pin level, sets polarity and mode), `0x101af2ae(desc, masked)`
masks or unmasks; `0x101af0fa` reads the pin. The generator models
this controller if an SD card is connected: it stores the registers, writes the log
`Z50_CARD_GPIO … pc= lr=`, and at the first unmasking of index 7, after
10 ms, sets "pending" and IRQ 72 (`Z50_CARD_INSERT_EDGE`).

The result: at boot the firmware configures indexes 0, 2, 3, 4, 5, 6, 9,
the final mask `0x82`. It does not configure index 7 and does not unmask it.
The card interrupt enables the storage driver, and it does not start in QEMU.

**Storage initialization is not called.** `0x10283f48` → `0x10290398`,
`0x1028f212`, the SD host initialization `0x102a8ce4` (resource `0x149`) — none
of them executes either at boot or 20 s after. `0x102a8ce4` is called directly
only from `0x10283f60`. There are no pointers to `0x10283f49` either in ROM or in RAM
`0xc1800000–0xc1c00000`. The block-device operation table `0x11d0eb80`
lies in a data section that is copied into RAM. Next step: a Ghidra call graph
for `0x10283f48` (indirect calls) and the condition under which the storage module
starts (the mode lifecycle, like `0x1052fa42`, or a power or MCU event).

**Correction (2026-10-30, second session): storage starts, the card is held by the `CARD` module.**
The `0x10283f48` branch is not used in this boot; the working driver is another one
(`0x10252a78` attach, `0x1026b150` polling, register `0x2b000010`). The blockage above:

- The handler of the `CARD` module `0x1023fb2a` (descriptor `0x112b65ac`): event `2` —
  initialization, `3` — card present (`+0x10 = 1`), `0x12` with a non-zero argument —
  permission (`+1 = 2`). Only with both flags is `0x1023f85a` (start) called.
  In QEMU `2` and `3` arrive, but `0x12` — never.
- The events are the global bus `0x1005eb10(id, arg)` (asynchronous) and `0x1005eba6`
  (synchronous), dispatcher `0x1005eb3a`. Event `0x12` is sent only by `0x10241768`
  at the message `0x05020101` (argument = `data[4]`, once).
- `0x05020101` is published by the power machine of the ExMCU driver `0x1005d4e0`, case 3
  (via `0x1005d426`). The entry into it is only the slot `+0x54` of the vtable `0x11d286d4`
  (`0x10058c08`). In QEMU `0x10058c08`/`0x1005d4e0` are never called.
- With `Z50_EXMCU_TEST_DEVICE=1` the firmware sends exactly one packet — family 1,
  version: `01010000 "02.60.00" … "Z 50"` (24 bytes, type 8, `0x10059a9c`), waits
  for flag 4 up to 1000 ms (`0x10059ae6`) and then sends nothing more.
- ExMCU reception: check `0x1005c646`, handler `0x100590ea` (byte 0 —
  family 1…0x11, byte 1 — channel 1…3, `+2` length, `+0xfc/+0xfd` fragments),
  the family dispatcher `0x100592e6` over the table `0x11367d8c` (16 bytes: index,
  register, receive, codec). Family 1: receive `0x1005980e`, the codec in RAM
  `0xc18da4d0` (`0x1024331d…`). MCU→EG commands 10…19: 17 → `st[0]`, flag 1;
  **18 → `st[1]`, flag 4 (the reply to the version)**; 19 → `st[2]`, flag 8; 15 — 8 bytes
  into `st+0x18`; 10/11/13 → callback `0x10059587` (IDs `0x03040001/2/3`),
  12/14/16 → `0x1005953d` (flags `0x100…0x20000000` of the group `0xc2972274`).
  The family-1 state — `0xc18fb1ac`.

**A debugger check (a substitution, not a model):**
`storage_probe.py --post-event 0x12:1` calls `0x1005eb10(0x12, 1)` and records this
in the report's `debugger_fixtures`. The result (stock, 4 GiB, `reports/storage-permit.json`):
354 SD commands, 8178 block reads and 4 writes (`0x904800`), FS notifications
`0x439002d`×2 and `0x439002e`, the slot byte `0xc18e70ec` = **1**. So SDHCI,
the SD driver and FAT work in QEMU, and only the permission from the MCU is missing.
This does not prove video recording and does not replace the MCU model.

**The card is written (2026-10-30, two errors of the QEMU SD model fixed).** At
mounting, the firmware checks writing (`0x1025fab2`): creates a file, writes 512
bytes, closes. In QEMU the write returned `0x80005013`, the mount —
`0x04390088`, the medium status 2 → slot 3 → recorder mask `0x8`. The causes:

1. SDHCI set "transfer completed" together with "command done". The Nikon
   driver resets this early bit and waits for the real one. The generator patches
   `hw/sd/sdhci.c`: the write completes after the card is "programmed" (DAT0 busy),
   3 ms by default, `Z50_SD_WRITE_BUSY_US` (0 — disable), log
   `Z50_SD_WRITE_BUSY`. 200 µs is not enough: the driver does not make it (icount shift=6).
2. `ACMD22` (`SEND_NUM_WR_BLOCKS`) per the SD specification returns the counter most
   significant byte first; QEMU returns it in host order. The driver saw `0x01000000` instead of 1 and
   repeated the write. The generator patches `hw/sd/sd.c`.

The result (`storage_probe.py --post-event 0x12:1 --sd-writable-copy`, stock,
4 GiB, `reports/storage-acmd22.json`): the write check `0x04390080`, the medium
status 1, the FS notification `0x04390022`, 41 block writes. The firmware itself
created `/NIKON001.DSC` (512 bytes), `/DCIM`, `/NIKON/Z_50` (`fat_list.py`).
`--sd-writable-copy` writes into a one-shot copy `.local/<prefix>-sd-written.img`;
the source image is not opened for writing. The copy is deleted after the run (the list
of created files is already in the report); `--keep-sd-copy` keeps it. At start
old copies are deleted unless a running QEMU holds them. The base images
(`sd-lab.img`, `sd-4g.img`) are not touched.

The recorder (`record_probe.py --via recorder --card-permit --sd-writable-copy`):
slot 1, mask `0x801 → 0x810`. The card is no longer the cause of the rejection. What remains is `0x10`
(slot 5, the remaining `+0xbc` = 0, `0x1026ee8e`) and `0x800` (`+0x18 = 0`, the mode
flags from `0x10256c84`, present before as well). No MOV written.

The card still requires the `0x12` event from the debugger: the MCU path is not modelled.
The family-1 parsing (codec `0xc18da4d0`): wire-id → index `id<0x10 ? id :
id<0x20 ? id-3 : id-0xf`. EG→MCU id 1 — the version (`0x102433da`); MCU→EG id 2 —
the MCU version (`0x10243418`, length 0xe/0x18, type 10), id 3 — a status of 0x6a bytes
(`0x10243464`, bit flags), id 5 — type 0xc, id 9 — the state 0…10 (type 0xe),
id 0xb — type 0x10, id 0x11 — type 18, id 0x13 — type 0x13, id 0x15 — type 0xf.
`Z50_EXMCU_SYSTEM=1` (with `Z50_EXMCU_TEST_DEVICE=1`) answers the version with a packet
id 2 (`"02.10.00"`, `"Z 50"`) — the firmware accepts it (type 10 in `0x1005980e`).
`Z50_EXMCU_SYSTEM_PUSH=hex;hex` — packets for reconnaissance. Observations: id 0xb →
the firmware sends id 0xc (length 1); id 5 and id 9 → a write to the NOR flash
(`0x10000aaa ← 0xaa`, AMD, the code from RAM `0xc29e052e`), the flash is not modelled,
QEMU stops. The values of id 5/9 are guesses; no model is built on them.

**Card permission from the MCU model, without the debugger (2026-10-30).** The chain: the
family-1 MCU status id 3 (exactly 0x6a bytes, codec `0x10243464` → type 0xb) →
`0x03040002` (`0x10059586`, a 0x24-byte copy) → the APPCTL message `0x02000000`
(`0x1005c8a8`, a copy into `+0x13c`) → event 3 of the power machine (`0x10058c08` →
`0x1005d4e0`, `tbb` → `0x1005d664`) → `0x1005d426(obj, 0x05020101, data)` →
`0x10241768` → event `0x12` to the `CARD` module. `Z50_EXMCU_SYSTEM=1` now, after
answering the version, sends this status with zero fields (log
`Z50_EXMCU_SYSTEM_STATUS … fields=zero hypothesis=1`; `Z50_EXMCU_SYSTEM_STATUS=0`
disables it). The field values are not modelled: the firmware only needs the packet itself.

The check (`storage_probe.py --device-env Z50_EXMCU_TEST_DEVICE=1 --device-env
Z50_EXMCU_SYSTEM=1 --sd-writable-copy`, stock `57e834fa…`, 4 GiB,
`reports/storage-mcu-model.json`): no `debugger_fixtures`, the CARD events
`2, 0x12, 3, 0x13, 0x15`, slot 1, 383 SD commands, 41 block writes, created
`/NIKON001.DSC`, `/DCIM`, `/NIKON/Z_50`. Not modelled: the EG→MCU requests of family 1
No. 8 (length 5) and No. 10 (length 8): there is no reply, the log has
`Z50_EXMCU_SYSTEM_UNMODELED`. Video recording is not proven by this.
Note: the card GPIO model is disabled under `Z50_EXMCU_TEST_DEVICE` (both on `0x0426f000`).
Ghidra: Thumb targets in `-Targets` are written with bit 0 (`0x1005d4e1 name`).

A GitHub search for "nikon MCU" (5 repositories): `Pinksert/D90|D200|D300|D300S-firmware-analysis`
— a static analysis of images A (IO coprocessor) / B (main, Fujitsu FR),
CRC-16, XOR decryption of the D300S. There is no EXPEED↔MCU protocol or Z series.
All 9 repositories of the author (DSLRs on Fujitsu FR, except the `yiyin` fork). Applicable to the Z50:
- Segment CRC — CRC-16/XMODEM (`binascii.crc_hqx(data[:-2], 0)`, BE16 at the end),
  the same parameters as the Z50 module trailer.
- `NIKON001.DSC` in the card root is created by the D300 firmware too — the same as our Z50 in QEMU.
- `D300-emulator-analysis`: emulation at the function level, uITRON event flags,
  the B→EXPEED bus bit-by-bit (command = register | `0x80` read, LSB first,
  heartbeat `0xA6` → 7 bytes). The same approach as ours: model the peripherals by protocol.
- Picture Control NP3 (`NCP\0`, a TLV chain) — the Z-series format; the curve 257×BE16,
  the slider bytes `01 01`, otherwise the curve is silently discarded.
The rest (A/B headers, FR addresses, D300S XOR keys, D300 PTP) — DSLR only.

[NikonUnlock](https://github.com/summershrimp/NikonUnlock) (Z6/Z7, Z6 II/Z7 II):
service mode via PTP (`0x94FD/FE/FF`, `F001` entry, `F02D` reading of the item8 block
`0x1FFFC`, `F030` commit, `C102/C052` HDMI RAW); it does not patch the firmware. The Z50 is
not there; in the Z50 EG `movw` with these codes were not found (except `0xc102` in `0x1032b7ca`),
so for the emulator it is useful for now only as a USB/PTP reference.

**A GitHub overview of "nikon z30" and "Nikon Z" (pages 1–11, except 8 and 10 — HTTP 429).**
No MCU protocol (family 1, startup) and no SD-recording emulation in any of them.
Useful for the future:
- `ha1vk/wonder-lantern-z50-firmware` — a Z50 C2.60 patch (the same SHA-256
  `57e834fa…`), the shutter sound in quiet mode; files `SHUTTER.WAV`,
  `WL-SOUND.CFG` (PCM 8 kHz mono 16 bit ≤1.08 s). The hook addresses are not described.
- `PuzzleFF/zfc-patchkit` (Z fc C1.81, EXPEED 6): a mode table of 30×0x1C bytes
  (`+0` (h<<16)|w, `+4/+8` fps, `+0x14/+0x18` max/avg bps, the low word of `+0x10`
  — the quality mask), mapper `0x103543DC` (in the Z50 — `0x103543c4`). No caves ≥64 bytes;
  appending to the end of a module with a recomputed CRC was accepted by the camera; the trampoline
  `ldr.w pc, =addr`; a Thumb→ARM jump via a register caused a watchdog reset.
- `WonderLantern/nikon-fw-key-tool`: the container — the SHA-1 of the header, a module
  catalogue (name 16 bytes, BE32 offset/length), each module ends with a BE16
  CRC (poly 0x1021, init 0 = `binascii.crc_hqx(data, 0)`), XOR tables T1/T2/T3
  (not published); the Z50 is supported for decryption.
- `xtd1145/z6ii-fw-lab`: an MCU model of a Cortex-M4 (STM32F4: flash `0x08000000`,
  SRAM `0x20000000`, RCC `0x40023800`, GPIO `0x40020000+0x400*n`, USART
  `0x40004400/0x40011000`) — a template if `ex1630_021000.bi` is ever run whole.
- Nikon PTP (`laoziocean-code/z-cloud-ai`, Z30 04b0:0452): `0x90CC/0x90CD`
  Picture Control, `0x9201..0x9203` live view, `0x920A/0x920B` video,
  `0x9207` capture into SDRAM; the service mode (`nikon-z-region-unlock`, Z5/Z fc)
  — a settings block of ~128 KiB, byte 16 — languages.

A 4 GiB image (in the Z6 II 4 GiB mounted, but 512 MiB did not):
`create_sd.py emulator/.local/sd-4g.img --size-mib 4096`.

**What is needed for a MOV in the emulator (in order):**
1. Card readiness for the firmware: the recorder sees the mask `0x801`,
   FAT mounting by the firmware is not confirmed. SD — the stock QEMU SDHCI without
   a log, the image with `snapshot=on`.
2. The H.264 core: the core registers are not found yet. `0x24070000` — only
   clocking and reset. Candidates: the status `0x2016c010`, the events
   `ENCEVENT_*` (banks A/B, buffers 0/1, VD).
3. The frame source: a model of TG/VD and the ISP banks with a synthetic picture
   (still or repeated), like `make_cmos.py` in zr-qemu.
4. x264 encoding on the host and the delivery of buffers 0/1 with an interrupt.

### Open gate: what is known (2026-10-30)

- The sensor: the full area 5656×3918, the effective **5568×3712**, offsets 72/198
  (`0x1136b184`). The video frame sizes 3840×2160 / 1920×1080 / 1280×720 are nearby.
- The live view is read from the sensor with separate modes 1400×932 (3:2) and 1400×794
  (16:9), `0x1136b1c4…`. The tables 5568×3712 / 4176×2784 / 5568×3128 etc. in
  `0x11369af8`, `0x1136b2ac`, `0x1066f7b0` — photo sizes, not video modes.
- The read mode for 4K is a sequence of sensor registers over the serial interface, not a size table.
  It still has to be found (the sensor and TG task, sending over `0x2c0a….` and `0x2c08….`).
- The codec limit: H.264 level 5.1 (as the Z50 states) allows a frame up to
  36,864 macroblocks (~9.4 MP). 5568×3712 = 20.7 MP does not fit. A 3:2 with downscaling, for example 3456×2304 (31,104 MB, 30p — 933,120 MB/s at
  the limit of 983,040), formally passes.
- The open gate needs: a new read mode at the full height of 3712 rows
  (now for 16:9 about 3128), the processing and scaling setup for 3:2,
  a new row in the mode table (the frame size for the encoder and the container).
  There is no model of the sensor and the processing in the emulator; this cannot be checked without the camera.

**Open gate, study step 1 (2026-10-30, stock `57e834fa…`, statics only).**
- The video mode number: `0x1041834c(frequency 0x1521, size 0x151f, 0x1572)` and
  the same `0x103e7fea`. Size 2 (4K): frequencies 4/5/6 → modes 0/1/2; size 1
  (1080p): frequencies 0…6 → 3…9; `0x1572` = 1/2 (slow-motion) → 10/11/12.
  13 modes in total. There is no separate 3:2 or full-height row.
- The number is written into the shooting parameters (`0x1040c626(0x18, n)` → byte `+0x71`
  of the structure `0xc2020eb8`; reading — `0x1040bdd4(id)`). Only the shooting settings assembler
  `0x103387de` reads it (field `+0x1d9`); some fields there are rearranged into big-endian, that is the structure apparently goes to another executor.
- `0x10413b0e`: mode → subindex (`0x1065e0c4`: 0…9 the same, 10/11/12 → 3/4/3) →
  the ID lists of 0x1f8 bytes each (`0x10654c50` + type·0x30 + subindex·4). What these
  IDs are (pipeline stages?) is not established.
- The size tables `0x11369af0` and `0x1136b150…` — photo and live view: the full
  sensor 5656×3918, the effective 5568×3712 (offset 72/198), live view
  1400×932 (3:2) and 1400×794 (16:9), the "extended" 5600×3728 / 5600×3148.
  These are not sensor registers.
- There are no Sony-style "address/value" tables (`0x3xxx`) in the EG. There are two modules in
  the firmware: the EG and `ex1630` (the MCU), so the sensor driver is in the EG, but the format
  is different. Candidates from the service table (`0x11e0a688`, 0x18-byte records):
  `CaptureSensorService` (id 2), `SifDriver` (probably the reception of sensor data),
  `IscDeviceService`/the `ISCDEV` task, `FrontEndService` (`FRONTEND`, `PREPRO`).
- Next step: find where the assembler structure of `0x103387de` goes, and the
  handlers of `CaptureSensorService`/`SifDriver`. There should be the read
  window (rows) and the timings for each of the 13 modes.

**Open gate, step 2 (2026-10-30, statics).**
- The assembler output — the global settings structure `0xc20210ac` (150 literals).
  Field `+0x1d9` is read only by the "old/new" comparisons (`0x1033cf48`,
  `0x1033e506`, `0x1033f108`): they set the reconfiguration flags. The driver receives
  the mode indirectly; the static trace ends here.
- The second core is an **ARM926**: the blob `0x119ec030…0x11c32ef0` is copied to
  `0xc1000000` (the loader, literals near `0x102f9a5c`), the connection via IPCU
  (`Arm926IpcuService.c`, `A926_COM_RX/TX`). Inside: Bluetooth (`CAM_*`),
  `SdDriver.c`, `I2cDriver.c`, `GpioDriver.c`, `UartDriver.c`, a debug console.
  No strings about the sensor: the sensor is configured by the EG.
- The interrupt name table `0x10552920` (0x20-byte record): `SIF_0…7`, `PPC_0…4`,
  `MIPU_0/1`, `IPU`, `IIP`, `IDMAC_0/1`, `JPEG_*`. SIF — 8 reception channels from
  the sensor. The IRQ numbers are not derived from the table.
- `movw` with the sensor sizes: `0x104aa246`/`0x104aa2b4` (3712/3132, shifts 0x1d0/0x3a0) —
  a recalculation of 3:2 ↔ 16:9 coordinates (AF/faces?), not the readout. `0x102bf840…` —
  writing structure fields (`+0x12…`) into the registers `0xa60…0xa7c`, `0xc40…0xc64`
  through a function pointer (the block is not identified; 3136…3160 there are offsets, not heights).
- Conclusion: the read window was not found statically. Next — dynamics: in the emulator
  switch the mode (the properties `0x151f`/`0x1521`: 4K30 ↔ 1080p30) and compare
  the MMIO logs (`--trace-mmio`). The registers that change with the mode are
  TG/SIF/sensor candidates. If the capture path does not execute in QEMU on a mode change,
  first it must be made to start (the TG/VD model).

**Open gate, step 3 (dynamics, 2026-10-30).** `storage_probe.py --trace-mmio
--call-with 0x1041e100:0x151f,2 --call-with 0x1041e100:0x1521,4 --call-with
0x1041e100:0x151f,1 --call-with 0x1041e100:0x151f,2 --call-wait 6` (the property setter
`0x1041e100` → `0x101ec96e`, all returned 1; the phase marks — offsets of
`devices.log` in `debugger_fixtures`; `reports/mode-diff.json`). In each phase
the same 4 timer registers are written (`0x04281138/140/238/240`) and
`0x04282014`, `0x2016c010`, `0x2b000010` are read. No writes into the capture blocks, no difference
4K ↔ 1080p: the capture path is not started in QEMU, the mode change does not touch it.
Capturing the read mode dynamically is possible only after the TG/VD model, on which
the firmware will start the capture (live view). That is the next big step.

**The documents `wonder-lantern-z30/docs` (locally `upstream/wonder-lantern-z30`), what is
useful for the Z50.** Nothing about sensor readout and the ISP video path there. All
the `aspect-*` documents are about photo cropping and live view. Useful:
- The method: isolated execution of stock functions (Unicorn) on synthetic
  inputs and carrying the byte differences of a build into the ROM of a running QEMU via the gdbstub.
  For geometry this is cheaper than a full emulator.
- The photo-cropping lesson: changing the output size without changing the source window gave
  on the camera **a squeeze of the whole frame**, not a crop (the ISP fits the input into the output).
  For the open gate: changing only the size in the video mode table is useless. One needs
  the read window or the ISP source window above 16:9.
- The Z50 video mode table `0x106459cc`: 30 records × `0x1C`, including the hidden
  720p (records 20–23), like the Z30 `0x10713154`. The index and the copy: Z50
  `0x103542dc`/`0x103543c4` (Z30 `0x1035566c`/`0x10355754`).
- The encoder stores the maximum bitrate as 16 bits of "kbit/8": an overflow near
  536 Mbit/s, a safe limit near 400. The multiplexer: index tables of
  15,750 GOPs (about 125 min); slow-motion has a fixed 3 min limit.
- The Z30 → Z50 homologues (byte matches, votes): the size selector by area
  `0x1020BFDA → 0x101e60f6` (42), the internal sizes `0x1020BFC8 → 0x101e60e4`
  (42), the offsets `0x1020C072 → 0x101e618e` (15), the live view window `0x10197D78 →
  0x1017107a` (17), the processing request entry `0x100EF7B8 → 0x100f7b02` (10),
  the context preparation `0x100EF6DE → 0x100f7a20` (6), the "mode 2" calculation (the input
  minus the fields, Q16 scale) `0x1024C084 → 0x10224c58` (4, weak). These are candidates,
  not verified functions.
- The windows at the Z30 (and, judging by the tables `0x11369af0`, the same at the Z50): 3:2 `(0,0,5568,3712)`,
  16:9 `(0,292,5568,3420)` (3128 rows, internal `(16,300)`), 1:1 `(936,0)`.

**Open gate, step 4 (2026-10-30, Z50 statics).**
- The Z50 geometry getters — a set of short functions `0x101e60e4…0x101e61a0` over
  the tables in RAM `0xc18dbf38` (from ROM `0x11369af0…`): the internal size
  (`0x101e60e4(flag, area, size)`), the output (`0x101e60f6(area, size)`),
  the offset (`0x101e618e(area)` = base + `0xcc` + area·4) and others.
- **Video is bound to area 2 (16:9).** `0x10296c06` (near the video recording code)
  fills the metadata record `0x1028b18c(4, 0x1b, …)`: type 9 (or 0xc for the frame
  640×424), the internal and output size by area 0 and the offset
  `0x101e618e(2)` = `(0,292)` for ordinary video. These are the only getter calls
  with the constant "area 2". The others (about 60) take the area from a setting.
- The photo settings `0x501/0x502/0x503` (area, size, quality) are read near
  `0x103e8d78` and `0x103ebbf0`; this is not video. The Z30 derivative "capture area"
  `0x189E` at the Z50, by the homology of four places, is `0x15a0` (6 mentions, no direct
  writes via `0x1041e100`).
- The hypothesis for the open gate: the video path takes the sensor window from the area-2 tables.
  If the sensor read window is derived from it, the open gate is a video mode with
  the area-0 window `(0,0)`/5600×3728 instead of `(0,292)`/5600×3144, plus an encoder size
  ≤ 36,864 MB (3456×2304). Not verified: who builds the video-path window from these
  tables, and whether the sensor can read 3728 rows at 30p.
- Next step: find the area-2 consumers in the video path (who reads `0x15a0`,
  6 places: `0x1043fed4`, `0x1044010a`, `0x105412e6`, `0x105416c4` etc.) and
  play them in isolation (Unicorn), as was done for photos on the Z30.

**Open gate, step 5 (2026-10-30).**
- `0x15a0` — a 0/1 setting (`CaptureCapability` `0x1014d36a`, the menu `0x1054…`),
  not the video window. The hypothesis about it as a capture-area derivative is withdrawn.
- `watch_probe.py` (new): watchpoints on reads via the gdbstub (`Z3`),
  a PC/LR log, `--set ID:VALUE` (the setter `0x1041e100`) between the windows,
  `--from-start`. Self-check: `0x04282014` — 200 reads (`pc 0x101af104`).
  The area tables in ROM: the offsets `0x1136b250 + area·4` (area 2 =
  `0x1136b258` = `(0,292)`), the internal 5600×3728/5600×3144 in `0x1136b270`/
  `0x1136b27c`/`0x1136b2f4`. From reset and after a change of `0x151f` — **0 reads**
  (`reports/watch-area*.json`): in QEMU nobody requests the geometry, live view
  and capture do not start.
- The blobs the EG copies at boot (the log `Z50_COPY_COMPLETE`):
  `0x119ec030 → 0xc1000000` (ARM926), `0x11c5a700 → 0x80100000` (0x3540, the string
  `xevavc` — the AVC codec microcode), `0x11c5dc40 → 0x80100000` (0x57e30),
  `0x11cb5a70 → 0x80180000` (0x57a20, tables), `0x11c32ef4 → 0x80300000`
  (0x27800). The area `0x80xxxxxx` — the codec processor, not the sensor.
- The first copy `0x10000000 → 0xcc400000` (0x300000) starts with 128 KiB
  `0x10000000–0x1001ffff` that are absent from the update: this is the camera's permanent flash,
  in the emulator it is erased (`erased_prefix=0x20000`, `0xFF`). The shadow copy control:
  `0x101aa94c…0x101aaa9e`, the address translation `0x101ee4ce`.

**The zr-qemu documents (`upstream/zr-qemu/docs`), what matters for the Z50.**
- For the Z9/ZR **the sensor program, the parameter tables and the calibration are not part of
  the main firmware** ("some sensor resource bodies are absent"). The emulator
  substitutes a synthetic ROM parameter image and, for example, a line time of
  16.667 µs (a factor of 1200). Hence the main hypothesis for the Z50: the sensor
  read modes live in the permanent flash (128 KiB under the EG and/or NOR),
  which is why they were not found in the EG. Then the open gate requires either data from the flash
  of this camera, or EG code that itself substitutes the readout parameters.
- Their order of reviving the capture: "source gate → processing active state →
  the full output bank", the sensor frame DMA, MCU/GPIO peers with request confirmation
  (CCOMP). The sensor sequences were not restored: the peers answer with empty RX of the right shape.
- The methodology: the first unknown MMIO stops the run (PC, LR, address, width,
  value), do not turn the unknown into "0/success", repeat a successful run without
  tracing, separate functional progress from physical timings.
  The ZR (EXPEED 7) records 4K HEVC and 6K R3D only with functional models,
  not with real sensor programming.

**Open gate, step 6: who reads the flash (2026-10-30).** `watch_probe.py
--from-start --watch 0x10000000:0x20000 --watch 0xcc400000:0x20000` (the ranges
`ADDR:LEN`, `reports/watch-flash.json`, stock, the MCU model). Over the whole boot
the processor reads from here only 4 bytes of `0x10000080` (`pc 0x101b7992`, function
`0x101b7962`, `FirmwareManagement.c`: the loader version into log `0x2a02`). Nobody reads the shadow copy
`0xcc400000…`, after the checkpoint either. The DMA copying
(`Z50_COPY`) goes past the processor and does not count.
- Conclusion: at boot the sensor parameters are not taken from these 128 KiB. Two options remain:
  they are read only at the start of capture or live view (which does not happen
  in QEMU), or they lie in another storage (NOR at another address, EEPROM over I2C,
  the OTP of the sensor itself). There are no calibration strings in the EG, except the service names
  (`AdjustmentService`, `AdjustmentDataService`, `NonVolatileMemoryService`,
  `PixelMappingService`). The `OTP`/`calibration` strings belong to Wi-Fi.
- The writing into the flash (`0x10000aaa`, AMD commands) is done by the firmware itself at
  some MCU messages (id 5/9): settings are stored through it.

**Open gate, step 7: why the live view does not start (2026-10-30).** The runs
`storage_probe.py --point …` with stock and the MCU model (`reports/lv-entries.json`,
`lv-call*.json`, `lv-lock.json`, `lv-id7.json`; Ghidra: `reports/ghidra-lv`,
`ghidra-power-state`, `ghidra-mcu-id7`, `ghidra-appctl-conv`).
- The live view module `0x101f5e00…0x101f8400`, the state — the bytes `0xc18c0e1c`
  (+1, +2, +3, +8 …), all zeros after boot. At boot it receives only
  the events `0x25, 0x11, 0x22, 0x04, 0x2e` (via `0x10201187`) and starts nothing.
- The debug call of the USB-control API `0x101f7052` ("StartCameraLiveView",
  a fixture) returns `0x1e` (a 10 s timeout). The module sends the request `0x04100060`
  through its callback `+0x24` = `0x10058e6b` → `0x1005e1ea` → APPCTL
  `0x04000000` with the data `{1,5}`. The APPCTL handler `0x1005c8a8` passes it to the method
  `+0x60` of the current state of the power automaton (`0x1009a206`).
- The request is deferred: in the inhibit mask `0xc181b090+0x2d8` bit `0x2` is set;
  the method sets bit 0 in `+0x2e4` and copies `{1,5}` into `+0x2e8/+0x2e9`. The deferred
  request will be executed by `0x1005ea8e` when the mask becomes zero.
- Bit `0x2` is set by the entry into the current (startup) state `0x1006b92a`
  (`obj->fn88(obj,0,1,2)`). Its method `+0x14` handles the MCU status id 3 (hence the card event), its method `+0x18` (`0x1006ba4e`) moves the automaton further
  (`0x10099ec8(owner,4,…)`) only after the APPCTL message `0x02000001` (the
  `tbb` table `0x1005c91e`: index 1 → `0x1005c9b2`). This message does not arrive in QEMU.
- The family-1 codec table (RAM `0xc18da4d0`, 12 bytes each, index = id+1):
  MCU→EG id 2 (the version, type 10 → `0x03040001`), 3 (the status, 0xb → `0x03040002`),
  5 (0xc), 7 (0xd → `0x03040003`, 0x14 bytes of button and switch bit flags,
  byte `+0x1c` — the mode 0…3), 9 (0xe), 11 (0x10 → `0x03040004`), 14, 16, 18.
  EG→MCU: 1, 4, 6, 8, 10, 12, 13, 15, 17. The unanswered requests 8 (5 bytes) and
  10 (8 bytes) are the encoders `0x1024431c` and `0x102443d2`; the replies to them are id 9 and id 11.
- The MCU→APPCTL converter `0x1005dc82` turns into APPCTL only `0x03040002 →
  0x02000000`. `0x03040003/4` only raise the flags `0x200/0x1000` (`0x10172e60`).
  The id 7 packet of zeros (`Z50_EXMCU_SYSTEM_PUSH=07` + 0x57 zeros) reaches the firmware,
  but `0x02000001` does not appear. The sender of `0x02000001` is not found yet: among
  the constants of the APPCTL converters (`ghidra-appctl-conv`) it is absent.
- Next step: find the sender of `0x02000001` (a breakpoint on the APPCTL send
  `0x1005d116` with an id filter), model the replies to requests 8 and 10.
  Only after that will the firmware reach the sensor programming.

**Open gate, step 8: where the chain stands (2026-10-30).** The reports `reports/lv-power.json`,
`lv-post21*.json`, `lv-mode*.json`, `lv-queue.json`, `lv-drain.json`, `task-stacks.json`.
- `0x02000001` is sent by the method `+0x14` of the APPCTL object (`0x1005d136`). The pointer to it
  (`0xc181b0d4`) is read by nobody over the whole boot (`reports/watch-appctl-slot14.json`).
- The debugger fixture `0x1005d136(0xc181b090, buf)` goes further: the method `+0x18`
  sends event 4 to the automaton, then APPCTL `0x03000000`; the method `+0x3c`
  (`0x10099f5e`) queues the mode request `0x10203aba → 0x10201516`.
  The LV inhibit is not removed by this, and the mode request does not execute.
- The cause: the queue of deferred calls `0xc2387fbc` (40 records, the counter `+0x5a0`)
  is served by the task **CAPST**, and it hangs in the polling loop `0x101fe99a…0x101fe9ac`:
  every 5 ms it reads the property `0x3400` and waits for a non-zero value. Found by the new
  `task_stacks.py` (the task table `0xc18fff98`, the stacks of the waiting tasks).
- `0x3400` (the candidate) is written by `0x101e5010` via `0x10172710`. Who should call it
  at boot is not established yet: that is the next step.
- The Z30-style power report (`0x101acbbc`, the analogue of Z30 `0x101e37de`, bit `0x200`)
  and the Z30 status via `0x10059586` do not give `0x02000001` in the Z50.

**NikonUnlock (github.com/summershrimp/NikonUnlock, read on 2026-10-30).**
A utility for Z6/Z7 and Z6 II/Z7 II over USB PTP (Windows WPD): vendor codes
`0x94FD` (send), `0x94FE`, `0x94FF` (read), internal commands `F001` (entering the
service mode), `F002` (exit), `F006`, `F02D` (reading a block of 0x1FFFC bytes),
`F02E`, `F030` (saving), `C101/C102/C051/C052` (HDMI RAW). The Z50 C2.60 has the same
PTP table `0x11387fe0` (`0x94FD/FE/FF`, the handlers `0x1053d675…`) and a table
of internal commands `0x1138a154` (`F001…F037`, 0x1c-byte records, no `C1xx` in it).
The `F02D` block is close in size to the settings flash `0x10000000…0x1001ffff`
(0x20000), which is erased in the emulator. This is a hypothesis: the correspondence is not verified.
A virtual USB for QEMU would require a model of the USB device controller and a bridge to
the host. It is cheaper to call the PTP handlers from the debugger, like the other fixtures.

### The codec model: what has been found already (2026-10-30)

- The Ghidra name `0x10292d32 encoder_service_submit` is misleading: the path
  `0x10291e92`/`0x10292a12` → `0x1024edee` = `open(path, 0x301, …)`; this is a
  file service, not a codec.
- The encoder task: the handler `0x10276e4c`, the event object `0xc1f76c18`
  (`[0x10277440]`), the state `0xc1816a30` (`+0` stage, `+1` deferred start).
  The start `0x10277276` sends event 2 and waits for flag 4 (the object `[0x10277444]+0x34`).
  In stage 1 the task sets `+1 = 1` and answers only after event `0x10`:
  `0x10276a8c(1, &ok)` → stage 2.
- The notification callback `0x1027710a` (the pointer in `0x10277448`) translates the message IDs
  (`0x420c0001` and its neighbours, the literals near `0x10277190`/`0x10277438`)
  into task events: `0x80`, `0x100`, `0x40`, `0x800`, `0x1000`.
  The source of event `0x10` is not found yet. Next step: find the sender of
  `0x10` to `0xc1f76c18`, the `H264Driver` and the `H264DINT` task, then
  the model by the zr-qemu scheme (a frame snapshot → x264 → a guest buffer → an interrupt).

## A GitHub search for "qemu nikon" (2 pages, 12 repositories, 2026-10-30)

Nobody there emulates the Z50 or the Cortex-A9. What is useful to us:

- **WonderLantern/zr-qemu**: video recording works, but the Nikon codec is not executed.
  The model `qemu/nikon-z9-wave5.h` (a Wave5-compatible VPU, MMIO `0x16010000`,
  the commands create `0x8`, sequence `0x200`, encode `0x100`, query `0x4000`)
  encodes on the host with x265/x264 (`qemu/nikon-wave5-codec.h`: ultrafast,
  zerolatency, no B-frames, CRF 18). The frame is taken from the RAM planes
  (NV12/NV21, 8/10 bit), the stream is written back into the guest RAM, the completion —
  the reason bits and an IRQ. The multiplexer, the MOV and the file system are executed by
  the firmware. The model marks itself as "authored, not measured silicon".
- **Fly-beep-256/z62_qemu** (Z6 II, two EXPEED 6): the entry point `0x10020000` on both
  engines, as ours; the timer exactly 48 MHz `floor(virtual_ns*48e6/1e9)`; a shared
  RAM between the engines with one `RAMBlock`; the MCU (Cortex-M4) over the USART "bus"
  `0x04282014/18`; buttons by virtual time; the "0 debugger writes" mode.
- **new-Beginner/nikon-z62-qemu**: SDHC FAT32 4 GiB "mounts naturally",
  the guest writing goes into an overlay; the modules `eg1850_mas/sla`, `ex1850` (the MCU).
- **YCX81/z8-qemu**: MAIN = an EG module without the two CRC bytes; decryption via
  `WonderLantern/nikon-fw-key-tool`; Ghidra on an "analysis ELF" from the firmware slices.
- **RdWing/z8-qemu**: "bounded native recording" via functional models;
  buttons through the MCU path; `tools/virtual_recording_card.py`.
- **xtd1145/z6ii-fw-lab**: a "soak" run — 100 cold boots with thresholds
  (GPU upload ≥ 250 etc.); the hook `Z62_WLOG` in `physmem.c`/`memory.c` for
  a log of memory writes.

### The Z50 codec is not a Wave5

The Z50 firmware has its own EXPEED H.264 driver, not a Chips&Media VPU:

- the driver table: `ExMcuDriver`(1), `GpuDriver`(2), **`H264Driver`(3)**, `ExternalIoDriver`(4),
  `DisplayDriver`(5) — near `0x11e0aec0`;
- the descriptor of the interrupt task **`H264DINT`** (priority 4, stack 0x1000) near
  `0x11e0c44c`, nearby `DBGCMD`, `DBGUART`;
- the events `ENCEVENT_H264BUFFER0_ENCODED` / `…BUFFER1_ENCODED` (`0x1052d0bc`)
  and `DECEVENT_H264BUFFER0/1_EMPTY` — a double buffer of the stream;
- the strings `H264EV1` (`0x102bee20`), `AVC Coding` (`0x1064599c`), `LVENC`.

So the Wave5 model from zr-qemu does not fit directly. What can be borrowed is the
scheme: a frame snapshot from RAM → x264 on the host → the stream into a guest buffer → the interrupt
"buffer N encoded". For this, the MMIO and IRQ of the Z50 H.264 block must be found:
the handler of the `H264DINT` task, the registers of the `H264Driver` and the codec service
that `0x10276a8c` waits for. The frames for the codec must come from the path
sensor → ISP, and that does not exist yet either (`sensor_source.py`: 0 transfers).

## More readable code for AI

Locally installed: [Ghidra 12.2](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.2_build)
and JDK 25 in `.toolchain/reverse`. The hashes of the official archives are verified and recorded
in `downloads.json`. The system Java/PATH are unchanged. Ghidra supports
[headless analysis and scripts](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/RuntimeScripts/support/analyzeHeadlessREADME.md).

```powershell
./tools/decompile_z50.ps1
./tools/decompile_z50.ps1 -Firmware output/install-safe/EG1630S8.BIN -Output reports/ghidra-s8
```

19 target functions and the ARM memcpy were exported for stock/S8; for S8 also
the added intercept was separately found and analysed: `.c`, disassembly,
calls, INDEX and a manifest with the hash. The Ghidra projects are saved in
`output/ghidra-projects`, the settings in `emulator/.local/ghidra-settings`.
The script checks the marker of the specific run: Ghidra sometimes returns exit 0
even after a postScript error. This is no longer passed off as a successful export.

An example of a recovered check meaning:

```c
// unsigned arithmetic: values below 1000 are also rejected
if ((uint32_t)(record_start_state.recordable_ms - 1000) >= start_limit_word)
    reject_start();
// stock: 1798001; S5: 7499001
```

Ghidra does not restore the original names and does not recognise the purpose of all the fields itself.
The names in the export are our annotations; unknown fields are marked `unknown_*`.
There are decompiler warnings and incomplete indirect calls. The C must be checked
against the instructions and the execution. Searching for all identical numbers also does not replace
searching for their consumers; some matches are in data, and other constraints
may be computed without a literal.

## What remains for 4K with a lowered bitrate

The earlier explanation "exactly the encoder is blocked" was not proven. S7 NORMAL
changes the native quality to 1; S8 keeps 0 and changes only the bitrate pair.
In the new stand both pass the start check; S8 delivers 144/120 into the parameter block.
Confirmed on a working camera: with S8 (SHA-256 `a5c5a819251ee87a…`), 4K NORMAL
does not record. This feedback is not invalidated by the success of the isolated function.

### 4K NORMAL is defined by Nikon; S7 already copies the 1080p logic

The section "HIGH → NORMAL" in `reports/recording-lab.md` (the function `quality_contract`)
compares HIGH and NORMAL in every mode:

- in 1080p NORMAL differs by one recorder configuration byte `cfg[12]`
  (native quality 0→1); the mode row, the time and the file count are taken from the tables;
- in stock, 4K has its own NORMAL row (rows 1/3/5 of the table `0x106459cc`:
  the same frame, 72/60 Mbit/s) and non-zero q=1 records in the time tables
  `0x11382fb4` and the file-count table `0x11383104`. "Not defined" is wrong for the data;
- S6/S7 in 4K change the same bytes as 1080p (`same_as_1080p = yes`). Repeating
  this transfer makes no sense: on the camera S7 4K NORMAL already does not record;
- in S8 the recorder configuration and the native mode for 4K NORMAL coincide with HIGH,
  and the encoder parameter block coincides byte for byte with stock 4K
  (`000201000f00000000449508000e270700000000`).

The property `0x151c` reaches the recorder only through the handler `0x102562a2`
(byte `+5` of the snapshot `0xc288fe10`). Byte `+5` is read only by `0x10255532`, and for 4K
the forced HIGH `0x102556f0` acts there. What the S7 and S8 rejections have in common is
the state "4K and `0x151c` = 0", which stock never creates. Not yet checked:
the other subscribers of `0x151c` outside the recorder module (the UI, the menu rules, the record button)
and the intercept `0x103543c4` itself in S8 outside the stand (v7 also changed this reader and broke
recording in all modes).

For the next stage, observations at the boundaries already marked in the map are needed:
the delivery of the UI event into a working configuration, the state `0xc1f76ec0`, the calls
`0x10276caa`/`0x10277d18`, the service reply after the parameter transfer, the start of the RAW DMA,
the encoder output data and the file write operations. Until these boundaries are
implemented/verified, the answer "recording works" for new firmware is unavailable.
No new firmware promising a fix of 4K NORMAL was created in this work.

## A run with your own picture

### The live Nikon Z50 screen in Windows

```powershell
python emulator/live_camera.py --sd-image <tmp>/z50-scene-capture-sd.img --sensor-image emulator/.local/probe-scene-sensor.png
```

Here a card is specified on which the firmware has already created `NIKON001.DSC` and the `DCIM` folder. With this card the `01m31s` screen with the battery indicator was obtained. You can pass your own prepared FAT32 image. QEMU opens it in snapshot mode. The Tk window shows the LCD frames of the current session and passes the buttons to the firmware control handler. Closing the window ends the emulator. It requires the Python labs and `wish.exe` from Tk (in PATH or in `C:/msys64/mingw64/bin`).

To check the buttons in a live session, `camera_console.py` has the command `--script 'wait_lcd 300'`. It waits until the firmware reaches power state 4 and a non-empty frame appears in the directory of the current run. On timeout the scenario stops before REC. The `--save-card` key is available in `live_camera.py` as well. When the window is closed, QEMU carries the changes onto a separate copy of the card, and the file `card.json` in the session directory lists the FAT changes.

### A colour frame after RAW DMA and scaling

In the `live_camera.py` window the parameter `--frame-image <path-to-photo>` feeds the scene into the full-size sensor model. The loader interprets the pixels as sRGB, converts them into linear light and forms RGGB12. For example, grey 128 gives a reading of 884 out of 4095. When viewing the resizer dump, `native_pipeline_probe.py` performs the inverse conversion. The colour approach is taken from [the Z8 input frame generator](https://github.com/YCX81/z8-qemu/blob/main/tools/make_cmos.py). The geometry and the addresses remain parameters of the Z50 model.

For a full-size scene the session selects the build `.build/frame-scene-ch8` with the support of the short sensor command and continuous clocking. If it is absent, `.build/frame-scene` is used. A file explicitly selected via `Z50_QEMU_BINARY` has priority. The result of a standalone run depends on whether the firmware configures the DMA for this scene. When working with a VMware shared folder you can set in PowerShell `$env:Z50_SESSION_DIR = '<tmp>/z50-sessions'`: QEMU will save the logs and the updating LCD frame on the local disk. On a re-run a separate session directory is created.

From the repository root in PowerShell you can pass a photograph into the full-size path of S70R:

```powershell
$env:Z50_QEMU_BINARY = (Get-Item emulator/.build/frame-scene/qemu-system-arm-frame-scene.exe).FullName
python emulator/native_pipeline_probe.py --firmware output/usb-debug-s70r/EG1630UC.BIN --scene hardware-evidence/open-gate/preview-compare-strict-stock-0.jpg --output reports/my-scene.json
```

The path to the colour PNG is in `resizer_readback.preview`. The model receives an RGGB scene of 5600×3728, writes the RAW into the QEMU memory, reads it back for processing by the firmware coefficient table and saves the result from the output DMA buffer. The PNG combines the RGGB quadruple of readings into one RGB pixel. For smaller input windows a central part of the scene is used with the Bayer phase preserved. The optical position of the window and the colour rendering of the camera are not calibrated.

This run manually calls the stock setup functions and sets the buffers and the clocking. When the scaling stops, the report saves the reason; the PNG appears only after the processed data is written into memory. For the standalone-run check the same executable supports `boot_health.py --frame-image <photo>`.

### A standalone boot with an experimental RAW input

From the repository root run the command with the lab interpreter that has Pillow and NumPy:

```powershell
python emulator/boot_health.py --firmware firmware/extracted/z50-eg-stock.bin --sensor-image C:/images/scene.png --lens-ack --calibration-nor --sd-image emulator/.local/sd-lab.img --seconds 240 --output reports/scene-boot.json
```

`scene.raw` is saved into the session directory. The input image is fitted with its aspect ratio preserved into 2780×932, the free space is filled with black. The geometry and the RGGB12 packing into LE16 belong to the experimental input `RAW_NATIVE0`. The hashes of the source image and the RAW are in `provenance.sensor_image`. The transfers into the guest memory are counted by `sensor_evidence.raw_transfers`. The path `display_frame` appears if the controller has output a frame. For a key check on the same input, `camera_console.py` has the parameters `--camera-status --sensor-image C:/images/scene.png` and the commands `key menu`, `lcd`, `frame NAME`.

In the console the parameter `--calibration-nor` connects the calibration partition 0x3b. The command `power` reads the current and the previous power state. To keep the card contents after the shutter and REC presses, set `--save-card C:/images/capture.img` with a new file name. The console copies the source card before the boot and at the end prints the created or changed FAT directory entries in the field `new_or_changed_entries`.

To check REC on C2.60 after `wait_lcd 220`, run `capture_status`, `trace_rec_key press`, `observe_rec 1`, `trace_rec_key release`, `observe_rec 6`. The trace covers the handling of both fronts of the button during the calls and the resumption of the tasks between them. In [`reports/rec-key-worker-subscriber.json`](../../../workspace-2026-12-16/reports/rec-key-worker-subscriber.json) the stock handler compared the key word `0x2000` with the previous value 0, then saw the reverse transition. Both events were delivered to the subscriber `0x10058d6d`.

The direct diagnostic event `0x10` to the MRAP_M task in [`reports/recorder-live-snapshot-event.json`](../../../workspace-2026-12-16/reports/recorder-live-snapshot-event.json) reached the permission check. The result is 1, the rejection mask is 0. Next, the code at `0x10255b9c` checks the pointer from `0xc288ff60`. In this trace record the function exited with `r4=0xc288ff60` and `r1=0`. The stock entry `0x10256a0a` sets the pointer from the second argument before sending the event.

In [`reports/recorder-routing-allocation.json`](../../../workspace-2026-12-16/reports/recorder-routing-allocation.json) both REC fronts reached the application `0xc1824ef8`. The separate descriptor preparation call (`probe_movie start`, address `0x1013bc28`) received the address `0xc3ac96b0` from the allocator. The function did not reach the transfer of the descriptor to the recorder. For a source of type 0 it loads the pointer from `0xc18c06c8` and passes it into `0x101baa9c`. In a repeated session with a screen, a video mode and a ready card this pointer was zero ([`reports/recorder-source-buffer.json`](../../../workspace-2026-12-16/reports/recorder-source-buffer.json)). The console prints both pointers via `capture_status` and stops the diagnostic call before dereferencing an empty source.

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
