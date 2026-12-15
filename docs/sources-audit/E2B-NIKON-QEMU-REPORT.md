# E2b. The Nikon-QEMU family: what is modelled and what to port to the Z50 emulator

[Русская версия](E2B-NIKON-QEMU-REPORT.ru.md)

> Archival document. Original: C:\tmp\z50-r3\work\e2b-nikon-qemu\, 2026-12-04.

Date: 2026-12-04. Sub-investigation E2b. Method: `git ls-files`, local copies, reading the code. The repos were not run.
Classes: [CODE] — code was read (file:lines), [DOC] — a README only, [HYP] — hypothesis, [CODE ls] — the
contents of a folder from a file listing (no content read), [DOC+CODE] — a README plus a check against
the code; the note after the colon says what exactly was checked.

## 0. Family summary

Two separate "trees" of emulators:

1. **WonderLantern EXPEED 6 (the Z30/Z50 family, Cortex-A15)** — `WonderLantern_z30-qemu`,
   `WonderLantern_z7-qemu`, `FenchylFeng_z7-qemu`, `n3therlands_z7-qemu`, `z5-qemu`, `tylermcm_WonderLanternZ7`,
   `WonderLantern_wonder-lantern-z30`/`wonder-lantern-z30`, `wonder-lantern-z5`. The "lab/boot/display"
   machines, assisted emulation: the host supplies device completions, the ISP does real pixel processing
   RGGB→NV12 on the host, movie recording is NOT done (explicitly out of scope at z30).
2. **EXPEED 7 (Z9/ZR/Z6III, Cortex-A53×4)** — `WonderLantern_zr-qemu`, `WonderLantern_z9-qemu`,
   `WonderLantern_z8-qemu`, `WonderLantern_z63-qemu`, `s3lemming_z9-qemu`. Here full movie recording DOES
   exist: a Wave5 VDI model at `0x16010000` + a host codec x265/x264, the bitstream is DMA-ed back into
   guest RAM, and the guest itself (the native ARM firmware) writes MOV/R3D onto a virtual card
   (NVMe/exFAT). The address space is 64-bit (0xa00000000+) — it does not intersect with the Z50
   (32-bit 0x0c/0x24…).

## 1. WonderLantern_z30-qemu — Z30 C1.20 (EXPEED 6, the closest to the Z50)

Files: 43. Base: QEMU 10.2.4 (a fresh upstream, built by `tools/build.py` with a source overlay;
it is not a QEMU fork — the overlay patches are applied at build time).

### 1.1 How the firmware boots
- The extracted MAIN module of C1.20, 33,939,514 bytes, SHA256-pinned in `qemu/nikon-z30.c:17-19`; placed
  as ROM at `0x10020000` (`nikon-z30.c:293`, `display.c:3591`), the PC is set by the generic loader. This
  matches our stock firmware (`z50-eg-stock.bin`, base 0x10020000).
- CPU: `cortex-a15`, 2 cores, GICv2 (`TYPE_A15MPCORE_PRIV`) at `0x2c000000`/`0x2c090000`
  (`display.c:3506-3520`, `nikon-z30.c:232-241`); a GICv1 variant («boot_v1»).
- RAM: RAM pools with exact firmware-pool boundaries — the map `qemu/z30-display-map.h:5-25`:
  0x04008000(4K), 0x04294000(16K), 0x24010000(4K), 0x40000000(4M), 0x80000000(64K),
  0x80100000, 0x80180000, 0x80300000, 0x80400000(3.25M), 0x80800000(29.8M), 0x82600000(97M),
  0x88800000(29.8M), 0x8a600000(830M), 0xbfb00000(4.8M), 0xc0000000(234M), 0xcea00000(99M),
  0xd4e00000(264M), 0xe5600000(415M). In `nikon-z30.c:257-263` — solid RAM 0xc1800000 (0x6200000) and
  0xc7a00000 (0xb00000). [CODE]

### 1.2 What is modelled (from the code)
- **Register banks**: `0x04000000` (4M), `0x20000000` (16M), `0x24074000` (2K) — a register table with an
  honest "unknown → stop the VM and print the PC" (`nikon-z30.c:268-277`, `display.c:3530-3532`).
- **ISP (real pixels)**: `qemu/nikon-z30-isp-pixels.h:56-97` — RGGB u16 → sRGB tone (a 4096-entry table)
  → BT.601 → NV12; a cache keyed by the SHA256 of the input. `nikon-z30-isp.h:51-143` — the transaction:
  reads the guest RAW DMA buffers (descriptor: +0x48 w<<16|h, +0x30c stride, +0x310+frame*4 addresses),
  writes NV12 into 3 channels (command lists, `r[0]==0x09000201`), raises IRQ 99 and IRQ 102 (status
  0x1002, mask 1402). Scene input: the file `Z30_RAW_INGRESS_TEST`/`Z30_RAW_NATIVE0_TEST` or a generator
  (gradient/inverse).
- **Capture/TG**: periodic TG test pulses, a period of 33.3/16.6 ms (`display.c:3416-3464`),
  synchronisation with the EX MCU (IRQ 65), a 4-channel drain handshake (`nikon-z30-isp.h:35-49`).
- **Display**: LCD scanout from the guest YUV planes (`display.c:2497-2617`, a YYUV422A overlay format),
  GPU commands render the menu (`nikon-z30-gpu.h`), "graphics_profile".
- **EX MCU**: an SPI protocol with 256-byte packets, routing/trailer/checksum, no-lens replies, a GPIO
  IRQ (`display.c:667-805`) — a model of the controller, not of its firmware.
- **SDHCI ×2 — standard QEMU** `TYPE_SYSBUS_SDHCI` at `0x2a100000` and `0x2a200000`, IRQ 230 (0xe6) and
  233 (0xe9), vendor revision=1 (ADMA2), the card via `-drive if=sd` (`display.c:3536-3562`).
- **MVD (movie video decoder?)**: only a "control experiment" — registers 0x2c/0x1a0/0x4, IRQ 116, a
  synthetic completion, `data_produced=0 fabricated=1` (`display.c:154-158, 1632-1643, 1827-1844`).
  NOT a decoder model.
- **UART debugging**: a 16-byte channel `0x2c090000` (overlapping the GIC, priority 10), TX into a host
  chardev (`nikon-z30.c:184-220`).

### 1.3 Links of the pipeline
- scene capture: YES (a file/generator of Bayer 1884×1330 LE-u16 pitch 3776; raw12 ingress 1398×932) [CODE]
- resizer: inside the ISP (the RAW→NV12 geometry conversion) [CODE]
- ISP pixel processing: YES (full RGGB→YUV on the host) [CODE]
- video encoder: NO. 0x24074000 is used only as a "platform_saved" fixture [CODE]
- decoder: NO (MVD is a stub experiment) [CODE]
- file recording: NO (README: "photo/movie recording are outside the supported scope") [DOC+CODE: there is no recording code]
- display: YES, MCU (EX MCU SPI): partial (no-lens), buttons: via the host tests GUI, lens: a synthetic no-lens [CODE]

### 1.4 README claims vs code
- "renders a 720×480 menu" — confirmed by the GPU/LCD code (`display.c:2497+`, gpu.h) [CODE]
- "RAW browser … ISP into original LCD scanout" — confirmed (`nikon-z30-isp.h:51-143`) [CODE]
- "photo/movie recording … outside the supported scope" — there is no recording code [CODE]
- "natural camera boot is not demonstrated" — the assisted mode is explicit [CODE]

### 1.5 What to port to the Z50
- `nikon-z30-isp-pixels.h` (an RGGB→NV12 converter, 105 lines) and `nikon-z30-isp.h` (the transaction with
  IRQs): the 0x20xxxxxx addresses match our IMP/descriptor recording; our emulator already has
  `nikon-z50-isp.h/isp-pixels.h` — compare them; on our side the resizer is modelled, but the transaction
  "guest descriptor → NV12 into its buffers → IRQ 99/102" may be richer there. Requires checking the IRQ
  numbers against our machine.
- SDHCI: standard `TYPE_SYSBUS_SDHCI` at 0x2a100000/0x2a200000, IRQ 230/233, the revision byte for ADMA2
  (`display.c:3539-3562`) — a ready-made template for our SDHCI, if we do not have it yet / it is a stub.
- The RAM pool map `z30-display-map.h` — cross-check against our address table (the Z50 family is the same).
- The EX MCU SPI peer — a sample for our MCU exchange, if our protocol matches (the Z30/Z50 are one family).

## 2. WonderLantern_zr-qemu — ZR C1.11 (EXPEED 7, Cortex-A53×4) — MOVIE RECORDING IS PRESENT
(see section A below; briefly here)
- Files: 289. QEMU 10.2.4 + a large machine `nikon-z9-lab.c` (1.1 MB, ~24 thousand lines).
- CPU `cortex-a53`, 4 cores (`nikon-z9-lab.c:23537-23541`), GIC at 0x0d000000/0x0d080000 (lines 22762-22763).
- 64-bit memory: banks 0xa00000000 (aperture 0x40000000..0x60000000 → +0xa00000000), 0x800000000/0xc00000000 (lines 6360, 8996, 9810).
- **Wave5 encoder**: `qemu/nikon-z9-wave5.h` (38,954 B) — a register model of the Chipiters Wave5 at
  `0x16010000`, 0x2000 bytes ([CODE] `WL_W5_BASE` line 12): the VDI commands INIT(1)/SLEEP(2)/WAKE(4)/CREATE(8)/
  SET_PARAM(0x200)/SET_FB(0x80)/ENCODE(0x100)/QUERY(0x4000)/CLOSE(0x10)/DESTROY(0x20), the FIO bridge
  (0x20/0x24 + 18 SRAM offsets, lines 69-73), IRQs: pending 0x30/W1C 0x34, mask 0x48, reason bits
  (1<<8 frame, 1<<9 seq, 1<<3 create, 1<<6/15), the result in `board->video_processing_global[3]` bit0
  (lines 149-160). Product/vendor: `0x574c3556 "WL5V"`, `0x5210` (lines 497-499).
- **Host codec**: `qemu/nikon-wave5-codec.h` — the x265/x264 API, Annex B, AUD, crop via SPS, keyint from
  INTRA_PARAM (line 426), VPS/SPS/PPS headers by mask 0x3c (lines 132-169). The worker thread
  `wave5_encode_worker` (lines 200-211) + the completion in `wave5_tick` (lines 213-244): the bitstream is
  written into guest RAM `address_space_write(job->output)`, a 16-byte report into the work buffer
  (lines 185-198), the result via the QUERY layout (0x114..0x1fc).
- **Frame capture**: `wave5_snapshot` (lines 246-331) reads YUV from guest RAM (SRC_FORMAT 0x158,
  stride 0x154, addresses 0x148/0x14c, 10/8 bit, packing 0/1/2, endian 0/12/15, NV12/NV16/interleaved),
  or from the "video_main" surfaces (`video_main_resolve/read`, `nikon-expeed-main-output.h`, 30 KB).
- **RAW (R3D)**: `nikon-z9-video-raw.h` (36 KB) + `nikon-he-forward.inc` (16.5 KB, an authored forward
  coder) + a LibRaw inverse; transport into packet memory.
- **JPEG**: `nikon-z9-jpeg.h` — host libjpeg. **DSP**: `nikon-expeed-dsp-boot.h` (47 KB) — a functional
  CEVA-DSP boot/mailboxes, without ISA execution.
- README/`docs/shared221.md:48-67`: the guest does the mux and the file system itself ("mux and filesystem
  instructions are original user-supplied firmware"), files onto the virtual exFAT/NVMe card (lines 71-82
  of the diagram). Recorded clips: 4K HEVC Main10 909 frames, 6K R3D 1803+1806 frames [DOC, but the code
  chain is confirmed: wave5.h + codec.h + lab.c].
- **Z50 compatibility**: address 0x16010000 is EXPEED 7; our encoder is 0x24070000 with a different
  protocol (+0xE00/E04 size, +0xC80 macroblocks, +0xE30/E34 profile). The Wave5 registers do NOT transfer
  directly. What transfers is the ARCHITECTURE: "a register model + a YUV snapshot from RAM + a worker
  thread with x264/x265 + writing the bitstream into guest RAM + IRQ + a report structure".

## 3. WonderLantern_z9-qemu — Z9 C5.32 (EXPEED 7) and WonderLantern_z8-qemu — Z8 C3.11

- Files: z9 — 190, z8 — 278. Base: QEMU 10.2.4 (z9/zr), QEMU **11.1.1** (z8). z8 is an adaptation of
  z9 @deb3a75.
- CPU: cortex-a53 ×4 (z9-lab.c:23537-23541). GIC 0x0d000000. RAM: banks 0xa00000000+, 0x800000000,
  0xc00000000 (nikon-z9-lab.c:6360, 8996, 9810) — the 64-bit address space of EXPEED 7.
- z9: the photo pipeline all the way: Bayer→ISP→LCD, NEF (lossless14, `nikon-expeed-lossless.h`) onto a
  virtual NVMe/exFAT card, JPEG (host libjpeg, `nikon-z9-jpeg.h`), HE/HE★ (authored forward,
  `nikon-he-forward.inc` + `nikon-he-runtime.cpp`). A Wave5 encoder model IS in the tree
  (`nikon-z9-wave5.h`, `nikon-wave5-codec.h`), but "Z9 VIDEO not qualified" [DOC README + CODE: the Wave5
  model is present, movie recording is enabled by options]. 1/1000 bursts in shared441 [DOC].
- z8 ([README.md](../../README.md) "Movie mode"): "bounded native recording and saved-Movie video/audio playback now work
  through explicit functional models" [DOC]; in the code: `nikon-z8-liveview-jpeg.h`,
  `nikon-wave5-decode.h` (a decoder!), `nikon-z8-audio-tx.h`, `nikon-z8-mcu-adc.h`, framebuffer-bank
  switching (README → lab.c:4679, 15411). NEF lossless: `nikon-z8-lossless.h`. To be verified precisely
  if needed — the files are present [CODE by the file listing].
- Overall conclusion: the EXPEED 7 branch is the only one where movie recording works, and only via the
  Wave5 model + host codec. Z50 compatibility is architectural only (see section B).

## 4. WonderLantern_z7-qemu (Z7 C3.80) and its clones

- Files: 53. FenchylFeng_z7-qemu is an exact clone (diff: only .git); n3therlands_z7-qemu differs only in
  the README [CODE: diff -rq].
- It is the ancestor of z30-qemu (the z30 ISP files are marked "Ported from WonderLantern Z7 C3.80",
  nikon-z30-isp.h:1-2).
- EXPEED 6 (an EG1460 at the Z7?), Cortex-A15 ×2, the same style: Bayer→ISP→LCD, "MVD, AF/PDAF,
  mechanical timing outside scope" [DOC README, the table "Outside the verified scope"].
- `nikon-z7-shoulder.h` — a model of the top shoulder (shoulder LCD/backlight?) — a unique module.
- For the Z50 there is little of interest beyond z30-qemu (z30 is a fresher portion of the same code).

## 5. wonder-lantern-z30 / WonderLantern_wonder-lantern-z30 / wonder-lantern-z5 / WonderLantern_WonderLantern-z6 / wonder-lantern-z50-firmware / WonderLantern_nikon-fw-key-tool

- These are NOT emulators: firmware patch projects (Magic Lantern-like).
  - wonder-lantern-z30 (424 files, a duplicate clone) — a bootloader + WL.PATCH from the card, GB2312
    fonts, the shutter sound [DOC README].
  - wonder-lantern-z5 (82 files) — a similar patch project for the Z5 (patch.py, patch_data, card) [CODE ls].
  - WonderLantern_WonderLantern-z6 (17 files) — EG162080.BIN + SHUTTER/*.WAV: Z6 shutter-sound patches.
    = wonder-lantern-z50-firmware (4 files, EG162080.BIN, prepare_wav.py) [CODE: listings]. Is EG162080 a
    Z6/Z50 module? The file name EG1620xx is the EG1630/Z50 family: the sound patches may be of interest
    for our MCU sound, but they have no relation to the video pipeline.
  - WonderLantern_nikon-fw-key-tool (8 files) — firmware decryption/key tools.
- The folders `wonder-lantern-z6`, `z6-qemu-ref` in sources: z6-qemu-ref is a single file nikon-z6.c
  (3607 lines) — an early snapshot of the Z6 machine (A15, peripherals 0x2c0xxxxx, nikon-z6-profile.h
  profiles) — in fact the state of the "donor" investigation before the z5/z7 branch [CODE: reading the file].

## 6. z5-qemu (Z5 C1.50, EXPEED 6) — 66 files

- The machine `reference/z5-qemu/qemu/nikon-z5.c` (3887 lines): Cortex-A15, peripherals 0x2c0xxxxx
  (DMA channels 0x2c010000/0x2c011000..., channels 0x2c0a0000+0x100, UART 0x2c090000) [CODE: 652-1132].
- PROGRESS.md (Chinese): DISP/the i-panel work via native commits (`0x101ED678`, switch group 2 mask
  0x100000 action 0x29; half-press group 0 mask 0x80000000); the busy field `0xC1828D48` — shooting
  requires a standin; sensor calibration (zone 0x4A) — M1 not finished; events 0x44 wait,
  `0x1012adec` reads `0x20060044`; scatter RAM `0x82B00000` (nikon-z5.c:1460) [CODE].
- Live view is a host underlay, NOT RAW→ISP; there is NO SD card (host files only); no recording
  [DOC PROGRESS].
- Useful to us: the addresses/protocol of the switch commit (buttons), the DMA block 0x2c01/0x2c0a,
  sensor calibration — but on the Z50/Z30 this peripherals sits at other bases (0x04266008 clock,
  0x04287004/10 command — z30).

## 7. nightglasses_z7ii-qemu — Z7II C1.70 (855 files)

- A pinned upstream QEMU + a hw/nikon/ tree; machines: `z7ii-mas-diagnostic` (MAS, **Cortex-A7** SMP),
  `nikonsla` (SLA, A7), `nikonex` (EX, Cortex-M4), `nikonvr` (VR, **Renesas RX62N**) [DOC README, table].
- Numeric RAW processing, a 1024x682 status GUI, the first native NVMe sector; file saving is unsolved;
  live view is not stable; no encoder [DOC README + a search over the listings: codec/wave5 not found in hw/nikon].
- Value: the multi-processor MAS+SLA+EX+VR scheme — the full picture of the EXPEED 6 family (the
  two-engine Z6II/Z7II), device contracts (capture banks, a 26-case sensor packet, CComp GPIO). For the
  Z50 (single-engine) it is secondary, but the "capture configuration group" instances (144 words) are
  useful as a reference of capture peripherals [DOC].

## 8. new-Beginner_nikon-z62-qemu — Z62 C1.70 (422 files) and xiaoqingfeng0526_z62-qemu-lab (26 files)

- Both from xiaoqingfeng0526. nikon-z62-qemu: QEMU 10.2.4 (pinned), the machine `nikon-z62-dual-lab`:
  eg1850_mas_01700.BIN (38.75M) + eg1850_sla_01700.BIN (8.8M) + the ex1850 controller (524K) [CODE README,
  table]. Models: `qemu/nikon-z62-lcd.c` (1024×682 Y/UV + YYUV422A), `nikon-z62-sensor-config.c`, the full
  controller-* set (ADC, battery, DMA, expander, GPIO, I2C, RTC, RNG, SPI, supply, timer) [CODE ls].
- Status: the menu/OSD work; a virtual 4GiB FAT32 SD card is mounted by the native firmware (485 frames
  remaining); "Real live view, photography, and video recording do not" [DOC README].
- z62-qemu-lab: patches for upstream QEMU **11.1.2**: NOR 64MiB at 0x10000000, MAIN from 0x10020000;
  GPU FIFO 0x20180000; LCD 1024×682; peripherals 0x20060000/0x20068000, 0x04282018, 0x0426f008;
  GIC 0x2C010000/0x2C0A0000 [CODE: grep of the 0001 patches]. RAM: 0x80000000, 0x90000000, 0xc2d00000,
  0xC6000000, 0x40100000, 0x06F00000 [CODE].
- Value for the Z50: a peripheral map of the two-engine EXPEED 6 family, FAT32 SD via the native driver,
  the MAS/SLA split. No recording. No encoder [CODE: no codec/wave5 files in the listings].

## 9. YCX81_z8-qemu — Z8 C3.11 + Fenestra V71.7-r17 (402 files)

- A fork of z9-qemu (QEMU 10.2.4), the machine `nikon-z8-bringup`. The menu, a synthetic live view
  (~24 fps colour bars), NEF 8280×5520 14-bit onto a virtual exFAT CFexpress, C32/C64 Picture Control,
  verification of the Fenestra firmware entirely in the guest [DOC README, the files tools/z8_*.py].
- `experiments/20261111/wave5/source/` — an overlay with the same Wave5 model (WL_W5_BASE 0x16010000,
  nikon-z9-wave5.h:13) + Live audio + HSFC decode + an HLG pipeline [CODE]. NOT included in the default build.
- For the Z50: like z8-qemu, the value is in the "experiment overlay" way of attaching a codec without
  editing the main machine — a pattern for us.

## 10. Fly-beep-256_z62_qemu — Z62 C1.70 dual-EXPEED6 (12,647 files; listings + spot checks)

- A full QEMU 10.2.4 tree (src/qemu) + a harness. The machine `nikon-z6ii-native`: 2×EXPEED6 (EX1850)
  with 2 cores each + an STM32F412 Cortex-M4 (5 CPUs); a Renesas RX651 was identified from a board photo,
  not modelled [DOC README §1].
- Nikon files: `src/qemu/hw/arm/nikon-z6ii-*.c/h` (~50), including `nikon-z6ii-ipu2402.c` (212 lines) —
  a FIFO mail protocol between the engines (offsets 0x00/0x04/0x08/0x0c/0x10/0x14/0x1c/0x20/0x80/0x84,
  the window 0x88..0x94) — NOT an ISP and NOT an encoder [CODE: git show].
- Status: the native exposure milestone («30" / F-- / ISO AUTO 51200» on the LCD), RAW/ISP completion
  pending, no recording; no codec (grep codec/wave5/encoder over the nikon files — empty, only the
  generic QEMU hda-codec) [CODE: listings].
- Other: an HDMI receiver (some hdmi-* models), bayer-source, functional-isp (ported from the z6),
  coupled-link, slave-pipeline/storage, the PCAL6524 I2C expander.

## 11. LuoStickmin D780/D850/D750, Pinksert D300

- **D780-QEMU** (14 files): a QEMU 11.1.0 overlay `nikon-d780`, EXPEED 6 (eg1510), payload 0x10020000,
  assisted up to the scheduler. Display candidates mapped at 0x24040000/0x20180000; **0x24074000: 501
  zero entries = an engine reset, no pixels** [DOC README, the table "Current gap"]. UART 0x2C090000, an
  MCU handshake page at 0x2004A000; the MENU event is not injected. No encoder/recording.
  Important for us: 0x24074000..74800 at the D780 (EXPEED 6!) is a reset/platform block (the same window
  as platform_saved at the Z30 and our reserved in z50_v6_h264_access 1388), NOT an encoder.
- **D850-QEMU** (69 files): EXPEED 5 (b1330), QEMU 11.1.0; only boot-chain questions D0-D3, MMU,
  T-Kernel 0x40000000; "does not model CMOS/ISP/storage/UI" [DOC README].
- **D750-QEMU** (107 files): EXPEED 4 (D750_0115), a minimal board + evidence tools (M0-M3); the firmware
  base 0x90020000; timers 0x04266000 (matches the Z30 clock block 0x04266008); the io-stub passed
  0xAE00060C [DOC README/CHANGELOG].
- **Pinksert_D300-emulator-analysis** (413 files): an FR core (Fujitsu FR), a Python emulator frbox (an
  A-segment 512K + a B-segment 7M) + drivers for NikonEmulator (nikonhacker). It gets stuck "waiting for
  an external event" [DOC README/KNOWN_ISSUES]. No relation to the Z50 video pipeline.

## 12. RdWing_z63patch / RdWing_Fenestra / WonderLantern_Fenestra / PIPA12344_*

- **RdWing_z63patch** (135 files): Z6III C2.01 firmware patches (on the Fenestra framework): open gate
  3:2 N-RAW 6K/4K, ProRes grades, H.265 bitrate tiers (100/60/45/30/20%), N-RAW tiers, S-Log3/Log3G10,
  desqueeze. "Test recordings set Nikon's encoder to the chosen bitrate" — in the emulator [DOC README].
  The emulator itself is ABSENT from the repo: only the patcher, linker scripts (emulation/z9_core.ld,
  z63_probe.ld), docs. Developed "in a full-system emulator that boots the unmodified Z6III firmware" —
  that is WonderLantern_z63-qemu/etc.
- **RdWing_Fenestra** (445 files) vs **WonderLantern_Fenestra** (355 files): nearly identical; RdWing
  added the z63-c201-port (docs/z63-c201-port.md, emulation/z63_probe.ld, examples/z63_probe), the
  branches `wip/z63-video-modules-fork-20261110` and `codex/zf-c301-link81` [CODE: .git/refs]. **There is
  NO VPU-model code in the checkouts** — neither 0x16010000 nor x265/x264 in emulation/host (the grep is
  empty). The note "RdWing has a VPU model at 0x16010000 that takes YUV from RAM and encodes x265/x264"
  corresponds to the WonderLantern zr/z9/z63-qemu code (`nikon-z9-wave5.h`), which RdWing uses; his own
  contribution was found in **WonderLantern_z8-qemu**: `qemu/nikon-wave5-decode.h` ("Copyright (C) 2026
  RdWing", a HEVC/AVC decoder on FFmpeg/libavcodec) [CODE: reading the header]. The wip/codex branches
  may hold more code, but the rules (ls-files/log -1 only) forbid extracting it — noted as unknown.
- **PIPA12344_Fenestra-Z8-C311-source**: a Fenestra Z8 C3.11 port + SDK: examples/h265/module.c (7 lines:
  the bitrate menu items), examples/prores, examples/framing, video_setting/module.inc — the modules
  change the SETTINGS of the native encoder, they do not implement encoding [CODE: git show
  examples/h265/module.c]. docs/plugins/h265.md etc. — descriptions. host/build_z8_*.py — module builders.
- **PIPA12344_NikonFirmwarePatch-04.18**: docs (opengate-nraw, prores, pixelshift, raw-precapture,
  experimental-h265-log3g10) + validation JSON — a Z8/Z6III patch set, without an emulator [CODE ls].
- **PIPA12344_z8-card-wav**, **PIPA12344_z8-full-pool-shutter-sound**: the shutter sound via the card
  (builder.py, adapter.c) — unrelated to video.

## A. Movie recording in the emulator — how they did it

The only family where movie recording works: **EXPEED 7** (ZR/Z8; at z63 the models are in place,
recording is not finished). The full chain from the zr-qemu code (Z9/ZR are nearly identical, Z8 = a fork):

1. **Where the frame comes from.** The sensor is a static RGGB u16 scene (a file/generator), fed through
   "typed sensor ROI / packed14" (docs/shared221.md:71-82). A functional ISP builds NV12 surfaces in RAM
   (`nikon-expeed-main-output.h`: 32 surfaces, lease/release rental, the registration tables 0x15649000/
   0x15649800/0x15661000, alias/physical pairs). For R3D, RAW packets go by a separate path
   (`nikon-z9-video-raw.h`, 1803-3609 packets per clip).
2. **How it reaches the encoder.** The guest (the native firmware) configures Wave5 through the VDI
   registers: INIT(1) — a DMA of the microcode from RAM (the address in 0x110, the size 0x114;
   `wave5_command`, nikon-z9-wave5.h:347-375); CREATE(8) — an instance + work/ring buffers
   (0x114/0x118/0x11c/0x120, the ring bit 0x124:9); SET_PARAM(0x200) — sizes/format/frame rate/GOP from
   registers 0x130..0x178 (lines 398-433); SET_FB(0x80) — reservations; ENCODE(0x100) — the source
   address 0x144/0x148/0x14c, format 0x158, stride 0x154, output 0x118/0x11c. The model `wave5_snapshot`
   (lines 246-331) reads YUV from guest RAM (or from a rented main surface via
   `video_main_resolve/read`), unpacks 8/10-bit NV12/NV16/interleaved into planes for the codec.
3. **Who encodes.** The host codec: x265 (HEVC Main10) / x264 (AVC) in a separate pthread
   (`wave5_encode_worker`, lines 200-211; open/encode `nikon-wave5-codec.h:33-226`). It is enabled only
   by the `wave5_host_codec_diagnostic` option (the ZR profile): without it INIT is REJECTED — "original
   VPU instruction core unavailable" (lines 367-372), i.e. the native Wave5 microcode is not executed.
4. **How the guest receives the bitstream and the interrupt.** `wave5_tick` (lines 213-244) writes the
   bitstream `address_space_write` into the guest's ring/output buffer, a 16-byte report of the NAL
   lengths — into the work buffer (work_physical+0x100, lines 185-198), then `wave5_complete(1<<8)` sets
   the pending bits (0x108/0x10c/0x1fc/0x1e8/0x1e4 per instance, lines 162-176) and the IRQ:
   `qemu_set_irq` to the GIC (the number is set by the property `wave5-irq`, lab.c:22822-22826) + the
   aggregate bit0 in `video_processing_global[3]` (lines 155-159). The guest polls the result with the
   QUERY command (0x4000, query=2): registers 0x114/0x118 = output_bus/end, 0x14c = bytes, 0x124 = the
   intra flag, 0x128 = the frame index, timings 0x1b8..0x1d0 (lines 502-554).
5. **How the file appears.** The multiplexing (MOV/R3D), the metadata and the file system are THE CODE OF
   THE FIRMWARE ITSELF: "The camera's ARM menu, control, metadata, mux and filesystem instructions are
   original user-supplied firmware" (docs/shared221.md:48-51). The card is a virtual NVMe/exFAT
   (docs/shared221.md:77); the Z8 has CFexpress/NVMe + SD; the resulting DSC_xxxx.MOV is read by
   ffprobe/ffmpeg. I.e. the host does NOT write the MOV.
6. **Decoder** (playback of what was recorded, Z8): `nikon-wave5-decode.h` — FFmpeg/libavcodec, a command
   queue of depth 4, output into plane buffers [CODE: the header, 1-20].
7. **Stills** are analogous: NEF — the native recording code of the firmware; lossless14/HE is encoded
   by the host (`nikon-expeed-lossless.h`, `nikon-he-forward.inc`); JPEG — host libjpeg.

**Where this is ABSENT:** all EXPEED 6 repos (z30/z7/z5/z62/z7ii/D780/D850/D750): neither an encoder nor
recording (explicitly out of scope); z63-
