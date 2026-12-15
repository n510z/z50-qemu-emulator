# 33. EX MCU (STM32F407) in the emulator and what we take from dossiers 29/30/32

[Русская версия](exmcu-cosim.ru.md)

> Archival document. Original: [`Z:\proshivka\mv10\docs\33-EXMCU-COSIM-I-SVODKA-29-30-32-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/33-EXMCU-COSIM-I-SVODKA-29-30-32-RU.md), 2026-11-20.

Date: 2026-11-20. It answers the user's question "where do we stand with the STM32F407, is it
emulated, does the emulator work poorly because of its missing data" and sums up what is
applicable from docs 29, 30, 32.
Tags: [STATIC] static analysis (image bytes, disassembly), [UNI] Unicorn (the EX MCU core on a
host stand), [QEMU] QEMU (real SoC firmware code), [CAM] camera, [HYP] hypothesis; a combination
such as [STATIC+QEMU] means a static conclusion verified by execution in the QEMU-stand set-up.

Series outcome (from §7–§8, added during the transfer into the repository): the qemu-expeed
recipe does not transfer to the Z50 — the 2→4 transition is not triggered by the switch front or
by a status change (S164). But the QEMU↔MCU bridge was built and verified, and the real STM32F407
wakes up and answers the SoC over SPI — the first reply of real MCU firmware in the emulator
(S165). The boot was later driven to power state 4 by the NOR calibration and paired TG (S167,
see [history.md](history.md) and [S167-STATUS.md](archive/project/S167-STATUS.md)).

## 1. STM32F407 (EX MCU ex1630): what exists, what does not

| Item | State |
|---|---|
| MCU firmware | **PRESENT**: `emulator/firmware/extracted/ex1630_021000.bi` — a complete 512 K flash image + CRC16 (version 02.10.00) |
| Reverse engineering | **PRESENT, detailed**: doc 18 (A/B boot, USART2 PD5/PD6 with 256 B frames, command table `0x08041184` = {1,4,6,8,0xA,0xC,0x10,0x12}, the PowMgCyc power machine `0x2000F878`, 117 button contacts, wake-up keys) |
| Image execution | **PRESENT [UNI]**: [`mv10/tmp/exemu/`](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu) — Unicorn runs of `poweron 0x0802E0DC` / `poweroff 0x0802E1D0`, GPIO traces (`gpio-trace.log`, `boot-gpio.log`), 256 K SRAM dumps, power-pin tables (`power-tables.txt`), the pin decoder (`pin-descriptors.csv`); [`mv10/tmp/exemu2/ex_feed.py`](https://github.com/n510z/z50-firmware-re/blob/main/tools/research-scripts/exemu2/ex_feed.py) + `frames/` — feeding of frames cmd 01/06/0A/0C |
| **Coupling with QEMU** | **NO.** In `prepare_z50.py` the EX MCU is not a core but a set of hand-written hypothesis answers: `Z50_EXMCU_SYSTEM`, `..._SYSTEM_STATUS/PUSH`, `..._BOOT_FRAMES`, `..._LENS_ACK`, `..._SERIAL_IDLE_TEST`. The real MCU firmware is **not executed** in the emulator |
| Flash dump of the MCU from OUR camera | **NO** (`evidence/camera/` holds only SoC HWBOOT/SAPP artifacts). The image from the container is factory-made, but its per-device calibration banks MAKE/MODE/INDI @0x08004000/0x08008000/0x0800C000 are **zeroed** (doc 32 §6) |

### 1.1 Answer to the question "does the emulator work poorly because of the STM32 data"

**The missing data is not in that place.** The missing calibration banks are the calibration of a
specific unit (MAKE/MODE/INDI), and per doc 18 §9 they **do not affect the boot**; the SoC does
not read them at boot. Taking an MCU backup from the camera for the emulator's sake is pointless,
and there is no way to do it: over USB (livecore FEE2) the SoC memory is read, not the STM32; the
MCU command table has **no flash-read command** — status commands only. A backup would be needed
only before flashing the EX1630 itself (which we do not do anyway, doc 32 §6), and it would be
taken over SWD or the service USART1/USART6 — that is, by disassembling, not over USB.

**The real reason "the emulator never reaches live view"** (power 1→2→3→1 instead of 0→1→2→4) is
that the MCU dialogue in QEMU is invented and static: the SoC firmware waits for a **change** of
the status and for the OFF→ON switch front, while our model returns a single status. That is
exactly what the neighbours (qemu-expeed, Z6II) solved, and the recipe is already written down in
doc 29 §8.

## 2. Plan: MCU co-simulation (priority for the emulator)

1. **The cheap step (no code in QEMU):** reproduce the Z6II recipe via `Z50_EXMCU_BOOT_FRAMES`
   (doc 29 §8): a status frame cmd 2/8, class 2, subtype 1, plen 0x7C, **+0x04 main switch,
   +0x0F mode dial**; first an OFF frame, then ON (**power reacts to the FRONT**), then 6 statuses
   alternating the mode byte 01/00 at ~12 s steps. Plus a battery-report cmd 4 sub 3 plen 0x70
   (0x12=68, 0x14=0x1E, 0x18=0xAD1B, 0x24=0x1E, 0x25=4). Expectation: power leaves 2 not to 3 but
   further.
2. **If step 1 is not enough — a Unicorn↔QEMU bridge:** move the EX MCU USART2 into a socket (the
   QEMU side already assembles/parses the 256 B frames); on the other side,
   `tmp/exemu/run_ex1630.py` on the real ex1630 image. Then the MCU answers stop being a
   hypothesis, and buttons/levers ON/OFF are fed as SwMngCyc events (wake-up keys
   {0x0B,0x0D,0x0E,0x0F,0x10..0x14}, threshold subcode ≥4 for 0x14).
   Side benefit: closes §5.3 of doc 32 (which combination flips the boot gate port 7 bit 9).

## 3. What we take from doc 29 (the PDAF limit)

- **The strongest lead H2:** the correction map is **synthesised** by a generator (~20 points of
  unit data on a coarse 0..88 scale), and the group 1/2/4 rectangle `{y0=8, y1=80}` at 42.95
  rows/unit covers up to about row **3436** of the window — right next to the measured limit
  (3439.5 < L ≤ 3451.5). The decisive probe is reading `0x2006B3E0` in OG video
  (group number = (value−base)/0x39000) and the RAM copy of the group table `0xC18E8898`;
  the edit = replace a group with {0..88} or extend y1.
- **A live-edit lever already exists:** the S144 interception at the `0x1011643A` input (copy of
  the `0xC261EB6C` structure into `0xD038CB00`, writes via `P+0xA14`) — implemented in `c2.py`
  after the pattern of `--start`/`--pyr`.
- For the emulator: the whole bank `0x2006B300..B3FC` is modelled in z6-qemu as
  `capture_filter2_config` (`sources/z6-qemu-ref/nikon-z6.c`) — a ready register-map reference.
- Encoder: the full expeed6_h264 register table (base `0x24070000`, IRQ 110, CMD 0xC00,
  STATUS 0xC28, ACK 0xC30, IRQ_EN 0xC24, ENABLE 0x454, planes 0x438/0x43C, NAL ring 0x4B0/0x4B4,
  counter 0xEA4, ring entry 8 B) — straight into the `Z50_H264_ENCODE` port.
- Live view: matching the z30 fixture (`liveview_session.py::start_capture_fixture`) with Z50
  C2.60 starting from `disable_standby` + battery-report + `0x101F5210(0x29E, 1)`.

## 4. What we take from doc 30 (patents)

- **JP5915720B2** (a window of arbitrary position/size + thinning/addition modes) — the skeleton
  of the sensor model in QEMU and the explanation why the window is set separately from the
  "useful" rows; **Sony JP2011259116A** — the dictionary of IMX drive modes (row addressing by the
  decoder) — what exactly EXPEED writes into the sensor registers.
- **US9179113B2** (+RU family, readable without a proxy) — the reference block order
  **WB → demosaic → linear matrix**: a template for our "sensor → ISP → encoder" chain and for
  phase-by-phase comparison.
- **JP2012070337A** — pyramid video NR: exactly our pyramid (doc 25 §7); use this model to look
  for the remaining parameters (why pool slot 34 is sized for 567 rows).
- **US11563985B2** (Socionext) — two bus domains with a bridge and "the second processor drives
  the HW blocks": a skeleton for modelling A7+ARM926/IPCU.
- **JP2013243439A / JP6040594B2** — the mechanics of PDAF correction (a map from NVRAM +
  chroma interpolation, high-frequency transfer): the basis for the correction model in the
  emulator and for `pdaf_rowfix.py` v2.
- **US8797428B2** — star eater: the exact enable condition (shutter/ISO) — a candidate for a
  live switch-off.

## 5. What we take from doc 32 (signing/firmware)

- **The container signature is beaten** → S150 has two delivery paths: the bare module
  `eg1630_*.bin` (the path proven on the camera) and now a full signed container. So "baking the
  Open Gate recipe into firmware" no longer depends on the file format — only on the correctness
  of the edits themselves + the boot check in QEMU.
- EX1630 must **not be flashed** (zeroed calibration banks) — see §1.
- `LAPP` @0x10000090 and `0.02` @0x10000080 are unverified NOR-head artefacts; useful for the
  emulator once we run with `--nor-partitions`.

## 6. Sources

Docs 18, 21, 24, 25, 28, 29, 30, 32; [`mv10/tmp/exemu/`](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu), [`mv10/tmp/exemu2/`](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu2);
[`emulator/emulator/prepare_z50.py`](../workspace-2026-12-16/emulator/prepare_z50.py); `emulator/firmware/extracted/ex1630_021000.bi`;
`sources/abaeyens_qemu-expeed/`, `sources/z6-qemu-ref/nikon-z6.c`, `sources/WonderLantern_z30-qemu/`.

## 7. S164 (20.11, day): what was done per §2 and the results

### 7.1 Step 1 — OFF→ON frames per the Z6II recipe [QEMU]: a negative result

Run: `emulator/emulator/tools/s164-exmcu/run_variant.py VARIANT` (substitutes
`z50_input.camera_status_env()` in the process, the emulator code is not edited),
`boot_health.py --lens-ack --virtual-seconds 120 --sample-virtual 10` — the first run in
**virtual time** (stage 0 of the emulator sub-investigation; independent of machine load).
Reports: `emulator/reports/boot-health-s164-{baseline,edge,repeat,edge-toggle}.json`.

| Variant | What is fed | Power over virtual seconds | OSD |
|---|---|---|---|
| baseline | an "ON" status (byte 0x0F=1) after every MCU reply | 1 → 2 (30 s) → 3 (40 s) → **1** (80 s) | on from 80 s |
| edge | after the replies an "OFF" status, then a single "ON" (the front) | 1 → 2 (40) → 3 (50) → **1** (80) | on from 80 s |
| repeat | "ON" twice more as frames without a request | 1 → 2 (30) → 3 (40) → **1** (70) | on from 70 s |
| edge-toggle | the front + 6 statuses alternating byte 0x68 every 2 s | 0/1 → 2 (40) → 3 (50) → **1** (100) | on from 100 s |

Conclusion: in the Z50 the 2→4 transition is **not** triggered by the switch front or by a
"status change" — only the timing of leaving state 3 changes. The qemu-expeed recipe does not
transfer to the Z50; the baseline run repeated S161 (OSD 720×480) already in virtual time. So the
answer must be sought in the content of the MCU replies, not in their sequence — that is the
argument for step 2.

### 7.2 Step 2 — the real MCU: the execution core [UNI]

New files in [`emulator/emulator/tools/s164-exmcu/`](../workspace-2026-12-16/emulator/tools/s164-exmcu/): `ex_mcu.py` (the `CoMcu` core on top of
[`mv10/tmp/exemu/run_ex1630.py`](https://github.com/n510z/z50-firmware-re/blob/main/tools/research-scripts/exemu/run_ex1630.py)), `mcu_probe.py`, `co_probe.py`, `wake_probe.py`, `exdis.py`
(a disassembler with literals).

Fixed and added relative to the old stand of 17.11 (why it "kept silent"):

| Was | Now |
|---|---|
| SysTick was not fed → RTOS tasks never woke, USART2 never initialised | SysTick every "ms" (50 000 instructions = LOAD 0xC34F+1) |
| Interrupt entry from a task (PSP) with EXC_RETURN 0xFFFFFFF9 → return via MSP → **PC = 0** | 0xFFFFFFFD for a frame on PSP |
| The TOPPERS dispatcher idles **inside PendSV** (`0x080200F4..0x0802011E`, basepri 0x10↔0) and waits for a nested interrupt; there was no nesting | nested interrupts in this cycle (EXC_RETURN 0xFFFFFFF1) |
| — | USART2 polled (the HAL driver polls SR.RXNE/TXE, no DMA), RX/TX queue |
| — | GPIO: IDR = ODR for outputs (rail test), ADC: EOC always, DR = 0x800; I2C1-3: "ACK" at every step, data 0 |
| — | timers TIM1–TIM14: counting by PSC/ARR, UPDATE and CC interrupts |
| — | a synthetic call of a firmware function from the dispatcher idle (`synthetic_call`) |

Result: the MCU RTOS is alive — 600 ticks, 74 task switches in 600 ms, ~35 ms wall-clock per
1 MCU ms.

### 7.3 Where the MCU stands now [UNI]

- Without a wake-up the MCU sleeps as it should: USART2 to the SoC **is not initialised before
  POWER-ON** — the line to EG comes up only after the SoC power-on.
- Wake-up: a post of flag **0x10 into PowMg** = `0x080213AE(0x2000F8D0, 0x10)` (what the ON lever
  does through the router) → `0x0802E0DC` POWER-ON starts.
- The precondition `0x0802E3E8` (a dialogue with the PMIC over I2C) returns **non-zero on
  success** (doc 18 states the polarity the other way around). Without a PMIC model the MCU
  hangs polling the I2C flags; with an "all-ACK" I2C model it passes but the PMIC data is zero —
  so for the probe the precondition was substituted with "success" (`--skip-pmic`,
  stand-only).
- Next, POWER-ON waits on a timer delay: `[0x20014E1C]` is a `TIM_HandleTypeDef`, its `Instance`
  = **0** (nobody initialised it, the only write is from BSS zeroing `0x080038BC`), so CNT is read
  at address 0x24 and never grows. So before POWER-ON the real MCU runs some other
  initialisation (probably the battery/PMIC module after the battery insert) that our trial post
  skips.
- **The next step:** find who fills `0x20014E1C` (and the descriptor `[0x20014CE8+0x18]`): the
  TIM instance tables lie in `0x08003238..0x08003260` and `0x0803C4A0..0x0803C4C4`; approach from
  the wake-up through the real button path (key 0x14 → router `0x080228CC` → `0x0802D445`),
  not by a direct post.

### 7.4 The QEMU ↔ MCU bridge

`prepare_z50.py`, block **S164** (a copy from before the edit:
`emulator/emulator/backups/s163/prepare_z50.py.before-s164`):
`Z50_EXMCU_BRIDGE=port` — QEMU connects to `tools/s164-exmcu/bridge.py`, lock-step in virtual time
(`'T'+ms` → the MCU counts up to that time → frames `'F'+256 B` → `'A'`), every SoC frame goes to
the MCU USART2, the hypothetical answers (SYSTEM/LENS/BOOT_FRAMES) are switched off. The build is
a separate `qemu-system-arm-s164.exe` (`z50-link-s164.sh`); the regular exe is untouched.

Coupling check (20.11 14:33, [`emulator/reports/s164-bridge-mcu.log`](../workspace-2026-12-16/reports/s164-bridge-mcu.log) + the session `devices.log`):
`Z50_EXMCU_BRIDGE_CONNECTED step_ms=10`, the lock-step holds (MCU 4000 ms = QEMU 4001 ms), **the
first EG frame — a version request (channel 1, command 1, 24 B, "02.60.00 Z 50") — reached the
USART2 of the real MCU firmware** at 1210 ms. There is no answer yet because the MCU USART2 is
not up (POWER-ON not finished, §7.3). Speed: ~45 s wall-clock per 1 virtual second (the Python
MCU is the bottleneck). The run was stopped by hand after 4 s — EG simply waits for the answer.

### 7.5 What remains (in order)

1. Initialisation of the `TIM_HandleTypeDef` `0x20014E1C` before POWER-ON (§7.3) — then POWER-ON
   will reach raising USART2.
2. An I2C PMIC model with plausible values instead of `--skip-pmic` (currently the data is 0).
3. After the first MCU answer over the bridge — a 120 virtual-second run and a power comparison
   with §7.1 (expectation: 0→1→2→4, as on the camera).
4. MCU speed-up: remove the per-block Python hooks (they are only needed for the dispatcher
   idle).
5. The host test `test_frame_device.py` (compiles `nikon-z50-display.c` with API stubs) **does not
   compile**: the bridge code is behind `#ifdef QEMU_SOCKETS_H`, but errors remain that came with
   the z30-qemu S162 sync (`g_memdup2` in `nikon-z50-isp-pixels.h`, an int/unsigned comparison in
   the LCD output of S162, lines ~3326/3451). So the resizer edits of the emulator
   sub-investigation stage 1 (`models/nikon-z50-*.h`, included in the `-s164` build) are not verified by that test.
   Fixing the test stubs is a separate small task.

## 8. S165 (20.11, evening): the MCU powers on and answers the SoC

### 8.1 Three model bugs, not firmware bugs

| Symptom | Cause | Fix ([`tools/s164-exmcu/ex_mcu.py`](../workspace-2026-12-16/emulator/tools/s164-exmcu/ex_mcu.py)) |
|---|---|---|
| POWER-ON waits on a timer with `Instance=0` | the "PMIC check" `0x0802E3E8`, which S164 substituted (`--skip-pmic`), actually **initialises TIM10** (`0x40014800`, PSC 0x31, ARR 0xFFFF, OC, IRQ26) for the power-on delays | the substitution removed; the function passes on its own and returns 1 |
| The "power OK" pin poll `0x0802E05C` (50 measurements in a row every 10 ticks) never reaches 50 | the model's timer CNT jumped once per 1 ms | CNT grows by 1 on every read inside the ms (not beyond the ms step) |
| After POWER-ON a fall to PC=6 (memclr `0x08020576`: `push {lr}` not executed) | **a Unicorn 2.1.4 bug**: a `UC_HOOK_MEM_WRITE` hook on a conditional store inside an IT block returns to the CPU with the IT state not reset; the next translated block inherits a foreign condition (`ge`) | the logging RAM hooks of the base (`hook_w14`, `hook_dd20`) are not installed; **do not hang RAM write hooks on the MCU** (in `wake_probe.py` only under `S165_WWATCH`) |
| A task waiting on a flag never gets the CPU | the base stopped Unicorn at every block whenever the queue held **any** interrupt, even one disabled in NVIC (livelock) | stop only for an enabled one |
| Enables from one NVIC word were lost | the base stored an ISER write as is ("write 1 enables"), ICER/ICPR did not work | ISER/ICER/ICPR/ISPR semantics |

Along the way: the Unicorn quantum ends at a block boundary (the budget in the block hook), not
by `count=`.

### 8.2 Power-on [UNI]

A post of PowMg 0x10 (as the ON lever) → `0x0802E3E8` (TIM10) → pins → delays → 50 pin polls →
`0x0802DF8C` → POWER-ON returns 0 = success, PowMg `0x2000F878` = 0 (on). The PMIC/I2C is no
longer substituted.

### 8.3 The line to the SoC is not USART2 [STATIC+QEMU]

Doc 18 described USART2 from the low module `0x08001000..` (a RAM application `0x2003C000`,
entry `0x2003D090`). In the main firmware USART2 is raised only by the service path at 9600 baud
(`0x080368D0`, buffer `0x2003A004`).
**The working line of the main firmware:**
- **SoC → MCU: SPI1 slave** (CR1 0x2C9), receive DMA2 Stream0 channel 3, `SPI1_DR` →
  `0x2001484A`, 256 B; the line task `0x08029A74` (TCB `0x2001C22C`): sets up DMA, raises
  **PB14 = "ready"**, waits for flag `0x20014840` bit 0 (set by the DMA2 S0 ISR, IRQ56), checks
  the frame `0x0802971C` (length ≤ 0xF0·[0xFC], checksum = 0xFF), raises **PD12**, hands the
  frame to the protocol (callback `0x42010001`).
- **MCU → SoC: SPI4 slave** (CR1 0x289), DMA2 Stream1 channel 4, `0x20014A7E` → `SPI4_DR`, 256 B;
  the second line task `0x08029F2C` (TCB `0x2001C29C`, flag `0x20014A74`).

Check (`tools/s164-exmcu/link_test.py`): a version frame from the SoC at 235 ms → at **244 ms the
MCU produced a reply** `ch=1 route=1 len=14`, body `02 00 00 00 "02.10.00"`, checksum 0xFF; at
262 ms — an initiative frame `ch=0x0F route=2 len=16`, type 0x13. This is the first reply of the
real STM32 firmware in the emulator.

### 8.4 The bridge

`bridge.py` moved to SPI: a SoC frame waits until the MCU arms the receive, then is placed into
DMA2 S0; MCU frames are taken from the "memory → SPI4_DR" stream every ms and sent to QEMU. The
QEMU side (block S164, exe `-s164`) did not change.
Run: `tools/s164-exmcu/run_cosim.sh VIRT_SECONDS TAG` → `emulator/reports/boot-health-TAG.json`,
`TAG-mcu.log`.

## Provenance

- workspace: [`Z:\proshivka\mv10\docs\33-EXMCU-COSIM-I-SVODKA-29-30-32-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/33-EXMCU-COSIM-I-SVODKA-29-30-32-RU.md) — this document (the original, 2026-11-20).
- workspace: [exemu scripts](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu), [exemu2 scripts](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu2) — Unicorn runs of the EX MCU.
- workspace: [`emulator/emulator/prepare_z50.py`](../workspace-2026-12-16/emulator/prepare_z50.py), [`emulator/emulator/tools/s164-exmcu`](../workspace-2026-12-16/emulator/tools/s164-exmcu/) — the overlay generator and the S164/S165 co-simulation tools.
- workspace: [`emulator/reports`](../workspace-2026-12-16/reports/) — the S164/S165 run reports (curated copies: [../reports/](../reports)).

Document numbers in the text (the source tree's numbering):

| Number | Source file | In the collection |
|---|---|---|
| doc 18 | [`Z:\proshivka\mv10\docs\18-EXMCU-POWER-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/18-EXMCU-POWER-RU.md) | document not included |
| doc 21 | [`Z:\proshivka\mv10\docs\21-EMULATOR-BOOT-CHAIN-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/21-EMULATOR-BOOT-CHAIN-RU.md) | document not included |
| doc 24 | [`Z:\proshivka\mv10\docs\24-GITHUB-EMULATOR-OPENGATE-S161-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/24-GITHUB-EMULATOR-OPENGATE-S161-RU.md) | document not included |
| doc 25 | [`Z:\proshivka\mv10\docs\25-OPEN-GATE-TALL-CLEAN-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/25-OPEN-GATE-TALL-CLEAN-RU.md) | document not included |
| doc 28 | [`Z:\proshivka\mv10\docs\28-ITOG-20-11-I-VOPROSY-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/28-ITOG-20-11-I-VOPROSY-RU.md) | document not included |
| doc 29 | [`Z:\proshivka\mv10\docs\29-PDAF-ROW-LIMIT-DOSSIER-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/29-PDAF-ROW-LIMIT-DOSSIER-RU.md) | [pdaf-row-limit-dossier (Russian)](https://github.com/n510z/z50-open-gate/blob/main/docs/pdaf-row-limit-dossier.md) |
| doc 30 | [`Z:\proshivka\mv10\docs\30-PATENTS-EXPEED-DOSSIER-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/30-PATENTS-EXPEED-DOSSIER-RU.md) | [patents-expeed-dossier (Russian)](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/research/patents-expeed-dossier.md) |
| doc 32 | [`Z:\proshivka\mv10\docs\32-SAPP-FW-SIGNING-SERVICE-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/32-SAPP-FW-SIGNING-SERVICE-RU.md) | [fw-signing-service (Russian)](https://github.com/n510z/z50-sapp/blob/main/docs/fw-signing-service.md) |

