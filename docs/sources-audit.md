# External sources audit (E1–E4), 2026-12-04

[Русская версия](sources-audit.ru.md)

← [Table of contents](../README.md)

The original research question: "surely the 247 downloaded folders contain
data to make the emulator fully work; if not — look at how Sony is emulated
with a similar processor". Full report:
[sources-audit/EMULATOR-SOURCES-ITOGI.md](sources-audit/EMULATOR-SOURCES-ITOGI.md);
the sub-investigation reports — [sources-audit/](sources-audit) (E1–E4).
Summary below.

Legend of the source tags used in the audit reports: `[CODE]` — read in the
code/files of an external repository; `[DOC]` — written in the external
source's description; `[CODE,UNI]` — code + stand execution; `[DOC+UNI]` —
description + stand execution; `[CALC]` — conclusion/calculation; `[UNI]`,
`[HYP]` — series-wide tags (the legend — in [README.md](../README.md)).

## The direct answer

1. **A ready sensor → ISP → encoder → MOV path for EXPEED 6 exists nowhere** —
   neither in the 247 folders nor on the web.
2. But **building blocks exist**, and the key one is the register protocol of
   the H.264 encoder of our chip generation: the `expeed6_h264.c` model from
   `abaeyens/qemu-expeed` (Z6II, same EXPEED 6) — **matches the Z50 driver**
   on 11 mechanisms (the `0x24070000` window, IRQ 110, status/ACK `0xC28/0xC30`,
   mask `0xC24`, bitstream banks, NAL rings, the NAL write format, frame
   descriptors). Checked by decompilation + disassembly + a re-run stand.
3. The emulator can be brought to "press REC → a decodable MOV appears on the
   card" following the WonderLantern EXPEED 7 architecture: the firmware writes
   the file itself, encoding happens on the host. Real encoder bitrate and
   limits will not be reproduced.
4. **Sony does not help**: BIONZ has different addresses/protocol; none of the
   three Sony emulators reached the encoder. The "similar processor" is the
   Milbeaut/SC2000 family (GoPro HERO7, Pentax K-3 III Mono): ISP register
   headers exist, no emulator.
5. **The main blocker is not data**: the firmware in QEMU sits in an error
   state ("Err"), rejects recording and does not open menus. Until that is
   cleared, the encoder model cannot be tested.

## What exists per pipeline stage

| Stage | Best source | What we take |
|---|---|---|
| Sensor capture | WonderLantern z30-qemu (EXPEED 6): TG pulses, 4-channel handshake, MCU over SPI | a timing reference (most of it already done here) |
| ISP | z30-qemu: `nikon-z30-isp*.h` — "descriptor → NV12 → IRQ 99/102" | the transaction; the model itself already exists here |
| Encoder: register protocol | **abaeyens/qemu-expeed: `expeed6_h264.c`** | the ready protocol, matches the Z50 |
| Encoder: real encoding | OpenIPC/qemu-bench (not downloaded): `hantro-h264.c` et al. | a real H.264 encoder without external libraries, GPL-2.0+ |
| Encoder → file (architecture) | WonderLantern zr/z9/z8-qemu (EXPEED 7): `nikon-z9-wave5.h` | the scheme "frame from guest RAM → host codec → bitstream to guest RAM → IRQ → the firmware writes the file" |
| MOV | the firmware's own code + `waiw18_video-to-camera-mov` | result validation |

Full movie recording works only at WonderLantern on EXPEED 7; on EXPEED 6
(z30, z5, z62, z7ii, D780, D850, abaeyens) nobody has recording.

## Mandatory changes when porting the abaeyens model

1. The model is always active (no env variables): status `0xC28`, frame timer,
   interrupt.
2. Frame size from `0xE00/0xE04` instead of hard-coded 1920×1080; reflect the
   size in macroblocks in `0xD08`.
3. The second bank base from `0x498` if `0x474` is empty (otherwise at 4K the
   frame tail overwrites the bank start).
4. IRQ **110** (the firmware and abaeyens register 110; our hook currently
   raises 106 — dead code).

A correction to the E2a report: the "two eternal loops" were a misreading;
both wait for bits to be **cleared** and pass immediately with zero. The real
hang point is a single one: the task sleeps until the flag from the interrupt
handler (if the IRQ is not raised).

## What exists nowhere (neither in folders nor on the web)

1. The real EXPEED 6/7 encoder algorithms.
2. A vendor register description of EXPEED 6 (the replacement is our
   decompilation, 219 encoder accesses).
3. Nikon ISP coefficients (the tone-table findings come from the Z50 firmware).
4. A real sensor (timings, RAW stream) — synthetic everywhere.
5. A Milbeaut SC2000 encoder emulator (RIBERY is closed-source).
6. The cause of the error state in our QEMU.

## Full audit files

- [sources-audit/EMULATOR-SOURCES-ITOGI.md](sources-audit/EMULATOR-SOURCES-ITOGI.md) — the final report (the classes `[CODE]`/`[DOC]`/`[UNI]`/`[HYP]`/`[CALC]`).
- [sources-audit/E1-INVENTORY.md](sources-audit/E1-INVENTORY.md), [sources-audit/E1-inventory.csv](sources-audit/E1-inventory.csv) — the census of 247 folders (36 emulators).
- [sources-audit/E2A-EXPEED6-REPORT.md](sources-audit/E2A-EXPEED6-REPORT.md) — abaeyens vs the Z50 driver (219 accesses).
- [sources-audit/E2B-NIKON-QEMU-REPORT.md](sources-audit/E2B-NIKON-QEMU-REPORT.md) — the Nikon-QEMU family.
- [sources-audit/E3-SONY-MILBEAUT-REPORT.md](sources-audit/E3-SONY-MILBEAUT-REPORT.md) — Sony and Milbeaut.
- [sources-audit/E4-WEB-REPORT.md](sources-audit/E4-WEB-REPORT.md) — the web search (primary sources).

The report discrepancies of the sub-investigations were reconciled in a
consolidated check — the table is in the final report, §8.
