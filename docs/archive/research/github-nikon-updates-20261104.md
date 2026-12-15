# GitHub "nikon": updates, pages 1–6 (04.11.2026)

[Русская версия](github-nikon-updates-20261104.ru.md)

> Archival document. Original: [`Z:\proshivka\emulator\docs\research\GITHUB-NIKON-UPDATES-20261104-RU.md`](../../../workspace-2026-12-16/docs/research/GITHUB-NIKON-UPDATES-20261104-RU.md), 2026-11-03.

## Main points

In `nightglasses/z7ii-qemu` (Z7II, EXPEED 6) the registers of the `0x20380000/0x203c0000` blocks above
`+0x400` are described: the main output rectangle, its row stride and the addresses. These registers
exist on the Z50 too (checked against the EG code). **We have never read them**: all IMP dumps,
including `--imp-full`, end at `+0x3ff`.

Hence the new hypothesis about `0x2000`. We changed the IMP input to 3440/3446, but the output rectangle in
all builds stayed 3980×2240 — it is larger than the input. The meaning of bit 13 was **not found in
any repository**, and the hypothesis has not been checked on the camera.

The AGENTS entry "IMP has NO output-geometry registers" (the STATIC 2026-11-03 section) is wrong: the conclusion
was drawn from the first `0x400` bytes of the block.

## What was reviewed

| Item | Value |
|---|---|
| Search method | public REST API, `q=nikon`, `sort=updated`, pages 1–6 of 30 results each |
| Coverage | 180 unique repositories out of 1810 found |
| Failures | on page 3 the API limit triggered; the page was downloaded again and verified by hash |
| Commits | atom feeds: 48 repositories requested, 45 received, 3 names returned HTTP 404 (`gh` and `git` are not on the machine) |
| Code | 21 repositories downloaded as zip archives into a scratchpad, the search ran inside the archives without unpacking; no third-party code was executed |
| Verification on the Z50 | [`tools/eg_query.py`](../../../workspace-2026-12-16/tools/eg_query.py), the Ghidra export, the build bytes and `z50-eg-stock.bin`; the camera was not used |

z7ii-qemu, z62-qemu, z5mod and wonder-lantern-z30 were read in detail. `Fly-beep-256/z62_qemu`,
`z63-qemu`, `z9-qemu` and `z8-qemu` were only glanced through by search. `JKWTCN/z72-qemu` (active on 03.11, it
did not make it into these pages) and `He0xD4C0` were checked only via the commit feed.

Markings: **[Z50-CODE]** — checked against the Z50 code or bytes; **[CODE]** — checked in the code of another
repository; **[README]** — only the author's claim; **[HYP]** — not verified. Addresses from
other projects' firmwares apply only to the cameras named.

## 1. The IMP output rectangle: the most useful finding

**Source:** https://github.com/nightglasses/z7ii-qemu, `docs/devices/pairs/pixels.md`,
`modes.md`, `requests.md`, commit baa8aa78 (03.11.2026), Z7II C1.70. There is no LICENSE in the
root, and the files state GPL-2.0-or-later. We take only facts, we do not copy code.

Confirmation on the Z6II: https://github.com/new-Beginner/z62-qemu (GPL-2.0-or-later), commit
f9ed1dc9 (04.11.2026), `qemu/z62-video-isp/nikon-z62-video-profile.h` and the r55/r57 reports. There
a snapshot of the C1.70 firmware registers in QEMU is recorded, not a read from the camera.

### Register map (offsets from `0x20380000` and `0x203c0000`)

| Offset | Value (Z7II/Z6II) | Z50 function | Status for the Z50 |
|---|---|---|---|
| `+0x400` | `y<<16 \| OH` | `FUN_10111910` | [Z50-CODE] a write exists; values by analogy |
| `+0x40c` | `OW<<16 \| x` | `FUN_10111910` | [Z50-CODE] a write exists; values by analogy |
| `+0x404..+0x42c` | enabling WORK/MAIN, the selector `+0x424` | `FUN_101118aa` | [Z50-CODE] |
| `+0x430..+0x46c`, `+0x470` | WORK addresses, the row stride | `FUN_1011193c`, `FUN_10111af6` | [Z50-CODE] |
| `+0x488..+0x4c4`, `+0x4c8` | MAIN Y/UV addresses, the row stride | `FUN_1011193c`, `FUN_10111af6` | [Z50-CODE] |
| `+0x204`, `+0x208` | on the Z7II `+0x204 = (H<<16)\|W` | `FUN_10111336` | [Z50-CODE] a write exists |
| `+0x3d8` | the auxiliary input format | `FUN_10111726` | [Z50-CODE] a write exists |
| `+0x700/+0x704` | modes | `FUN_1011210a` | [Z50-CODE] a write exists |

The field names are the z7ii authors' interpretation; they themselves consider the physical
meaning partially unestablished.

### Where the Z50 takes these values from [Z50-CODE]

1. `FUN_1012654e` calls `FUN_10126074(…, 0x1b)`, and the latter fills in buffer descriptor 0x1b.
2. For 4K recording the descriptor is read from the table: `0x11369494` (3980×2240) and `0x113694a8` (10,14).
   The second rectangle: `0x113694bc` (3976×2236) and `0x113694d0` (2,2).
3. `FUN_100bbd7c` moves the descriptor fields from `ctx+0x1c4` into the `param_2[9]` packet:
   `+0x1ce/+0x1d0/+0x1d2/+0x1d4` — size and offset, `+0x1c6` — stride, `+0x1d8/+0x1dc` — addresses.
4. `FUN_100e19f2` calls `FUN_10111910` and `FUN_1011193c`, which write this into the registers.

The addresses `desc+0x14/+0x18` coincide with the main output addresses, so this is exactly the
MAIN descriptor. The `+0x4c8` stride is taken from `desc+2`.

### The rule `W = OW + 2·x`, `H = OH + 2·y` [Z50-CODE]

| Mode | OW×OH | (x,y) | Input W×H |
|---|---|---|---|
| 4K recording | 3980×2240 | (10,14) | 4000×2268 |
| FHD | 1862×1050 | (2,4) | 1866×1058 |
| 4K preview | 1392×782 | (4,6) | 1400×794 |
| Z6II video (another camera, a snapshot in QEMU) | 1508×846 | (4,4) | 1516×854 |

For the Z50 the rule holds on all the checked non-empty 4K/FHD/LV rows. The photo group is wider:
there are cropped rows such as 926×928 at (236,2), where the sum gives 1398×932. `FUN_100bc37c`
itself computes `OW + 2·x` and `OH + 2·y`.

The Z6II values: `+0x48 = 1516<<16|854`, `+0x400 = 0x0004034e`, `+0x40c = 0x05e40004`,
`+0x9c = 853`, `+0x4c8 = 1520`.

### Why this is suspicious

The bytes of the table `0x113691e0..0x11369600` match in S54, S63, S67, S71, S84, S87 and in the
stock EG [Z50-CODE]. The parametric builds S84–S87 do not touch it either. So at the input 3440/3446 the
output stayed 3980×2240.

- **What the project has already seen:** `pipeline_consistency_lab.py` on S67 reports the conflict
  `frame buffer 0x1b [3980, 2240] (stride 3984) outside ISP row 5 [3446, 2236]..[3446, 2268]`,
  and [`docs/EMULATOR-V11-README-RU.md`](../../../workspace-2026-12-16/docs/EMULATOR-V11-README-RU.md) mentions the same for S62. This was not connected
  with the IMP registers or with `0x2000`.
- **Why the problem is not visible on S84:** on S84 the lab writes `consistent`, because
  it checks the static tables, and the live parameters do not get into them.
- **Warning:** S87 may give a false "everything is consistent" for the same reason.

### The hypothesis about `0x2000` [HYP]

The IMP processes all the columns of the input, but by the frame sync pulse the output rectangle 3980×2240
is not filled in. Instead of `0x2` (end of frame), `0x2000` arrives. Consistent with the hypothesis:

| Observation | Why it is consistent |
|---|---|
| The columns finish normally (`0x8`); `0x2000` arrives only on the sync pulse | the output filling is checked at the end of the frame |
| `0x2000` also occurs in the single-IMP mode (S81) | the cause is not the split into two IMPs |
| A multiple of 16, a stride of 6000, 6 tiles did not help | they do not change the output rectangle |
| The working 4000 and FHD do not produce `0x2000` | there `W = OW + 2·x` holds |

The z7ii model requires the main rectangle to lie inside the input, but that is a rule of the model, and
not a proven property of the hardware. Other causes are possible, including `0x20202048` (S87).

### What to do next

1. **Without reflashing.** Read `0x20380400..0x203804cc` and the same at `0x203c0000`, plus `+0xc4`
   and `+0x204`, first on the working 4K (4000). `--imp-full` currently reads only `0x400` bytes
   (`tools/z50_usb/z50_sequence_capture.py:183`, `z50_debug.py:149`); it must be extended.
   The S69 firmware range allows `0x20380000..0x20400000`. For the builds with the replaced table
   of S86 this must be checked before running.
2. **Expected values on the working 4K** (from the table and the Z6II format; this is a forecast):
   `+0x400 = 0x000e08c0`, `+0x40c = 0x0f8c000a`, `+0x4c8 = 0xf90`. If `ctx[0x378] == 2`, the stride
   will be `0xfc0` because of the alignment to 64. A mismatch refutes this part of the conclusion.
3. **At the 3440 failure.** If `+0x48` equals 3440 while `+0x40c` is still `0x0f8c000a`, the discrepancy
   is confirmed on the hardware. One must read before releasing the IMP: S81 showed that after release the
   block is not readable. It is safer to extend the S76 snapshot to `0x500` bytes.
4. **Checking the hypothesis (a new build).** For W=3440 put the output 3420×2240 (stride
   3424) into the table, the second rectangle 3416×2236, keep the offsets. It is better to change
   the table rows rather than the result of `FUN_10126074`: that way the UV address
   (`param_1+0x30`), which depends on the stride, will be recomputed by itself.
   Separately check `0x1136950c` (an alternative row) and `0x113694f8` (the 0x20 buffer, 3980×1120).
5. **The lab.** Feed the armed S84–S87 parameters into `pipeline_consistency_lab`, otherwise
   it shows the state without the live settings.

## 2. About bit 13 (`0x2000`)

**The meaning of the bit was not found anywhere.** z7ii and z62 confirm only what we already know: the read
and W1C at `+0x24`, the error mask `27EF2080`, IRQs 99/100 [CODE]. The z7ii model emits its own
events `0x1002` and `0x400`, and the authors explicitly call them functional conventions, and not
hardware behavior.

What can be taken [README, Z7II]:

- **Startup order:** `+0x10=1`, then `+0x08=1`, completion `+0x0c=1`, stop `+0x00/+0x04`.
- **IRQ mask:** `+0xe8`, a bit with the value 1 forbids the corresponding event.
- **Consumer subscription:** `0x1402` = `2 | 0x400 | 0x1000`.
- **The pair `0x400`/`0x1000`:** may hint at the meaning of the bits that we see at the start of a frame.

In our log `+0x18` is the channel mask, whereas in z7ii it is a virtual flag. Here the Z50
data is more accurate than the model.

## 3. The `0x20202000` block, the connection with S87

Source: z7ii `docs/devices/staging/protocol.md`, Z7II. The block is named `staged_configuration`:
a bracket at `+0x10` (0 — snapshot, 1 — publish), the commands `+0x08/+0x0c/+0x14`, the events `+0x2c`,
the mask `+0x20`, IRQ123. The authors emphasize that the atomicity of the application is not proven [README].

On the Z50 the literal `0x20202010` is present in the functions `0x10110614..0x101106c4` [Z50-CODE]. If S87 changes
only the table entry, that is fine, but keep in mind in the analysis: the value may be applied not
immediately [HYP].

## 4. The stock service entries and memory reads F032/F033

**Source:** z7ii `docs/ptp/` (the handbook of 03.11), Z7II V1.60/C1.70, on the authors' camera [README].
`0x94FD [0xF032, address, length, 0, 0]` reads; `0x94FE [0xF033, address, length, 0, 0]` writes up to
`0x400` bytes; `F001` is needed first.

**Both commands are present on the stock Z50 C2.60** in the table `0x1138a154` [Z50-CODE]:

| Command | Z50 handlers | What is visible in the code |
|---|---|---|
| F032 | `0x103488f8`, `0x103489ec` | only the length ≠ 0 check, the sending `0x104198fc` |
| F033 | `0x10348a4a`, `0x10348a72`, `0x10348aaa` | the length 1..`0x400`, a write to the given address |

In these handlers there is **no** prohibition list like the Z7II one (`0x104b0098`)
[Z50-CODE, static only; the check could be elsewhere]. It was not run on the camera.

**The usefulness is moderate and with risk:**

- Our FEE0/FEE2 already covers reading, but FEE0 sometimes hangs the PTP. F032 goes through the same
  send function, so it can hang the same way [HYP].
- **Do not use F033:** a write not restricted by video mode violates the user's requirement
  and can spoil the camera. On the Z50 `F001` calls unanalyzed functions, and on the Z6/Z7 it is
  connected with the NVRAM (see AGENTS).
- According to z7ii, data to `0x94FD` instead of `0x94FE` hangs the session until power-off.

We do not use the `docs/ptp/recovery.md` page about the update key: it does not concern the tasks of the project.

In addition, z7ii confirms on the Z7II the table of service codes: `T5` (`0x9509–0x950F`) is dead
there [README]. On the Z50 the subcommand list is similar (161 entries, the ranges `F001..F2B9`,
`A0xx`, `B0xx`, `C001`)
[Z50-CODE].

## 5. A module loader from SD: fewer reflashes

**https://github.com/youyli03/z5mod**, commit 8a1bfdca (02.11.2026), MIT, except the files excluded in
LICENSE (for example, the masks), Z5 C1.50, EXPEED 6. Claimed as verified on the camera [README].

- The patch replaces the draw-callback of a menu line with an appended loader. The loader reads the
  file from the card, checks the container, the size and the CRC, and launches it. On an error the usual line is drawn.
- The code is re-read from the card at every menu redraw, so a new trial is a file replacement.
- The image base is the same as the Z50 one (`0x10020000`); the Z5 addresses do not transfer to the Z50.

Applicable: a ready-made sample for an item from `z50-dev-ideas-backlog`. The ABI rules are useful:
`svc #6`, declare `r0-r3,ip` as clobbered, do not touch `r9`, flush the I-cache, keep the state
on the heap. This will not make the camera safe: the loader itself is still installed by reflashing.

## 6. Ideas for the emulator

| From where | What to take | Status |
|---|---|---|
| z62-qemu r97, `z62_main_stream.py` | the frame number `floor(time_ns*30/1e9)`, without accumulating missed frames; counting the DMA acceptance and completion separately | [README, Z6II] |
| z62-qemu r96 | an observer of the kernel waits on GDB `Z1` without writing to memory | [README, Z6II] |
| z62-qemu r55–r57 | the parsing descriptor → packet → registers; their `inspect_z62_paired_contract.py` is directly analogous to our task; do not repeat the mistake of transferring addresses between cameras | [README, Z6II] |
| z7ii `pairs/*.md` | the IMP model in QEMU: add `+0x400..+0x4c8` and a rectangle check as an explicit hypothesis | idea |
| z8-qemu e17a2590 | reading real registers only from an allowed PC, off by default | [CODE, Z8], idea |
| z30-qemu e365ac4e | a synthetic RAW and diagnostics of the capture life cycle (the same line as our overlay) | [README, Z30] |

Important: z62 r98 in the emulator ends with the same error "Turn camera off and then on again" that
we saw on S23. The cause was not found there, so no connection with our case can be claimed.

## 7. New features and other things

- **wonder-lantern-z30** (MIT, except the sound files, 03.11): bitrate profiles in the menu with saving
  into `WL-VIDEO.CFG`, 4K 200/168 Mbit/s. The 4K row has not been checked on the camera yet [README]. The
  record format of the modes table will be useful for `0x106459cc` on the Z50; do not transfer the Z30 addresses.
- **wonder-lantern-z30, `sensor-readout-locating.md`:** claims that the sensor readout modes
  are outside the EG. For the Z50 this is not confirmed: we set the sensor window via ch8 (S50).
  The authors consider 4K60 unreachable by a patch [README].
- **tokim25/nikon-z30-research** (19.10): after an experimental build the Z30 went into an early
  boot loop every 15 s; USB was not detected, buttons and battery removal did not help, a recovery
  path without service was not found [README]. This is an argument for keeping `photo_safety_probe` mandatory.
- **zfc-patchkit** (Zfc, MIT, 26.10): nothing new; **PIPA12344/NikonFirmwarePatch-04.18** (Z8, H.265
  Log, 02.11): not relevant to the Z50, there is no H.265 here.

## 8. Known repositories: what is new

| Repository | Last commit | Outcome |
|---|---|---|
| nightglasses/z7ii-qemu | 03.11 | **the main source** |
| new-Beginner/z62-qemu | 04.11 | **new**, r98 |
| youyli03/z5mod | 02.11 | **new** |
| WonderLantern/wonder-lantern-z30 | 03.11 | bitrate, fonts, the date on JPEG |
| WonderLantern/z30-qemu | 03.11 | synthetic RAW |
| WonderLantern/z8-qemu | 01.11 | reading a register dump, Z8 video |
| WonderLantern/z7-qemu | 01.11 | the shoulder display, a build under Windows; no pipeline |
| XinmiaoZhao/NikonFirmwarePatch | 31.10 | documentation; v0.3.0 already analyzed |
| ha1vk/wonder-lantern-z50-firmware | 31.10 | the shutter counter; already taken into account |
| WonderLantern/WonderLantern-z6 | 30.10 | only a firmware release |
| WonderLantern/Fenestra | 29.10 | the initial commit; no Z50 |
| xtd1145/z6ii-fw-lab | 29.10 | already taken into account |
| simeonpilgrim/nikon-firmware-tools | 27.10 | D3200 patches, dependencies |
| WonderLantern/z9-qemu, zr-qemu | 23.10 | EXPEED 7 |
| aquarat/fpsup | 23.10 | synchronization; no new facts for the Z50 were searched |
| summershrimp/NikonUnlock | 19.10 | no new commits |
| fdkevin0/nikon-firmware-tools | 12.10 | EXPEED 7 (ZR) |
| WonderLantern/z6-qemu | 10.10 | no new commits |
| Ekrynox/Nikon-Ekrynox-SDK | 12.06 | no new commits |
| WL-z6 | — | not found under the name `WonderLantern/WL-z6` (HTTP 404) |

## 9. Not related to the task

- **Emulators and research of other cameras (ideas only):** Fly-beep-256/z62_qemu,
  new-Beginner/nikon-z62-qemu, YCX81/z8-qemu, fenestra-z8, WonderLantern/z63-qemu, NLoader,
  NijiN, nikon-z9-0532, z8-halfpress, z8-custom-shutter-sound, D300-emulator-analysis,
  OpenEXPEED D90, nikond750, Nikon-1 J5, P7000, P520, LS-8000, Nikon_Z5_2-firmware-research.
- **Camera control, PTP on a PC and a phone:** nikon-remote, Nikonect, OpenZCine, Zync,
  NikonLink, NiConn, ZConnect, ZCloudAI, z-cloud-ai, libgphoto2, xGRC, Iride, reflex,
  camera-connect-sdk, z8-studio, z8-wifi-drop, nikongeotag.
- **Color, RAW, recipes:** Nikon-Recipes, np3-lab, 1dlut-z30-filters, raw-files, ticoraw, cNEFX,
  nikon-pixelshift-rust, JSR_for_Z8, Save_Z8, Focus-Points, NCP-Analysis, RAWArchiver.
- **Microscopes and lithography:** nd2 and the related ND2 utilities, nis-useq, ZMART, microscope-agent,
  ovl-analyzer, nikon-expert.
- **Scanners and accessories:** nkscan, NMEA-Pro, A-format interface, syrp-controller.
- **Other (websites, price monitoring, study projects, name coincidences):** the remaining results.
  Ran-ying/nikon-newfw-tools is empty. EE513Project1 — a characterization of the Z50 sensor by a
  student project, not related to the firmware.
