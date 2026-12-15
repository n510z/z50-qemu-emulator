# E2a. abaeyens_qemu-expeed vs the Z50: the H.264 encoder model (report)

[Русская версия](E2A-EXPEED6-REPORT.ru.md)

> Archival document. Original: C:\tmp\z50-r3\work\e2a-expeed6\REPORT-RU.md, 2026-12-04.

Date: 2026-12-04. Sub-investigation E2a. Local working copy: `<tmp>\z50-r3\work\e2a-expeed6\`
(the repository was copied in full from `<workspace>\mv10\sources\abaeyens_qemu-expeed`,
130 files, the last commit b0d6d4a of 2026-12-01 [CODE: git log]).
The decompilation of the Z50 C2.60: local copies `<tmp>\z50-r3\work\z50-fw-decomp\`
(the modules `lib/efiutils` 1243 files, `services/movie` 1448, `services/network` 867).
A disassembler of the stock image `z50-eg-stock.bin` (base 0x10020000) via capstone — for the
IRQ handler and the NAL parsing, which are absent from the Ghidra export.
Classes: [CODE] — code/a file was read (path:lines), [UNI] — executed on the host,
[DOC] — written in a description, [HYP] — hypothesis, [CAM] — confirmed on hardware
(our documents, e.g. doc 09); [CODE,UNI]/[CODE+UNI] — the code was read and checked by a
run on the stand.

## 1. Repository architecture

A QEMU emulator of the Nikon Z6II (two EXPEED 6, firmware 1.70). Per the README [DOC:
[README.md](../../README.md):17-20, 42-64]: live view, menus, playback, still shots (silent shutter), video
recording "partial, a file with empty frames". The QEMU base is 9.1.0 [CODE:
qemu/apply_and_build.sh:3]; our emulator is 10.2.4
[DOC: <workspace>\emulator\README-AI.md:18, [AGENTS.md](../../AGENTS.md):1087]. Build: the model files are copied
into `hw/arm/` of a clean QEMU tree + 13 patches (GIC/icount/nvme/…) [CODE: apply_and_build.sh:34-58].

The `z6ii` machine [CODE: qemu/z6ii.c]:
- two EXPEED 6 clusters (a master + a slave, `z6ii_build_slave`), 2 Cortex-A7 each with EL3
  (`NUM_CPU 2`, `expeed6.h:44`; cpu `cortex-a7`, `z6ii.c:284`);
- GIC-400, 256 IRQs (`NUM_IRQ 256`, `expeed6.h:41`), PERIPHBASE 0x04300000 (`expeed6.h:38`),
  CNTFRQ 48 MHz (`expeed6.h:42`);
- boot: the whole flash image is written at IMAGE_BASE 0x10000000 (64 MiB) and aliased at 0x0
  as the core reset address (`z6ii.h:20-21`, `z6ii.c:95-106, 225-229`); RAM 0x80100000, ~2 GiB
  (`z6ii.h:23-24`); the DualEngine ring 0xc7ef0000 (`z6ii.h:25-26`);
- a "stop-fuse": all unmodelled peripheral windows are closed by an `allones` region (a read
  returns all ones/zeros alternately, so that the firmware does not hang waiting)
  [CODE: expeed6.c:109-142]; the DMA of the models is protected by a guard of the RTOS memory
  0xc1800000-0xc6100000 [CODE: expeed6.c:42-72];
- every block is a separate file `expeed6_<block>.c`, the installation — `expeed6_install_soc`
  [CODE: expeed6.c:448-524]. The encoder is installed in both clusters, but only the master
  "encodes" (the `master` flag, `expeed6_h264.c:502-519`).

Blocks and addresses [CODE: #define _BASE across the files]:
| Block | Address | GIC/SPI | File (lines) |
|---|---|---|---|
| SIF/sensor interface+FE | 0x20060000 (+FE 0x8000) | 54/55/60 | expeed6_sif.c (806) |
| IIP | 0x20100000 | 102 (SPI 70) | expeed6_iip.c (362) + iip_model.c (880) |
| LLI/DualEngine | 0x20130000 | 95 | expeed6_lli.c (386) |
| GEVG (vector graphics) | 0x20180000 | 129-131 | expeed6_gevg.c (224) + gevg_model.c (914) |
| HDMI | 0x2016c000 | — | expeed6_hdmi.c (81) |
| DAFI/MVD/SFLT/RAW | 0x20202000/20201000/20203000/20204000 | 123/116/124/121 | expeed6_dafi.c (134) etc. |
| MIPU (a RAW→YUV developer) | 0x20380000 + 0x203c0000 | 99/100 | expeed6_mipu.c (630) + mipu_model.c (468) |
| IPU mailbox / engine | 0x24020000 | 101 | expeed6_ipu.c (236) |
| B IPCU core | 0x24061000 | — | expeed6_dsp.c (217) |
| **H.264 encoder** | **0x24070000**, size 0x1000 | **110** | **expeed6_h264.c (519)** |
| JPEG | 0x24072000 | 105 | expeed6_jpeg.c (248) + jpeg_model.c (227) |
| PCIe/XQD | 0x2a800000… | — | expeed6_pcie.c (392) |
| SD_0 | 0x2a100000 | 230 | expeed6_sd.c (136) |
| CRG/events | 0x04281000/04287000 | 250 | expeed6_crg.c (223) |
| display | DISP (SPI 78-81) | 78+ | expeed6_disp.c (294) |

In total, `qemu/` has 52 C/header files, 15,370 lines [CODE: wc -l].

The sensor chain: `sensor_model` (a synthetic IMX410-like Bayer, `sensor_model.c`) →
SIF/FE (`fe_model`) → MIPU (a "crude raw-to-YUV developer", `mipu_model`) → IIP (a graph of
units driven by registers, resize/warp, `iip_model`) → display/encoder. The IIP output is
tracked, and if a buffer lands in the list of the encoder's input planes
(`expeed6_h264_is_input_plane`, `expeed6.h:71`, `expeed6_iip.c:124`), the frame is counted as a
frame for recording.

## 2. The full protocol of the expeed6_h264.c model (519 lines, GPL-2.0+)

### 2.1 The register file
A flat array `reg[0x400]` (4 KiB, all 32-bit words, little-endian, 1-4 byte access).
Read: `reg[off/4]`; the exception — 0xC28 (the status) returns `s->status`, **but only if the
frame timer `frame_ns` is set** (the env `EXPEED_H264=fe` or a number, or `EXPEED_H264`
enabled) — `expeed6_h264.c:378-386, 507-514`. Without the env the status reads as 0 [CODE].

The offsets the model actually uses:
| Offset | Meaning | Read/write | Lines |
|---|---|---|---|
| 0x080 | the SYNC status bit (0x80) — set on every tick | internal | 24, 362 |
| 0x438/0x43C | the plane descriptor window: 0x438 = the index, a write of 0x43C puts the address into `in_addr[0x438 & 0x3f]` | w/r | 394-396 |
| 0x440 | start: with bit 0 — a reset of the counters (frames=0, bank/ring off=0) and a re-arm of the timer; values without bit 0 are just stored | w | 411-417 |
| 0x454 | enable: 1 = start the periodic frame timer, 2 = stop | w | 406-410 |
| 0x470/0x474 | the base of bitstream bank 0/1 (an empty 0x470 is substituted by 0x490) | r (by the model) | 249 |
| 0x478/0x47C, 0x498 | not used by the model (stored as a register file) | — | — |
| 0x490 | the spare base of bank 0 | r | 249 |
| 0x494/0x49C | the size of bank 0/1 | r | 250 |
| 0x4A4 | the completion bank flag (bit 5 selects the bank) — the model does not write it | r | — |
| 0x4AC | the bytes in the current bank at the moment the recording ended (at `ending`) | set by the model | 364 |
| 0x4B0/0x4B4 | the base of the NAL record ring 0/1 | r | 251 |
| 0x4C4/0x4C8 | the size of ring 0/1 | r | 251-252 |
| 0xC00 | command: only 0x2000 = "finish" (a oneshot tick: 0x4AC ← bank_off, status |= 0x8000); other values are stored | w | 418-422 |
| 0xC24 | the interrupt mask: the IRQ is active when `(status & mask) != 0`; an empty mask = "all" | w/r | 63-67, 404-405 |
| 0xC28 | the status (see the bits below) | r | 378-386 |
| 0xC30 | ACK: `status &= ~value` | w | 401-403 |
| 0xE10 | GOP = value & 0xFFF (0 → 30) | r | 253 |
| 0xEA4 | the NAL count of the last frame | set by the model | 346 |
| 0xE00/0xE04/0xC80 | the sizes — **not used by the model** (the SPS is hard-coded) | — | 71-72 |
| 0x4F0, 0x4FC | 0x4F0 — just a register file; 0x4FC: a write with bit 12 additionally sets bit 15 in 0x4FC itself | w | 398-400 |

### 2.2 The status bits (0xC28)
| Bit | When | Lines |
|---|---|---|
| 7 (0x80) | SYNC — every timer tick | 362 |
| 12 (0x1000) | a frame is recorded (the NALs are laid out into the ring) | 347 |
| 16 (0x10000) / 17 (0x20000) | the ring-drain flags (alternately, every 3rd frame) | 348-350 |
| 15 (0x8000) | the recording is finished (after the command 0xC00=0x2000), 0x4AC is valid | 364-366 |

### 2.3 The state machine
The timer `QEMU_CLOCK_VIRTUAL`. Start: 0x454=1 → a periodic tick every `frame_ns`
(33.367 ms at `EXPEED_H264=fe`, i.e. synchronised with the FE frame rate via
`expeed6_fe_frame_ns`); 0x440 with bit 0 → the same + a reset of the counters; 0xC00=0x2000 →
a single tick writing 0x4AC and status 15 [CODE: 359-376]. Tick: status |= 0x80; if
`ending` — the finale; if `encode` (the env `EXPEED_H264_ENCODE`) — `encode_frame` [CODE: 359-376].

### 2.4 How the frame is taken (the input)
On IDR frames (every GOP-th frame) the model reads two planes from the guest RAM:
Y 1920×1080 and chroma 1920×540 (NV12, stride 1920) at the addresses from
`in_addr[idx]`/`in_addr[idx+1]`, where `idx = ((frames/3)&1)*0x20 + 4*(frames%3)`
[CODE: 300-309]. The indexing is designed for loading descriptors through the 0x438/0x43C
window: the even slot is Y, the odd one is UV, three buffers (a step of 4), the band 0x20 is
the second set. If the addresses are 0 — grey 0x80 [CODE: 304-309].
P-frames do not read the planes at all (fully skip) [CODE: 209-211].

### 2.5 How the bitstream is laid down
Every frame = an access unit: **AUD (0x09F0) + [on IDR: SPS + PPS] + a slice** [CODE: 282-318].
- SPS: High profile 4.0, 1920×1080 (120×68 MB, cropped to 1080), pic_order_cnt_lsb 8 bits, 1 ref,
  CAVLC [CODE: 140-167]. The sizes are hard-coded [CODE: 71-72].
- The IDR slice: all MBs are of the I_PCM type (mb_type 25), the samples are copied from the
  planes line by line [CODE: 213-232]. One IDR ≈ 8160×384 ≈ 3.13 MiB.
- The P slice: one mb_skip_run for the whole frame — an "empty" frame [CODE: 208-211]. Hence the
  "file with empty frames" in the README [DOC: [README.md](../../README.md):56].
- Writing: the AU buffer is written into the bank `0x470` (or `0x490`)/`0x474` with the tail
  carried over into the other bank (double buffering), then for every NAL — an 8-byte record
  into the ring `0x4B0`/`0x4B4`: `{addr32; len[23:0]; byte7 = type<<3 | (len>>24)&7}`, the rings
  switch on overflow [CODE: 319-345]. The writing goes through `address_space_write` with the
  RTOS-memory guard [CODE: 235-240, expeed6.c:54-72].

### 2.6 The interrupt
GIC 110 (SPI), level = `(status & (the 0xC24 mask or all)) != 0` [CODE: 18, 63-67, 517].
The reset — only the ACK (0xC30) or clearing the bits with the mask.

## 3. The other models of the pipeline (briefly, all "no QEMU in here" — pure logic)
- `sensor_model` (98 lines): a synthetic Bayer, exposure/gain [CODE: sensor_model.h].
- `fe_model` + `fe_regs.h`: the frontend — gain, DPCM, binning; a RAW output [CODE].
- `mipu_model` (468 lines): a RAW→YUV "crude developer", MIPU 0x20380000 [CODE].
- `iip_model` (880 lines): a graph of IIP units driven by command lists, resize/warp; the
  output — buffers whose addresses are checked for belonging to the encoder
  [CODE: iip_model.c:100-150].
- `jpeg_model`/`nef_model`: JPEG via libjpeg-turbo (the bitstream is not byte-for-byte what the
  camera produces), a NEF compressor [DOC: the file headers].
- `disp`: a display register file + frame interrupt + scanout [CODE].
The encoder needs from them only the fact that YUV buffers have appeared in RAM; IIP reports
the addresses.

## 4. The Z50 side: the complete list of accesses to 0x24070000 (stock C 2.60)

The access — only through two wrappers: the read `FUN_102bed0a`/thunk `0x102BF616`
(`*(param+0x24070000)`, 11+8 calls) and the write `FUN_102BF612` (38 calls)
[CODE: lib/efiutils/102bed0a_*.c, 102bf612_*.c]. The interrupt: `int_register_helper(0x6e,
&LAB_102bed12)` + `FUN_1003594c(0x6e, -1)` in `FUN_102bed3c` [CODE: 102bed3c_*.c:24-27] —
IRQ **0x6E = 110** [HYP: the match of the number 0x6e to GIC SPI 110 — as at the Z6II; there is
no direct vector map in the code; no different interrupt map was found for the Z50].

The handler 0x102BED12 (absent from the Ghidra export; recovered by disassembling the stock
image, capstone)
[CODE: z50-eg-stock.bin 0x102bed12, literals 0x102bee14=0xc1d44808, 0x102bee2c=0x24070c28]:
`status = *(0x24070C28)` → `*(0x24070C30) = status` (the ACK with the same word) →
`*(0xC1D44808) = status`, a ring of 32 words at 0xC1D44800[index] with the index at
0xC1D44888 → wakes the task (the event of group 0xC1D44748, bit 1). Matches doc 09 §6.1
[DOC + CODE].

### 4.1 All the places (function → offset, type, value/condition)
Initialisation:
- 104D5CEA (registers the handler of task 0x104D5BB9 and): a read of 0x4F0; 0xC00 ← 0x800;
  0x4F0 ← (r & 0x7), (r & 0xD), (r & 0xE), (r & 0xB) — a reset of bits 3,1,0,2 [CODE: 104d5cea].
- 102BF526: 0x4FC ← 0 [CODE: 102bf526].
- 102BF51C: 0xC24 ← 0x1FFEB0 (the IRQ mask: bits 4,5,7,9-20) [CODE: 102bf51c].
- 104D5D4E/104D5D6C: the same 4 bits of 0x4F0 set/reset [CODE].
- 102BF4E8: 0x454 ← 1; 102BF4C4: 0x454 ← 2 [CODE].
- 102BF91C: 0xBD0←0x46 'F', 0xBD4←0x45 'E', 0xBD8←0x4C 'L', 0xBDC←0x53 'S', 0xBE0←0x54 'T'
  [CODE: 102bf91c; the meaning is unknown].

Parameters (the serialiser 102AAC10, ~89 records, called from 102AB3D6 every frame)
[CODE: 102aac10]:
- 0xE00 ← W | (flag<<15); 0xE04 ← H | (flag<<13); 0xE0C ← the frame-rate code; 0xE10 ← GOP |
  (flag<<12); 0xE14/E18/E1C/E20; 0xE30 ← the profile/level (a packing of 8 fields); 0xE34;
  0xE38-E44 (the crops); 0xE48-E58; 0xE5C-E98; 0xEA0 (or 0x4A0) ← flags; 0xEA8-0xEE8;
  0xEF0←0, 0xEF4←0, 0xEF8←5, 0xEFC←200; 0xD40←0, 0xD44-D84; 0xB78←0; 0xA80-A8C; 0xDC8-DCC;
  0xDEC/0xDF0; 0xC80 ← (X/Y)<<1? (the MB count), 0xC84 ← X&0xFFFF, 0xC88 ← (X&0x3FFFFF)>>16
  [CODE: lines 17-88].

Frame (102AB3D6 ctx,port,flag → from 102AB4C0 the first / 102AB4DE the next) [CODE: 102ab3d6]:
- 0x404/0x408 ← the reference frame base Y/UV from ctx[2];
- 0x480 ← the descriptor stride (16 bits at +0x50) | (flag<<29) | (stride2<<14) | 0x40000000;
- 102AB374(flag,0,ctx[7..8],port) and (flag,1,ctx[9..10],port): the bank base → 0x490/0x498
  (flag=0), 0x470/0x474 (flag=1, port=1) or 0x478/0x47C (flag=1, port=0); after writing the
  base — **a poll of the same register until bit 0 clears**; then the size → 0x494/0x49C
  [CODE: 102ab374:24-47];
- 0x4A4 ← 0; 0x4B0/0x4C4 ← ctx[0xD]/ctx[0xB]; 0x4B4/0x4C8 ← ctx[0x10]/ctx[0xE] (the rings);
- the descriptor windows 102AB2FA: for the two sets ctx[3+i], ctx[5+i] and three buffers:
  0x438 ← (port==0 ? 0x40 : 0) | (set==1 ? 0x20 : 0) | (i!=0 ? 2 : 0) | 4*j,
  0x43C ← desc[j][Y]; 0x438 ← the same +1, 0x43C ← desc[j][UV] [CODE: 102ab2fa:15-42].
- the first frame 102AB4C0: 0x440 ← (the buffer count)<<12 (bit 0 = 0) [CODE: 102ab4c0:19-21].
- a session restart (a parameter change, state 3): 104D6152 → 102AA77A:
  0x440 ← (bytes<<24|bytes<<16|count<<12|port<<8|bits<<2|bit<<1) + 1 — **bit 0 = 1**;
  then 102AB4DE (a frame) and 0xC00 ← 0x8000 [CODE: 104d6152:33-37, 102aa77a:16-19];
  the same in 104D61CE/104D629C (a GOP/quality change) [CODE].

An ordinary frame during recording (104D6062, called from 102933DE on every tick)
[CODE: 104d6062]:
- 0xC00 ← 0x1000; 0x464 ← (mode==2 ? 1 : 0) | 0x10; 0xC00 ← 0x8000; 0x454 ← 1 (102BF50E)
  and an event wait (evf 0xC1D4477C bit 1, `nk_evf_wait_or`) [CODE: 102bf50e, 102bf62c].

Recording start (10293A8C → 104D5F92) [CODE: 104d5f92:25-45]:
- 102BF7D0: 0x4B8 ← param[0x22]; 0xC00 ← 0x400; **a poll of 0xC20 until bit 4 is set**
  (an endless do-while); then 16 words into 0xA40-0xA7C, 16 words into 0xC40-0xC7C, 0xCE0, 0xDDC
  [CODE: 102bf7d0:16-58];
- 0xC00 ← 0x1000; 0x464 ← …; 102AB4C0 (the banks+0x440); 102BF91C ('FELST'); 102BF4C4 (0x454=2).

Stop (102937E6, event bit 1 → 104D60BA): 0xC00 ← **0x2000**; 0x464 ← … [CODE: 104d60ba:15-22].
The final frame at a restart 104D5F3E: 0xC00 ← 0x1000, 0x464, 0xC00 ← 0x4000 [CODE].
A restart after an SPS change (104D5AF8, from 104D5BB8): 0xC00 ← **0x80**; **a poll of 0xFC0
until bit 24**; a read of 0xD08 (the size in MBs: (0xD08&0xFF)+1 × ((0xD08>>8&0xFF)+1)), 0x4D4;
computing the frame size `MB × 0x300 / 2`; 0xC00 ← 0x1000 [CODE: 104d5af8:24-53].

The status processing by the task (104D5356 type 2 / 104D5842 type 1, the dispatcher 104D636E)
[CODE]:
- a read of 0x4FC + a write back (status bit 14), 0xEA4 (bit 12: the NAL count), 0x4AC and 0x4A4
  (bit 15: the stream byte and the bank selection by bit 5), 0xFC0/0xD08/0x4D4 (bits 11/13);
- the NAL list (104D5356:134-183): N of the 0xEA4 records of 8 bytes each from the two rings;
  the disassembly of 0x104D5636-0x104D567C (stock, capstone): `addr = word(rec+0) | rec[3]<<24`;
  `len = word24(rec+4) | (rec[7]&7)<<24`; `type = rec[7]>>3` (5 bits); the result — a table of
  12-byte records {address, type, length} at ctx+0x44, the flag ctx+0x34=1 → the callback of
  the context (the movie layer). **The byte7 packing: the type in bits 7:3, the high bits of
  the length in bits 2:0 — exactly as in the model.**
- ACK: 0xC30 ← the status value (104D5356:192, 104D5842:124, 104D5BB8) [CODE].
- 104D5BB8 (the IRQ event dispatcher): 0xC30 ← param; 0xC24 ← 0x80 (a re-enable) [CODE].
- 104D5FFC (an alternative start path): 0x440 ← 0x7F000000, 0xC00 ← 0x1000, 0xC24 ← 0x1FFEB0,
  0x464 [CODE: 104d5ffc:15-24].

The movie layer (what it does with the output): the context callback
`DAT_c180a7ec = 0x10293553` → `FUN_10293552` [CODE: 102935dc:85, 10293552:15-46]: event type 4
— **a copy of 0xC4 bytes** (the frame metadata with the NAL table) into the ring 0xC1D77510
(180 records of 0xC4 each) — as in doc 09 §6.1 [DOC]; the types 2/3 — the start/stop events.
Then the NAL records (address/length/type) go to the MOV writer: on the camera (ENCTEST) the
SPS sizes land in the file, while the track header takes the size of the mode — files with an
SPS/track mismatch decode without errors [CAM: doc 09 §6.6].
No filtering by NAL types was found in the parsed functions (I do not guarantee exhaustiveness).

## 5. The compatibility matrix "abaeyens ↔ the Z50 driver"

| Register/mechanism | abaeyens (expeed6_h264.c) | the Z50 driver (decompilation) | Verdict |
|---|---|---|---|
| Base/size of the window | 0x24070000, 0x1000 | 0x24070000 | matches [CODE] |
| IRQ | GIC 110, the level by (status&0xC24) | int 0x6E=110, mask 0x1FFEB0 / 0x80 | matches [CODE] (the SPI number — [HYP]) |
| Status 0xC28 | s.status, **but only when the env is set** | read by the IRQ handler | matches, except the gating [CODE] — fix No. 1 |
| ACK 0xC30 | status &= ~val | writes the status word | matches [CODE,UNI] |
| Mask 0xC24 | en ? en : ~0 | 0x1FFEB0, 0x80 | matches (bits 12/15/16/17/7 are enabled) [CODE] |
| Bit 7 SYNC | every tick | processed by the task | matches [CODE,UNI] |
| Bit 12 "frame" | set after the NAL write | parses 0xEA4+rings | matches [CODE,UNI] |
| Bit 15 "end" | 0xC00=0x2000 → 0x4AC, 0x8000 | 0xC00=0x2000 → reads 0x4AC/0x4A4 | matches [CODE,UNI] |
| Bits 16/17 | the ring flags every 3rd frame | the branches of 104D5356 | matches in meaning [CODE] |
| Command 0xC00=0x2000 | ending | stop | matches [CODE,UNI] |
| 0xC00=0x1000/0x8000/0x4000/0x80/0x800/0x400 | only stores | the commands of the states; 0x400 requires **0xC20 bit 4**, 0x80 requires **0xFC0 bit 24** | **divergence: two endless loops** — fix No. 2 [CODE,UNI] |
| 0x454=1 | starts the frame timer | "enable" + an event wait | compatible by accident: at the Z50 the frames come from the model timer [CODE,UNI] |
| 0x454=2 | stops the timer | written at the end of the start | harmless [CODE] |
| Start 0x440 bit 0 | reset+tick | only the restart path 102AA77A (+1) | matches; the GOP reset at a restart — correct semantics [CODE,UNI] |
| 0x440 = N<<12 | ignores it (bit 0 = 0) | the first frame 102AB4C0 | harmless: the start does 0x454=1 [CODE,UNI] |
| Banks 0x470/0x474 (+0x490 fallback), sizes 0x494/0x49C | uses | writes 0x470/0x474 (flag=1), 0x490/0x498 (flag=0) | almost matches: **no fallback 0x478/0x47C/0x498** — fix No. 5 (minor) [CODE] |
| Rings 0x4B0/0x4B4, sizes 0x4C4/0x4C8 | uses | writes from ctx[0xB/0xD/0xE/0x10] (0x4000 each) | matches [CODE,UNI] |
| NAL record: 8 bytes {addr32, len24, byte7=type<<3|len>>24} | yes | yes: type=rec[7]>>3, len+= (rec[7]&7)<<24 | **matches** [CODE: the disassembly of 104D5636, UNI] |
| 0xEA4 = the NAL count | yes | reads | matches [CODE,UNI] |
| The plane window 0x438/0x43C, the slots 4j/4j+1, the band 0x20 | yes | yes (102AB2FA: the 0x40-port is masked in the model by & 0x3F) | matches [CODE] (the timings — [HYP]) |
| The input frame | reads the planes only on IDR; P — empty | updates 0x404/0x408 and the windows every frame | compatible, but the content is a "repeat of the frame" (see §8.e) |
| SPS/PPS | 1920×1080 High@4.0 hard-coded | 0xE00 = 0x8000|W, 0xE04 = H, 0xC80 = MB | **divergence: the sizes are ignored** — fix No. 3 [CODE] |
| GOP | 0xE10 & 0xFFF | 0xE10 ← GOP|flag<<12 | matches [CODE] |
| 0xE30/E34 the profile/level | does not read | writes | harmless |
| 0x4F0 bits 0-3 | a register file (stores) | an RMW reset/set | matches [CODE,UNI] |
| 0x4FC | a write with bit 12 → set bit 15 | an RMW (status bit 14), zeroing | approximate [CODE] |
| 0xC20, 0xFC0, 0xD08, 0x4D4, the 0xC20 polling | a register file (0) | polls/reads | **divergence** — fix No. 2 [CODE,UNI] |
| 0x404/0x408, 0x480, 0x4A4, 0x4B8, the tables 0xA40…0xDDC, 'FELST' 0xBD0-0xBE0 | a register file | writes | harmless [CODE] |
| The initialisation order | env variables, timer | see §4.1 | compatible with the fixes 1-2 [UNI] |

## 6. The host stand protocol [UNI]

The C compiler did not work on the host: `gcc` (MSYS2 16.2.0) silently falls over at the
cc1.exe stage ("Cannot create temporary file … Invalid argument" with TMPDIR, then a silent
exit 1 even for `int main(){return 42;}`) — the execution environment blocks spawning compiler
processes. Therefore a Python port was made: `tools/bench_z50.py` — a 1:1 port of
`expeed6_h264.c` (the registers, the bits, the write order, the bit writer, SPS/PPS/slice, the
NAL record), `tools/h264_port.c` — the same port in C (left in the folder as a verified
extract; not built). The differences of the port from the original: the timer replaced by an
explicit `tick()`, `address_space_*` → flat memory, the RTOS guard kept; the flags
`expose_status` (the original: the env gating) and `use_cfg_dims` (the original: the hard-coded
1080p) enable the testable fixes.

The run (out/bench_run.txt): the driver sequence — init 104D5CEA → start 104D5F92 →
3×(frame 104D6062 + a tick + the IRQ 102BED12/the task 104D5356) → stop 104D60BA.
Results:
1. 1080p (as in the model): status 0x1080, NAL=4 {AUD 6, SPS 16, PPS 8, IDR 4,716,488 B},
   byte7 decodes correctly (0x48/0x38/0x40/0x28 → the types 9/7/8/5), the start codes are in
   place; P-frames of 12 B each (AUD+skip); stop: 0x4AC = 4,716,554, 0x4A4 = 0. The protocol
   matches.
2. 4K with the size fix: the same NALs, IDR 18,727,208 B (I_PCM), byte7 = 0x29 —
   the high bits of the length are encoded correctly. The IDR did not fit into the 8 MiB bank —
   the model carries the tail into bank 1, and when both overflow it starts on top (the
   overwrite is a consequence of the synthetic I_PCM, not of the protocol).
3. Hangs: 0xC20 = 0 (waiting for bit 4 after 0xC00=0x400) — an endless loop at the recording
   start; 0xFC0 = 0 (waiting for bit 24 after 0xC00=0x80) — an endless loop at the restart;
   0xC28 = 0 without the env — the interrupt/the task do not work. All three are mandatory fixes.
4. The 0x440|1 path (102AA77A): the model resets frames/bank/ring — the GOP will start anew,
   the "session restart" semantics matches.

## 7. Conclusion and plan

### 7.a. Can the model be taken
Yes, with fixes. The register protocol, the banks/rings, the NAL record format, the status,
IRQ 110 and the ACK — match the Z50 driver [CODE+UNI]. The main fixes (in descending order of
importance):
1. **The status 0xC28 is returned always** (remove the `frame_ns` condition), and the frame
   generation is enabled without the env (`encode = true`, a period of 33.367 ms or from the FE).
2. **0xC20 bit 4 (0x10)** — set after writing 0xC00=0x400 (otherwise an endless loop at the
   start); **0xFC0 bit 24 (0x01000000)** — after 0xC00=0x80 (otherwise an endless loop at the
   restart).
3. **The sizes from 0xE00/0xE04** (W = val&0x7FFF, H = val&0x1FFF) and 0xC80 instead of the
   hard-coded 120×68 MB; generate the SPS/slice from them.
4. Do NOT change the byte7 bit packing and the ring structure — they already match.
5. The bank fallback: 0x474 empty → 0x498 (as the model already does for 0x470→0x490);
   0x478/0x47C need not be supported (the Z50 does not walk with them — the flag=1&port=0 path
   never occurs).
6. (optional) 0x4FC: the semantics "a write with bit 12 → bit 15" is left as is — it does not
   interfere.

### 7.b. What to add for the Z50 beyond the model
- The fixes 1-3 above.
- The frame trigger: the Z50's normal path is 0x454=1 once per recording (104D6062), so the
  timer is enough; alternatively, encode the frame right at 0xC00=0x8000 (closer to the
  driver) — I recommend combining both: a timer tick, but also an immediate frame on
  0xC00=0x8000.
- IRQ: in our QEMU h264_irq currently leads to the GIC **106** [CODE: nikon-z50-display.c:395]
  — replace with **110**.
- The driver sequence needs nothing else: the 0x4F0 RMW and all the tables are a register file.

### 7.c. How to integrate into our QEMU
The base: our QEMU 10.2.4 against their 9.1.0; expeed6_h264.c uses only the stable API
(SysBusDevice/MemoryRegionOps/QEMUTimer/VMState/ResettableClass) — without their patches
(gic-ident-props etc. are needed by their z6ii machine, not by the encoder model).
Two paths:
- (Recommended) Port the logic into our style: a new `nikon-z50-h264.h` with the state
  (a 0x400 register file, status, frames, bank/ring offs, in_addr[64]) + hooks in
  `z50_v6_h264_access` (nikon-z50-v6-models.h:1394-1417) instead of the stub
  `z50_v6_h264_synthesize_access_unit` (return 0). The tick — a QEMUTimer in Z50LabState or
  a call from the frame chain (frame-device). Writing into the guest memory —
  `cpu_physical_memory_write` (already used by frame-device.h:51). The IRQ —
  `qemu_set_irq(gic_in(110-32), level)` (display.c:395→110).
- (Alternative) Take the file as is, attach it as a SysBus device to our machine —
  it will require raising the sysbus infrastructure that our generated tree does not have.
Estimate: a port into our style ~450-550 lines (the model logic 350 + the fixes + the
interface), 1-2 days including a record_probe run; a separate task — feeding a real frame from
the resizer into in_addr (another 0.5-1 day; an IIP-like tracking is not needed: we have the
resizer).

### 7.d. The work estimate
- The protocol: works (the stand §6) — "lines/hours": ~500 lines, 12-20 h.
- The frame: synthetic (a repeat of the first frame of the GOP, P empty) — the recording will
  go, the file will be a valid H.264, the picture is static. With a real frame from the
  resizer — +4-8 h.
- The host performance: I_PCM encoding of 8160 MB ≈ 3.1 MiB/frame — slow in Python;
  instant in C/QEMU; or limit the content (a gradient + skip compression).

### 7.e. What the model lacks (honestly)
- There is no real encoding: IDR = an I_PCM copy of the frame, P = a skip. The Z50 firmware
  muxer accepts this structurally: it does not parse the slices — it takes the table
  (address, length, type) from the 0xC4 metadata and copies the bytes from the rings into the
  MOV [CODE: 10293552:33-41; 104D5356:134-183]. SPS/PPS/AUD pass the same way (the types 7/8/9
  in the records). No filter by NAL types was found.
  So a "repeat of the frame" will be recorded and decoded (on the camera, files with
  SPS≠track decoded [CAM: doc 09 §6.6]).
- The I_PCM frame lengths are huge (3-19 MiB) — the real Z50 at 120 Mbit/s writes ~0.5
  MiB/frame; the model's banks/rings hold (there is a tail carry-over), but the 0x4AC counter
  and the free space in the banks must be checked on long recordings.
- Missing: the level/profile from 0xE30/0xE34, bitrate control, SEI/time, interlacing,
  the multi-buffer logic of 0x478/0x47C, the status branches 16-20 (except 16/17), mutual
  synchronisation with MIPU/IIP (the plane addresses are assumed to be already in memory).

## 8. Files
- `<tmp>\z50-r3\work\e2a-expeed6\REPORT-RU.md` — this report (a copy on Z:
  `<workspace>\isledovania\2026-12-04-emu-sources\e2a-expeed6\REPORT-RU.md`).
- `<tmp>\z50-r3\work\e2a-expeed6\{qemu,docs,programs,scripts,README.md,Dockerfile}` —
  a copy of the repository (130 files).
- `<tmp>\z50-r3\work\e2a-expeed6\tools\bench_z50.py` — the host stand (a Python port of the
  model + the Z50 driver sequence); output: `out\bench_run.txt`.
- `<tmp>\z50-r3\work\e2a-expeed6\tools\h264_port.c` — the C port of the model (not built: cc1
  is unavailable in the environment; an extract for a future integration).
- `<tmp>\z50-r3\work\e2a-expeed6\tools\parse_accessors.py`, `out\accessors_raw.json` —
  an automatic collection of all 219 accesses to the 0x24070000 wrappers from the decompilation.
- `<tmp>\z50-r3\work\e2a-expeed6\tools\disasm*.py`, `hexdump.py`, `lits.py` —
  the disassembler of the IRQ handler and the NAL parsing from the stock image.
- `<tmp>\z50-r3\work\z50-fw-decomp\` — the decompilation of the three stock modules (local copies).

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
