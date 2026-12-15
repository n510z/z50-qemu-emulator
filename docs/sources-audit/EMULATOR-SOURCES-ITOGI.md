# Sources for the complete Z50 emulator pipeline "sensor → ISP → encoder → MOV"

[Русская версия](EMULATOR-SOURCES-ITOGI.ru.md)

> Archival document. Original: [`Z:\proshivka\isledovania\2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md), 2026-12-04.

Date: 2026-12-04. The original question: of the 247 downloaded folders (`<workspace>\mv10\sources\`),
is there really no data that would make the emulator work end to end; if not — look at how Sony
cameras with a similar processor are emulated. Reports of the sub-investigations of the series of
2026-12-04: `<workspace>\isledovania\2026-12-04-emu-sources\`
(`e1-inventory`, `e2a-expeed6`, `e2b-nikon-qemu`, `e3-sony-milbeaut`, `e4-web`).

Classes: **[CODE]** — a file was read (file:lines), **[DOC]** — a README or web page only,
**[UNI]** — executed on a host stand, **[HYP]** — hypothesis. **[CALC]** — derived and re-checked
against the image code, the decompilation or a source file (list in §3). A suffix after a comma
(E2a, E2b, E3, E4) names the sub-investigation report the fact comes from. None of the downloaded
repositories was ever executed.

---

## 0. Direct answer

1. **A ready-made pipeline for EXPEED 6 (our chip) does not exist anywhere** — not in any of the
   247 folders, not on the web. This is confirmed by a complete account of the folders and by a
   separate web search.
2. **My earlier phrase "no model was found anywhere" was inaccurate.** The building blocks exist,
   and the most important one — the register protocol of the H.264 encoder of our chip generation —
   exists and **matches the Z50 driver**. It is the model `expeed6_h264.c` from the repository
   `abaeyens_qemu-expeed` (Z6II, the same EXPEED 6). It had been sitting with us since earlier
   research series and was never integrated, because nobody had checked its conformance to the Z50
   protocol.
3. **The emulator can be brought to "press REC → a decodable MOV lies on the virtual card".** This
   is how every public project works in which recording in the emulator works at all: the firmware
   writes the file itself, and the encoding is done on the host. What this will not give: the
   bitrate, the file size and the limits of the real encoder (for example, the "1.3 million
   macroblocks per second" limit) the emulator will not reproduce — nobody has these algorithms,
   not even WonderLantern (EXPEED 7).
4. **Sony can barely help here.** BIONZ has different addresses and a different protocol; none of
   the three Sony emulators ever reached the encoder or recording. A "similar processor" is not
   Sony but the Milbeaut/SC2000 family (GoPro HERO7, Pentax K-3 III Mono): ISP register headers
   exist there, but they have no emulator either.
5. **The main blocker is not missing data.** In our QEMU the firmware sits in an error state
   ("Err" + dialog), rejects recording and does not open the menu. Until that is removed, the
   encoder model cannot be checked in QEMU. It is separate work (step 0 in §7), needed for both
   tasks of this series.

Estimate: after the blocker is removed — 3–5 working days to the first decodable MOV in the
emulator (an estimate by sub-investigation E2a from lines of code, not from experience), plus
another 20–40 hours by my estimate [HYP], if a real encoder is needed instead of a static picture.

---

## 1. What was done

| Sub-investigation | Task | Method | Result |
|---|---|---|---|
| E1 | complete account of 247 folders | `git ls-files` of every folder (index only, no disk walk), 30 keywords over file names, READMEs of 58 folders | [`e1-inventory\INVENTORY-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e1-inventory/INVENTORY-RU.md), `inventory.csv` (247 rows) |
| E2a | abaeyens qemu-expeed against the Z50 | reading the model (519 lines), all 219 accesses of the Z50 driver to `0x24070000` from the decompilation, a disassembler of the interrupt handler; host stand | [`e2a-expeed6\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e2a-expeed6/REPORT-RU.md), `tools\bench_z50.py`, `out\bench_run.txt` |
| E2b | the Nikon-QEMU family (WonderLantern and clones) | reading code from file listings | [`e2b-nikon-qemu\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e2b-nikon-qemu/REPORT-RU.md) |
| E3 | Sony and the Milbeaut family | reading code, copies of small folders | [`e3-sony-milbeaut\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e3-sony-milbeaut/REPORT-RU.md) |
| E4 | web search | primary sources (raw GitHub files, the qemu.org API) | [`e4-web\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e4-web/REPORT-RU.md) (624 lines) |
| consolidated check | cross-checking key claims | reading the original C file of the model, the decompilation and disassembly of the Z50 driver, re-running the E2a stand, checking file availability on the web | §3, §8 |

---

## 2. What exists for each link of the pipeline

| Link | Best source | What we take from it | Class |
|---|---|---|---|
| Sensor capture | `WonderLantern_z30-qemu` (Z30, EXPEED 6): periodic TG pulses, a 4-channel handshake, SPI exchange with the MCU | a timing sample; most of it is already done on our side | [CODE, E2b] |
| ISP | `WonderLantern_z30-qemu`: `nikon-z30-isp.h` + `nikon-z30-isp-pixels.h` — reads guest RAW buffers via its descriptors, writes NV12, raises IRQ 99/102 | we already have an ISP model (`emulator\emulator\qemu\nikon-z50-isp*.h`); from z30 one can take the "descriptor → NV12 → IRQ" transaction itself | [CODE, E2b] |
| **Encoder: register protocol** | **`abaeyens_qemu-expeed\qemu\expeed6_h264.c`** (EXPEED 6, window `0x24070000`, IRQ 110) | ready-made status/ACK/mask, bitstream banks, NAL rings, NAL record format — everything matches the Z50 driver | [CODE] + [UNI] + [CALC] |
| Encoder: real encoding | OpenIPC/qemu-bench (web): `hantro-h264.c` (53 KB), `hantro-h264-inter.c.inc` (89 KB), `hevc-enc.c` (74 KB), the `hisi-vedu.c` framework (68 KB) | a real H.264/H.265 encoder without external libraries, GPL-2.0+; the "registers + DMA from guest RAM + ring + IRQ" framework | [CODE, E4] + [CALC: the files and calls are in place] |
| Encoder → file (architecture) | `WonderLantern_zr-qemu` / `z9-qemu` / `z8-qemu` (EXPEED 7): `nikon-z9-wave5.h` + `nikon-wave5-codec.h`; recording of 2×30 s claimed (4K HEVC Main10, 6K R3D) | the scheme "grab a frame from RAM → codec on the host → bitstream into guest RAM → IRQ → the firmware writes the file"; the acceptance template `recording-qualification221.json` | [CODE] + [DOC] |
| MOV | native firmware code — no model needed; `waiw18_video-to-camera-mov` — Nikon requirements for a reproducible MOV | verification of the result | [CODE] |

Of the 247 folders, 36 are emulators. Full movie recording is implemented only by WonderLantern on
EXPEED 7; on EXPEED 6 (z30, z7, z5, z62, z7ii, D780, D850, D750, abaeyens) nobody has recording.

---

## 3. The key check: the abaeyens model against the Z50 driver

### 3.1. What matches

| Mechanism | abaeyens `expeed6_h264.c` | Z50 driver (C 2.60) | Result |
|---|---|---|---|
| Window | `0x24070000`, 4 KB | accesses through the wrappers `0x102bed0a` (read) and `0x102bf612` (write) to `+0x24070000` | matches |
| Interrupt | GIC 110 | `int_register_helper(0x6e, …)`, `0x6e` = 110 | matches [CALC] |
| Handler | status `0xC28`, ACK by writing the same word to `0xC30` | `0x102bed12`: reads `0x24070c28`, writes the value to `0x24070c30`, puts it into the ring, wakes the task | matches [CALC, disassembly] |
| Mask | `0xC24`, level = status AND mask | `0xC24 ← 0x1ffeb0`, later `0x80` | matches [CALC] |
| Bitstream banks | `0x470`/`0x474`, spare `0x490`, sizes `0x494`/`0x49c` | `0x102ab374`: at port 0 writes the base to `0x490`/`0x498`, at port 1 — to `0x470`/`0x474` | partial: the model does not read `0x498` |
| NAL rings | `0x4B0`/`0x4B4`, sizes `0x4C4`/`0x4C8` | written from the context | matches |
| NAL record, 8 bytes | `{32-bit address, 24-bit length, byte 7 = type<<3 OR the top 3 bits of the length}` | parsing at `0x104d5636`: type = byte 7 >> 3, length += (byte 7 AND 7) << 24 | matches [CODE, E2a] |
| NAL count per frame | `0xEA4`, status bit 12 | reads both | matches |
| Stop | `0xC00 ← 0x2000` → bit 15, counter `0x4AC` | `0x104d60ba` writes `0x2000`; the task reads `0x4AC` | matches |
| Frame descriptor window | `0x438` = index, `0x43C` = address; even — Y, odd — UV | `0x102ab2fa` writes the same (strides `0x40`, `0x20`) | matches |

### 3.2. What was re-checked by the consolidated check [CALC]

- The original `expeed6_h264.c` (commit b0d6d4a): line 18 (IRQ 110), lines 71–72 (SPS hard-coded at
  120×68 macroblocks), 249 (bank 1 only from `0x474`), 300 (descriptor index), 338 (the packing of
  byte 7), 382 (status is returned only at a set frame period), 397 (all recording effects — also
  only at it). The Python port of the E2a stand matches the C file at these points.
- The Z50 driver from the decompilation (`firewere\firmware\auto\`) and WO disassembly: interrupt
  registration `0x6e`, handler `0x102bed12`, mask `0x1ffeb0`, enable `0x454 ← 1` / stop
  `0x454 ← 2`, event wait `nk_evf_wait_or(0xc1d4477c, 1)`, recording start `0x104d5f92`,
  frame `0x104d6062`, stop `0x104d60ba`, restart `0x104d5af8`.
- The E2a stand was re-run: the output matches `out\bench_run.txt` of the sub-investigation byte
  for byte.

### 3.3. Correction to the E2a report: "two endless loops" is a misreading

E2a declared mandatory the fix "set bit 4 in `0xC20` and bit 24 in `0xFC0`, otherwise an endless
loop". The decompilation shows both loops are built the other way around:

```
0x102bf7d0 (recording start):  0xC00 ← 0x400;  do { read 0xC20 } while (value << 27) < 0   → waits for bit 4 to CLEAR
0x104d5af8 (restart):          0xC00 ← 0x80;   do { read 0xFC0 } while (value << 24) < 0   → waits for bit 7 to CLEAR
```

Both wait for the "busy" bit to *go down*. A model that answers zero (which is what the passive
mode without the env variable answers, and so does a plain register file) passes these loops
immediately. The three "hangs" in `bench_run.txt` are false alarms of the stand's polling function
itself (it waited for the bit to be set). The second loop, moreover, checks bit 7, not 24.

The one real place where, without the fix, the task hangs: `FUN_102bf62c` puts the task to sleep
until a flag from the interrupt handler arrives. If the model does not raise the interrupt (and
without the env variable it is fully passive), the task sleeps forever.

### 3.4. Mandatory fixes when porting the model (final list)

1. **The model is always active**: status `0xC28` is readable, the frame timer and the interrupt
   work without env variables.
2. **Frame sizes from `0xE00`/`0xE04`** instead of the hard-coded 1920×1080; also reflect the size
   in macroblocks in `0xD08` — in the restart the firmware computes the frame size from it
   (`(low byte + 1) × (second byte + 1) × 384`), while the model returns 0.
3. **The base of the second bank from `0x498`** if `0x474` is empty. Without this, on a 4K run of
   the stand the tail of the frame overwrites the beginning of the bank (visible in
   `bench_run.txt`, run 2: "no start code").

Separately: the interrupt number. The firmware registers **110**, abaeyens has 110, and our hook in
`nikon-z50-display.c:395` raises **106**. Today this is dead code (`raise_irq` is always false);
when porting, replace it with 110.

### 3.5. What the model lacks and what remains unclear

- **There is no real encoding**: the reference frame (IDR) is a byte-for-byte copy of the frame
  (I_PCM, 3.1 MiB for 1080p, 18.7 MiB for 4K), the other frames are empty (skip). The file will be
  formally valid H.264, but the picture is static, and the frames are 6–40 times larger than real
  ones (the camera writes about 0.5 MiB per frame). The real encoder is to be taken from
  qemu-bench (§2).
- **The first-frame handshake is not understood**: at the end of the recording start the firmware
  writes `0x454 ← 2` (stop), and in the frame procedure it first waits for the event flag and only
  then writes `0x454 ← 1`. Who sets the flag for the first frame is not established. This is
  resolved on a stand with the real driver code (step 1 in §7), not by a hand-rewritten sequence as
  E2a did.
- Status bits 16/17, registers `0x4FC`, `0x4F0`, tables `0xA40…0xDDC` — the model stores but does
  not interpret them; whether this is enough for long recordings is unverified.
- The E2a stand is a Python translation of the model plus a register sequence rewritten by hand
  from the decompilation. The real driver code never ran on it, and the model was never run in QEMU.

---

## 4. How Sony and the "similar processor" are emulated

### 4.1. Sony (BIONZ X / XR)

There is no full-fledged Sony camera emulator. Three projects [CODE, E3; DOC, E4]:

| Project | Camera / chip | They reached | Encoder, recording |
|---|---|---|---|
| `bionz-x-research\qemu-a6400` | a6400, CXD90045 | the firmware boots up to the camera module; the live view is synthetic brightness through the real DMA; the display assembles the frame in the console | no; they get stuck at "step 26" |
| `Lincan19540_--_fx30-firmware-research` (= chocotan/a7c2-qemu) | A7C II, CXD90057 | a "warm" start from a snapshot, a 640×480 menu drawn natively | no; "capture_verified=false", not a single valid JPG/MP4 |
| `cokeenet_zve10-qemu` | ZV-E10, CXD90045 | the stock firmware boots up to the RTOS `liro`, 33 modules | no; neither display nor input |
| ma1co/qemu + OpenMemories-CI (web) | CXD4108/4115/4132/90014/90045 | menu and playback on the older CXD4108; JPEG decoding on the host (`bionz_jpeg.c`) | no |

ma1co's earliest chip is the 2007 "Prius", not a Milbeaut. What we take: techniques, not code —
"constant registers tuned to the specific expectations of the driver", "do not invent values:
unknown → stop and print the PC", the `bionz_jpeg.c` template "registers + read from guest RAM +
codec on the host + IRQ" (theirs is a JPEG decoder, we need an H.264 encoder — the mirror image).

### 4.2. The real "similar processor" — Milbeaut SC2000A

The Z50 = Socionext Milbeaut M-10V (EXPEED 6). The same SDK family [CODE, E3]:

- `m10v_mono` (GPL kernel of the Pentax K-3 III Mono + RTOS BSP): 60 `__jdspro_*.h` headers with
  register structures of the whole PRO pipeline (SEN, SRO×2, B2B×2, STAT, PAS), `im_pro.h` of
  13,263 lines; the H.264 driver "RIBERY" as a FIFO mailbox (3,732 lines), H.265 "WAVE"
  (Chips&Media), an MP4 muxer on the RTOS.
- `hypoxic_gopro-HERO7\rtos_tasks`: the task list of the live-camera pipeline — the same block
  names (SEN_IF, SRO, B2B, STAT, PAS, R2Y, CNR, H265SRCN). HERO7 Black = an SC2000A board.
- `m10v_multimedia_server\include\ipcu_stream.h`: the complete list of pipeline handles (size,
  frame rate, bitrate, GOP, 3DNR, EIS…).

Applicability boundary: **the base addresses of the Z50 are different** (Z50 peripherals in
`0x20xxxxxx`–`0x24xxxxxx`, on the SC2000A — `0x28xxxxxx`/`0x1B11xxxx`); there are no direct MMIO
addresses of the encoder in these headers. Kinship of the Z50 encoder with RIBERY is not proven.
This is material for a future ISP model "with pixels", not for the encoder.

### 4.3. Olympus, Canon and the rest

`flatpanda_om-emu` is the only "camera emulator with a full UI" (Olympus OM-1): the sensor and
recording are stubs. Canon qemu-eos is the most mature camera emulator, it has no codec. Fujifilm,
GoPro, Ricoh, Hasselblad, Sigma, Ambarella — no emulators [DOC, E4].

---

## 5. How recording works where it works

WonderLantern EXPEED 7 (ZR/Z9/Z8) is the only place where the emulator records a movie
[CODE, E2b]:

1. **Frame** — a static Bayer scene → a functional ISP → NV12/NV16 surfaces in guest RAM.
2. **Commands** — the native firmware configures the encoder via registers (INIT, CREATE,
   SET_PARAM, ENCODE).
3. **The model** reads YUV from guest RAM at the addresses taken from the registers.
4. **Encoding on the host** — x264/x265 in a separate thread; the native encoder microcode is not
   executed.
5. **Result** — the bitstream is written into guest RAM, a report into the work buffer, an IRQ is
   raised; the firmware reads the result with the QUERY command.
6. **File** — the muxer and the file system run as code of the firmware itself, onto a virtual
   card.

Their own caveat in the README: "original ISP/DSP/codec algorithms remain unimplemented". The same
at qemu-bench, but there the encoding is real and without external libraries: the model parses the
SPS/PPS of the guest driver itself and encodes the slices itself (verified in the file:
`h264_enc_parse_headers`, `h264_pic_slice_cabac/cavlc`, `hevc_enc_slice_data`, reads from guest
RAM, ring writes, IRQ).

For the Z50, steps 3–6 are the same; step 2 changes: instead of Wave5 — the `0x2407xxxx`
registers, whose protocol is provided by the abaeyens model (§3).

---

## 6. What is in neither any folder nor the web

1. The algorithms of the real EXPEED 6 and EXPEED 7 encoders (everyone has a host codec or a
   stub).
2. A vendor register description of EXPEED 6: it does not exist on the web, confirmed by a
   repeated search [DOC, E4]. The substitute — our decompilation (the 219 encoder accesses are
   described by E2a) plus the abaeyens model.
3. Nikon ISP coefficients for an accurate picture (gamma, noise reduction, etc.). In the
   repositories — Sony only (incompatible). Our tone-curve findings are from the Z50 firmware, not
   from the repositories.
4. A real sensor: its timings and RAW stream. Everywhere the scene is synthetic.
5. A Milbeaut encoder emulator in the SC2000 family (RIBERY is closed behind a library).
6. The error state in our QEMU: the cause was found neither in the repositories nor on the web.

---

## 7. Plan: how to bring the emulator to recording a movie

| Step | What | Result | Estimate |
|---|---|---|---|
| 0 | Remove the error state in QEMU (the firmware rejects REC and does not open the menu). Candidates — MCU replies (doc 15 §7.6), a check at `0x102f17d0` | REC is accepted, the menu opens | not estimated; diagnostics first |
| 1 | A Unicorn stand: the real Z50 driver code (start `0x104d5f92` → frames `0x104d6062` → handler `0x102bed12` → task `0x104d5356`) against the ported model | the questions of §3.5 resolved (first frame, `0x4FC`, bits 16/17) | 1 day |
| 2 | A port into our style: a new `nikon-z50-h264.h` (about 500 lines), a hook in `z50_v6_h264_access`, IRQ 110; the frame — from our resizer into the encoder planes | in QEMU the firmware writes a MOV to the virtual card; PyAV decodes it; the frame count = seconds × rate | 1–2 days (12–20 h + 4–8 h) [estimate by sub-investigation E2a] |
| 3 | Optional: the real encoder from qemu-bench instead of the frame copy | a moving picture, a realistic frame size, no bank overflow at 4K | 20–40 h [HYP, my estimate] |
| 4 | Optional: playback of what was recorded in the emulator (a sample `nikon-wave5-decode.h` at z8) | verification that "the camera plays its own file" | not estimated |

The rules are the same as always: new files instead of editing old ones, build QEMU in `.build`,
one QEMU instance, an emulator result is not proof for the camera.

**Decisions still open:**

1. Allow edits in `<workspace>\emulator\emulator\qemu\` (a new model file, a hook, the IRQ
   number) and a QEMU rebuild.
2. Download OpenIPC/qemu-bench into a separate `sources\` folder — it is needed only for step 3
   (GPL-2.0+, compatible with the QEMU license; the abaeyens model — GPL-2.0+). The rest of the E4
   list (ma1co/qemu selectively, chocotan/zve10-qemu, WonderLantern/zf-qemu, the K-3 III sources)
   — optional, not necessary for the task.
3. Accept that a "fully working emulator" will mean host-side encoding: the file is correct, the
   behaviour of the real encoder (bitrate, limits) — it is not.

---

## 8. Cross-check of the sub-investigation reports

| Discrepancy | Who | How resolved |
|---|---|---|
| "The EXPEED 6 encoder protocol is not publicly described anywhere; abaeyens was never checked against the Z50" | [E4](E4-WEB-REPORT.md) (conclusion, item 6), [E3](E3-SONY-MILBEAUT-REPORT.md) (conclusion) — they worked in parallel with [E2a](E2A-EXPEED6-REPORT.md) and had not seen its result | resolved by E2a and re-checked (§3): the abaeyens model implements the protocol of our encoder, the match with the Z50 driver is proven from code |
| "Two endless loops, bits in `0xC20` and `0xFC0` are needed" | [E2a](E2A-EXPEED6-REPORT.md), fix No. 2 | **refuted** by the consolidated check from the decompilation (§3.3): the loops wait for the bits to clear and end with zero |
| "abaeyens: shell yes, stream no" (E1) vs "the protocol matches" (E2a) | [E1](E1-INVENTORY.md), [E2a](E2A-EXPEED6-REPORT.md) | both are true: abaeyens has no stream in its machine (frames are read only on reference frames, P-frames are empty), and the protocol is ours |
| "RdWing: a VPU model at `0x16010000`" | [E4](E4-WEB-REPORT.md) vs [E2b](E2B-NIKON-QEMU-REPORT.md) | E2b from code: this model is not in RdWing's checkouts, it is from WonderLantern zr/z9; RdWing's contribution is the `nikon-wave5-decode.h` decoder in z8 |
| "The full pipeline is proven at zr-qemu" (E1) vs "not qualified" (E4) | [E1](E1-INVENTORY.md), [E4](E4-WEB-REPORT.md) | both are true: recording is confirmed by runs (2×30 s) on the ZR device configuration; "original codec algorithms not implemented" — stated by them themselves |
| "RIBERY is a related encoder of the Z50" | [E3](E3-SONY-MILBEAUT-REPORT.md) (as a hypothesis) | not proven; do not build the plan on it |

---

## 9. Files

- This report: `<workspace>\isledovania\2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md`.
- Sub-investigation reports: `2026-12-04-emu-sources\` — `e1-inventory\{INVENTORY-RU.md, inventory.csv, lists\}`,
  `e2a-expeed6\{REPORT-RU.md, tools\bench_z50.py, out\bench_run.txt, out\accessors_raw.json}`,
  [`e2b-nikon-qemu\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e2b-nikon-qemu/REPORT-RU.md), [`e3-sony-milbeaut\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e3-sony-milbeaut/REPORT-RU.md), [`e4-web\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/e4-web/REPORT-RU.md).
- Encoder model: `<workspace>\mv10\sources\abaeyens_qemu-expeed\qemu\expeed6_h264.c` (519 lines).
- Our encoder hook: `<workspace>\emulator\emulator\qemu\nikon-z50-v6-models.h:1371-1410`,
  IRQ — `nikon-z50-display.c:387-398`.
- Z50 driver: `<workspace>\firewere\firmware\auto\services\network\104d5*.c`,
  `...\lib\efiutils\102ab374_FUN_102ab374.c`, `102bf4c4…102bf91c`, handler `0x102bed12` (disassembly).
- Stand re-run: `<tmp>\z50-r3\work\coord\e2a-rerun\bench_rerun.txt`;
  qemu-bench check: `<tmp>\z50-r3\work\webcheck\`.

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
