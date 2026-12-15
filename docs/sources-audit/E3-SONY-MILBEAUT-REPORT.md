# E3. Sony and the Milbeaut family: how they are emulated, and what to take for the Z50 pipeline "sensor → ISP → encoder → MOV"

[Русская версия](E3-SONY-MILBEAUT-REPORT.ru.md)

> Archival document. Original: C:\tmp\z50-r3\work\e3-sony-milbeaut\, 2026-12-04.

Date: 2026-12-04. Sub-investigation E3. Method: `git ls-files` over the indexes, targeted reading of
files, copies of small folders into `<tmp>\z50-r3\work\e3-sony-milbeaut\`. Nothing from the
repositories was executed.

Evidence classes: [CODE] — a file/code of an external repository was read (path given), [DOC] — written
in the repository's description/documentation, [DOC+CODE] — both in the description and in the code,
[CODE/DOC] — code and documentation.

Our context: Z50 = Socionext Milbeaut M-10V (EXPEED 6), Cortex-A7; IMP `0x20380000` (registers only,
no pixels), H.264 encoder `0x24070000` (a stub), display `0x20140000`/`0x20144000`.

---

## 1. Sony ZV-E10 — the closest "Sony with a similar processor"

### 1.1 cokeenet_zve10-qemu — [CODE], the main source on Sony emulation

- Path: `<workspace>\mv10\sources\cokeenet_zve10-qemu\` (1206 files, HEAD f54e8b9, 2026-11-13).
- Type: **reverse engineering + QEMU emulation of the Sony ZV-E10 (CXD90045 "ASTRA", ARMv7 soft-float,
  Cortex-A9 MPCore)**. The project's goal is porting the new menu (A7C2/Gen5) to the ZV-E10; QEMU is an
  iteration tool.
- Emulation state [DOC+CODE]: stock firmware boots in QEMU to userspace (bootin → im.elf → libObj.so),
  33 platform modules, the RTOS `liro` (MUSASHI ISP firmware, ~280 kernel threads) starts; **the video
  pipeline is not emulated**: the display chain app → `/dev/dmpgles2` → `grm_gles.ko` → GPU runs into
  the absence of a GPU model (a streaming IRQ 76 interrupt, status `bar+0x34`); input (buttons/touch) —
  the modules load but are not connected to the UI. Summary in `docs/QEMU_FRAME_VERDICT_2026-11-13.md`:
  "the drawing functions were really called, but not a single pixel" — im.elf is stuck in a wait loop on
  the message queue `0x61003c` with no receiver.

What is inside (by folders):

| Folder | Contents | Usefulness for the Z50 |
|---|---|---|
| `patches/qemu/bionz.patch` | edits on top of someone else's machine `hw/arm/bionz.c` (the machines CXD4108/CXD90014/CXD90045): an ATAGS trampoline (MACH_TYPE 3497), loading WBI segments from nflasha5 (7 segments, addresses 0x20021000…0x23E00000), PL310 @0xf8002000, DMA330 RAM @0xf0030000, an eMMC info table @0x20000000 (CID/CSD), SUGI GPU clk/rst stubs @0xf3400080 etc. | **methodology**: how to revive the boot of your own machine, const-reg stubs for the specific waits of particular drivers. The addresses are Sony's, they do not match the Z50 |
| `patches/qemu-cxd90045-vip-display.patch` | the same bionz.patch + connecting **someone else's models `bionz_cpyfb` (a framebuffer copy) @0x79700000/0x79780000 and `bionz_vip` (video output) @0x79800000/0x79800800** to the CXD90045 + an edit of `hw/display/bionz_vip.c`: on a write to `num_repeat` (offset 0x2c) call `vip_update_display(s)` | VIP/CPYFB — ready-made DMA display models, but **the files `bionz.c`/`bionz_vip.c` themselves are NOT in the repository** — they are in the incompletely downloaded ma1co QEMU fork (see §A) |
| `emulator/menu/` | host stubs: `menu_host.c`, `dmm_shim/fake_gles2.c`, `make_image.py`, `init-ui-adapted.sh` — host-side emulation of the UI instead of the guest | the approach "guest services are replaced by the host" |
| `display/libgrm.c` | an LD_PRELOAD stub of GRM_* (the libObj graphics API): a call log + a fake GLES2 + a dump of `/tmp/fb.raw` 640×480 | an example of "API interception instead of hardware modelling" |
| `display/fake-gles/fake_gles.c` | an implementation of EGL/GLES2 stubs (SMAPH-S/DMP) | — |
| `rescue/`, `zve10-uart-boot/` | BootROM serial boot: the frame protocol `len/type/value/payload/crc32`, SET_UNLOCK=0x0000, MEM_WRITE=0x0001, END=0x0123, SET_ENTRY=0xFFFF; the payload into eSRAM 0xFE020000 (linker.ld); an RP2040 PIO injector; unbricking via an edit of `ld.so.preload` | the Sony BootROM protocol (shared with the ILCE-7M4 — source: DavidBuchanan). Not compatible with the Z50 (Nikon has its own boot). Not needed for the pipeline |
| `fastboot/` | a two-stage bare-metal payload, raw eMMC r/w | — |
| [`docs/`](../) (430 files) | FIRMWARE_REPORT (UFU/AES-CBC unpacking, the eMMC partition map `data/partition_map.tsv`), RETAIL_BOOT_CHAIN (a list of 43 kernel modules: `devno dmac ldec emmc … stream stream2 usbg_sen … codec_drv liro hdmi cec`), GEN1_SYSTEM_STRUCTURE, QEMU_M2_PROGRESS (1500+ "chapters" of the boot log), an analysis of the osal queues, GPU analysis (GRM/GPE) | the best documented attempt to run Sony firmware in QEMU; a set of "pitfalls" |
| `artifacts/cxd90045-vip-static-frame.png` | a static frame through the VIP model [DOC] | confirms that the VIP display model can show guest memory |

- Compatibility with the Z50: **the addresses do not match** (Sony peripherals in 0xf0xxxxxx–0xfe000000,
  Milbeaut's in 0x2xxxxxxx); what matches is the level of approaches (constant register stubs, the trick
  "load the segments the way a bootloader would"). USB block: `CXD900X0_USB_DRD_BASE 0xf0200000` (DWC3) —
  the IP-block match with the Z50 is confirmed in doc 40 (document not included); USB is not a central
  part of the ZV-E10 emulation.
- Codec/recording: **untouched**. `codec_drv`, `ldec`, `stream`, `sen.elf` — loaded, but not analysed;
  video recording in the emulator was not achieved (it never got that far — not even a display).

### 1.2 bionz-x-research (ivica00, 2157 files) — [CODE], the deepest Sony QEMU with capture models

- Path: `<workspace>\mv10\sources\bionz-x-research\`. Type: reverse + **the QEMU machine `sony-a6400`**
  (CXD90045, an out-of-tree overlay on QEMU v11.1.3) + Unicorn + modding. Folder `qemu-a6400\qemu-overlay\`.
- **Device models (files, all read by headers/structure)**:
  - `hw/misc/cxd90045_cam.c` (921 lines) — **capture/live view**: Sgc1+Iif sync-gen @`0xF3120000`
    (IRQ 35; Event A `+0x48/+0x50`, Event B `+0x4C/+0x54`, a 36 MHz generator `+0x210/+0x220/+0x224`,
    line latch `+0x214/+0x218`); CamPig front-end @`0xF3000000` (IRQ 36) and @`0xF3100000` (IRQ 37):
    Sgc1 frame completion, **PQD_Ydet statistics 8×5 (40 words) @`+0x15700..+0x1579C`**, the AE window
    @`+0x15848`; **AIF DMA groups (IRQ 40..50): RC0 @`0xF3881000`** — ch3 = a writer into DRAM,
    ch0 = a reader of the IIB; a test source (bars/ramp/PGM file) **writes Y8 into guest memory via the
    guest's own DMA descriptors** (address+stride from the registers). Derived from Oein/a5000-emulator
    (Park SungHyun, GPL-2.0) — this fork is NOT in our sources.
  - `hw/misc/cxd90045_camcore.c` (445) — CamCore windows @`0xF3010000/0xF3000000/0xF3120000` (64 KiB):
    a generic per-register model of RF rules (read = last write) / Z0 (read = 0), derived from boot logs
    ("no value is invented"); the blocks `0xF3C00000`, `0xF2910000`; deliberately NOT modelled
    `0xF2400000`. CamCore MMIO av-cam = `0xFC000000` (see the ISP catalogue).
  - `hw/misc/cxd90014_vph.c` (443) — **video output**: VPH @`0xF3440000..0xF3446FFF` (+0x028 clock-ena,
    +0x144 YUV/OSD layers, +0x404 OSD format), **AIF DMA ch51..58 @`0xF3441200+0x80*k`** (+0x20 address,
    +0x24 bytes/line, +0x2C lines-1, +0x48 pitch; ch51 = panel YUV (luma), ch53 = OSD, ch52/54 = HDMI);
    the SYSV timer @`0xF3402000` (+0x98 V-counter, +0x3C period 64800), IRQ 98 (master), IRQ 101/102
    vsync → frame assembly (YUV+OSD) into the QEMU console; HDMI to console 1.
  - `hw/display/dmp_smaph.c` (1435) + `dmp_shader.c` (384) — **the GPU DMP SMAPH-S30 "SUGILITE"**
    @`0xF1000000` IRQ 76: PSC0 fill `+0x10..+0x1C`, PPF display-transfer `+0xC00..+0xC28` (PICA200 8×8
    Morton, addr>>2 — a hypothesis), the P3D command list `+0x1804/+0x1800` (8-byte records
    [header][value]) — **software rasterisation** of vertex/fragment (alpha/stencil/depth/blend,
    textures nearest/bilinear+LOD).
  - Others: `cxd90014_adc/evsel/gpio/p2s/regfile/sa/sio`, `cxd4115_timer`, `cxd90045_dwc3` @`0xF020C000`,
    PL330 @`0xF0030000`, ldec, XDMAC, work-DMA, a lowmem-abort trap (PA `0x000F8000` → AXI DECERR),
    the catch-all `cxd90045.unmodelled` 0xF0000000..0x100000000.
  - Machine file `hw/arm/sony_a6400.c` (~2600 lines): A9MPCore, PL011 UART0/UART3 @`0xF2003000`
    (IRQ 120), timers, the liveview pipeline (`sony_a6400_create_liveview_pipeline`:
    Sgc1→split IRQ→CamPig×2→AIF×2→regfile).
- State: the firmware boots to av-cam; **it gets stuck at "step 26" of av-cam** (cam control = 240);
  display: the LCD starts showing when the firmware publishes the first frame; the live view is a
  synthetic Y8 through the real DMA path; **recording (encoder/MP4) is not closed**.
- `docs/ISP_TRANSFORM_CATALOG.md` — a catalogue of the a6400 ISP transforms (S-Log3 gamma tables:
  96 words of 10-bit codes + 9 exponents; Q10 CC matrices by Color Mode, the table `0x6444a044`; a LUT
  of 0x654 bytes; PSF tables `/usr/sabin/dcv_psf_table_movie*.bin`; **the MUSASHI filters
  `spica_musashi_mov_4k_*`: y_tap 48000 B, c_tap 40000 B, 15-bit extra**). These are **Sony ISP
  coefficient data**, not Milbeaut; not register-compatible with the Z50 IMP, but useful as an example
  of ISP parameter organisation (PQD objects, the CamCore windows `+0x15300`, `+0x15480`,
  fence `+0x15d40`).
- Compatibility with the Z50: Sony addresses (0xF0..0xFC), Milbeaut (0x20..0x24) — **do not match**;
  the approach matches (a synthetic sensor → a real DMA contract → AE statistics → VPH composition).

---

## 2. Milbeaut M-10V / SC2000A — the same silicon family as the Z50

### 2.1 Silicon identification [CODE]

- `linux-mainline-milbeaut\milbeaut-m10v.dtsi`: `compatible = "socionext,sc2000a"`, the clocks
  `socionext,milbeaut-m10v-ccu @0x1d021000`, the timer `socionext,milbeaut-timer @0x1e000050`,
  4× Cortex-A7, GIC @0x1d001000 — **in mainline, M-10V = SC2000A**.
- `hypoxic_gopro-HERO7\device-tree\h7\fdt_h7`: the string `milbeaut,sc2000a`,
  "Socionext SC2000A EVB w/ RTOS VBD", `socionext,mlb01-clk-regs` etc. — **the HERO7 Black = an SC2000A
  EVB board**.
- `m10v_mono\linux-bsp\linux-4.4.15\arch\arm\boot\dts\mlb01-evb.dtsi`: "Socionext SC2000A EVB",
  bootargs `console=ttyUSI0`, initrd 0x4A000000-0x4BF00000, memory 0x40000000+0x0BF00000.
- Conclusion: SC2000A = the silicon of the GoPro GP family (HERO6/7, GP2=HERO10 with 4.19) and the
  Pentax K-3 III Mono. The Z50 (M-10V) is **the same vendor SDK family of Milbeaut (the jds*/im_* blocks,
  a µITRON RTOS on a dedicated core), but with a different base address map** (see §B): the Z50
  peripherals are in 0x20xxxxxx-0x24xxxxxx and the Z50 EXS is at 0x04280000, while the SC2000A EVB has
  0x1B110000/0x1D021000 (the shift is not affine, the blocks are the same).

### 2.2 m10v_mono (1802 files) — [CODE], the best register-level description of the M-10V-family pipeline

Folders: `linux-bsp/linux-4.4.15` (the GPL Linux of the Pentax K-3 III Mono, 899 files — mostly USB, but
there are dts of SC2000/MLB01/MB86S27, drivers: dma milbeaut-xdmac/mb8ac0300-hdmac,
video/fbdev/socionext `disp8m-fb.c|disp8m-dpi.c|f_hdmi_tx14.c|fdb.c`, sniipcu, mailbox
f_ipcu/snrtos_ipcu, clk-m8m, pinctrl, usio-uart), `ca7_rtos/target` (777 files — an RTOS BSP),
`app/m10v_multimedia_server` (59), `app/m10v_HDMI_UI`, `app/vue-app`.

**RTOS headers (the main thing for our pipeline)** — `ca7_rtos/target/cpu_tkernel/basefw/`:
- `MILB_API/include/im_pro.h` (13 263 lines!) — PRO-macro: **SEN** (the sensor interface
  SLVS/LVDS/MIPI-D-PHY/MIPI-C-PHY, 7 interrupts, max 11840×8960), **SRO** ×2 (Sensor ReadOut, a Bayer
  preprocessing, 6 IRQ, 2496/2900×8960), **B2B** ×2, **STAT** (Bayer statistics), **PAS** (PDAF pixels,
  3 IRQ). IRQ categories SEN/SRO/B2B/STAT/PAS/Common.
- `MILB_API/MILB_Header/include/Image/PRO/__jdspro_*.h` (60 files) — **register structures**:
  `_jdspro.h` defines the map: SEN @`0x2800_8000..0x2800_FFFF`, SRO @`0x2800_8000+0x8000`,
  B2B @`0x2841_0000`, IMG_PIPE[3] @`0x2840_0000..0x286F_FFFF` (step 0x200000), STAT @`0x2886_0000`,
  PAS @`0x2886_8000` (the structures `io_sen_top_apb`, `io_sro_top_apb`, `io_b2b_top_apb`,
  `io_stat_top_apb`, `io_pas_top_apb`); separate blocks: aeawb, af_global/main/win/hs/vs, hist, dpc,
  lnr, lvds, mpic, elf, buz (dehaze, LUTs).
- `MILB_API/MILB_Header/include/Image/`: `__jdsiip4b_*` (IIP: ram/lut/histgram/pixfmttbl/uinftbl),
  `__jdsdisp_dcore/lch/grch/dsi/hdmi` (the display jdsdisp3a), `__jdsltm1a_*` (LTM: ltm/map/rbk/sram),
  `__fb2r6a.h`/`__fr2y6a.h` (B2R/R2Y), `__jdsrdma_core_reg.h/__jdsrdma_top_reg.h` (RDMA),
  `__jdsshdr_tbl.h`, `__jdsmxic_tbl.h`; plus `jdsjp7.h` (JPEG), `jdsme.h` (motion est).
- `MILB_API/include/im_*.h` — API wrappers: im_iip(+param), im_b2r, im_bmh, im_cnr, im_disp, im_jpeg,
  im_ltm, im_me, im_mipi, im_mxic, im_r2y, im_raw, im_rdma, im_shdr, im_xch, im_hdmi, im_pro.
- `basefw/fj/movie/h264/` — the **H.264 codec "RIBERY"** (a Fujitsu IP): `h264_ribery.c` (3732 lines) —
  a FIFO-level driver: the VRAW empty FIFO (an encode channel, Y-vectors, PTS/DTS), the VCPB empty FIFO
  (decode), multichannel `RB_MULTI_ENC_CH_NUM`, a watchdog; `h264_if_record.c/h264_if_play_api.c` —
  record/play APIs. No direct MMIO addresses — access via FIFO mailboxes and a library.
- `basefw/fj/movie/h265/` — the **H.265 codec "WAVE"** (the Chips&Media VPU API: vpuapi.h/vdi.h,
  `CO_PMU_ON`, the upload of the codec firmware: `code.addr_ch0 = 0x7c000000`, ch1 `0xdee00000`,
  `vdi_allocate_dma_memory` with the phys addresses 0x7c700000/0xdf500000) + "SIRIUS" (h265_sirius.c).
- `basefw/fj/imgproc/still/` — the still pipeline (still_iip.c: the Y_G/Cb_B/Cr_R planes
  @0x20000000/0x21000000/0x22000000 — these are MEMORY plane addresses, not registers), `jpgepc/`
  (the JPEG EPC encoder).
- `target/cpu_tkernel/media_meta/mp4/` — MP4 demux/mux (mp4_common.c) — the MOV container is written on
  the RTOS side.
- `basefw/include/fj_*.h` — the top-level API of the RTOS camera: fj_still, fj_media, fj_playback,
  fj_disp, fj_iip_resource(+common), fj_iq, fj_param, fj_formatter, fj_decoder/fj_encoder (audio),
  fj_ae/af/awb.

**Linux-side Multimedia Server** (`app/m10v_multimedia_server`, = `killsmm_m10v_multimedia_server`):
[CODE] the architecture "the RTOS does sensor→ISP→encoder, Linux receives the streams via IPCU":
- `include/ipcu_stream.h` — the pipeline configuration contract: IPCU_STREAM_SENDID 6 / ACKID 7; the
  parameters listed: MOV_EN, MOV_H264_0/1_*, MOV_H265_* (TIMELAPSE/SLOWMOTION),
  H264_0/1_SIZE/FPS/BITRATE/MAX_TIME, H265_*, SENSOR_NUM, YUV_LAYOUT, VIEW_FPS,
  FACEDETECTION/PERSONDETECTION, DOL_EN, RAW_SELECT, ZOOM_*, MIRROR_FLIP, ROTATE, LDC_MODE,
  OP_3DNR_MODE, OP_EIS_MODE, OP_IPU_MODE — **the complete list of the knobs of the sensor→ISP→encoder
  pipeline on the M10V family**.
- `ipcu555_framed_source.cpp` — a frame = an SEI prefix + a NALU
  (`memmove(frame_buffer, sei, sei_size); memmove(…+sei_size, addr, size)`).
- `media_recorder.cpp` — FFmpeg `start_record(AVCodecID…, "default.mp4")` — **MOV/MP4 muxing on the
  Linux side via FFmpeg**.
- `live555_server/rtsp_streamer/jpeg_capture/raw_img_capture` — RTSP/JPEG/RAW/YUV output.
- `killsmm_m10v_qt_host_controller` — a Qt host controlling the camera over HTTP (a thin client of this
  server).

Compatibility with the Z50: **the jds* register names/structures are direct candidates for comparison
with the Z50 IMP model** (our IMP model: units 0x20380000+n*0x40000, tiles, +0x48 W<<16|H etc. —
see §B).

### 2.3 Other M-10V repositories (briefly, by files)

- `linux-mainline-milbeaut\` (10 files, no .git) — mainline drivers: clk-milbeaut.c (the M10V CCU
  @0x1d021000), milbeaut-xdmac/hdmac, milbeaut_usio (UART/SPI), sdhci-milbeaut, timer, platsmp,
  milbeaut-m10v.dtsi/-evb.dts, uniphier-sd.c. Few registers, but this is **upstream-quality descriptions
  of the M-10V clocks/timers/UART/SD** — ready-made models for a QEMU machine of the M-10V family.
- `zhaoo_m10v\` (2433) — a web workbench of the Ricoh GR III/IIIx/IV firmware (M-10V!): a Python parser
  of the update containers (`m10v_core/codec/container.py` — the container fields, an additive sum32
  checksum, a 6×u32 footer; `frames.py` — a decoder of literal/back-reference frames). It does not touch
  the pipeline.
- `killsmm_m10v_multimedia_server\` / `killsmm_m10v_qt_host_controller\` — the same as app/ in m10v_mono
  (see §2.2) and the Qt host (HTTP control).
- `GITHUB-M10V-ARMV7-2026-11-22-RU.md` (document not included) — an earlier triage (dw3-sn glue USB
  0x1B110280, EXS/reset 0x1B110000, RAM_PD bits) — consistent with the code read; the same document
  notes that the Z50 EXS is shifted (0x04280000) — confirming "the same SDK, a different base map".
- `m10v_ca7_rtos\` (no .git) — the same family as ca7_rtos in m10v_mono, but fuller: there is
  `target/cpu_tkernel/media_meta/mp4` (MP4 demux/mux — mp4_common.c), `basefw/fj/movie/h264|/h265`
  (RIBERY/WAVE — see §2.2), `ip/fj_ip` (IQBin, ImageTuning, PDAF, gpu, panorama), `ip/3rd_ip`
  (EIS, FaceDetection, PersonDetection, StillHDR, ahip), `basefw/fj/imgproc/still|jpgepc`,
  `if_tkernel/tk_usercustom` (the T-Kernel glue: TKernel_id.h, interrupt_set.h).
  **There are no direct MMIO addresses of the codecs in these files** — H.264 via FIFO structures,
  H.265 via the C&M vpuapi; the register layer is hidden behind a library.

---

## 3. GoPro (GP1 = SC2000A; GP2 is a different one, 64-bit)

- `hypoxic_gopro-HERO7\` (39 files) — [CODE/DOC] dumps of a live camera:
  - `rtos_tasks` — **the list of the RTOS tasks of the SC2000A ISP pipeline**:
    SEN_INT/SEN_VD/SEN_HD/SEN_IF0..IF3, SRO1/SRO2_VD/HD, B2B1/B2B2_VD/HD/INT, STAT_INT,
    PAS_VD/PAS_HD/PAS_INT, B2R_INT, LTM_RBK/MAP/LTM, R2Y_INT, CNR_OTF, H265SRCN, CAP_CTRL, SYNCCTRL,
    CACHE0-2, PMU0-2 — **a complete match of the unit names with the jdspro headers from m10v_mono**
    (SEN/SRO/B2B/STAT/PAS, im_b2r, im_ltm, im_r2y, im_cnr). This confirms: the GoPro RTOS pipeline =
    the same PRO pipeline as described in the SDK headers.
  - `device-tree/h7/fdt_h7` — the DTB of a live HERO7: "Socionext SC2000A EVB w/ RTOS VBD", the nodes
    ipcu/vblk-rtos/shared-commem/disp-addr; `memmap working` — the RAM region addresses of the RTOS
    (0xA7-0x50…).
  - `dmesg`, `cmdline`, `emmc_partitions`, `mcu gpio defines` — the periphery.
- `hypoxic_GP2-linux-4.19.124\` (60 895) — the HERO10 kernel (GP2 "Kongs", armv8). It contains the
  mainline set of the 4.19 milbeaut drivers
  (clk/timer/xdmac/hdmac/i2c/sdhci/pinctrl/pci/reset/mfd/noc/platform: milbeaut_exsint,
  milbeaut_misctop, cclogic) + the DTS `milbeaut-m10v-bsp_evb.dts`. **There are NO video/ISP/codec
  drivers in the Linux part** — the pipeline is on the RTOS core. For the Z50 only the as-is mainline
  drivers are useful.
- `GoPro-Research\` — a HERO10 dmesg + 12 DTS files of the "Kongs"/"Boilers" boards (armv8, banzai_dt) —
  GP2, not Milbeaut.
- `23202_goprofw\` — the format of the GP firmware container (docs/01-container-format.md,
  partitions.csv, settings).
- `ADCDS_gopro-root\`, `KonradIT_gopro-firmware-archive\`, `hypoxic_m16c-interface\` — root/a firmware
  archive/an M16C MCU interface — unrelated to the pipeline.
- Conclusion on GoPro: **there is no emulator; the main value is the live confirmation of the SC2000A
  pipeline (rtos_tasks + fdt) and the fact that "Linux does not see the ISP"** — exactly as on the Z50.

---

## 4. Others on Milbeaut/T-Kernel/other cameras (briefly)

- `flatpanda_om-emu\` (522) — [CODE] **the best full camera-UI emulator in the sample**: the Olympus
  OM-1 (MN10300/AM33) in JavaScript: CPU emulation + an interrupt controller, timers, an OSD engine, a
  VSC compositor, an SCPU interface; it runs **the firmware's own µITRON kernel, GUI and camera
  application**; the sensor/autofocus/recording are NOT modelled — named stand-ins (S-SCENE — a
  synthetic scene on live view, S-CARD); 18 bodies work (start, S1/S2, menu, playback, the card FS —
  the firmware writes files itself via its own REC_FILE); patch overlays (`--patch`), headless sessions
  (`session.mjs`), a debug API. **Not a complete system emulator: the firmware does not boot from reset,
  a harness task kick-starts it**. For the Z50: an architectural example of "stand-in + harness task +
  patch overlay", and a confirmation that even in such an emulator the sensor→ISP→encoder pipeline
  remains a stand-in.
- `Meghnus_oly-truepic-harness\` (73) — a test harness around the same Olympus emulator (checking mods
  with negative controls before the camera).
- `xulfr_om-firmware-atlas\` (785) — a catalogue/atlas of Olympus research, no emulation code.
- `charlatanshost_fp-codec-lab\` (22) — [CODE] **a map of the Sigma fp video driver** (one Cortex-A7):
  the codec window `0xC0700000..0xC0730000` (offsets 0x300Cxxx), 12 modes (the table `C070D858`:
  UHD = mode 5, FHD 29.97/119.88 = 5, the other FHD = 0), the mailbox commands 0x2001 (encode)/
  0x4001 (decode), the HEVC modes 8-11 = mirrors of AVC 0/1/5/6 (+ the flag `300C03F8.bit0`), a 0x104-byte
  session descriptor, encoder bank tables; "HEVC without a muxer in the firmware"; a W/R regmap file by
  functions. For the Z50 — an example of what a codec driver layer looks like (SDK → mode → OPEN/SETUP →
  status); the IP is not identified as Milbeaut.
- `lachgil_sigma-fp-lab\` (138), `wjhrdy_fpl-modkit\` (55),
  `gueipul_--_sigma-fp-l-opengate-cinemod\` (13) — RAM mods of the SIGMA fp/fp L (the fpSup ecosystem),
  running one's own code from the SD card; no emulation.
- `fujihack_fujihack\` (109) — Fujifilm (not Milbeaut): script autostart, firmware injection.
- `trolldbois_theta\` (10) — Jupyter notebooks: a crypto attack on the Theta keys (bitgen), the pipeline
  untouched.
- `tron-forum_mtk3_bsp`, `mtk3_bsp2`, `tkernel_2/3`, `t2ex`, `mtkernel_3`, `Ninals-GitHub_TRON`,
  `jr4qpv_rtk_kernel`, `tkernel` — µT-Kernel 3.0 / T-Kernel 2/3 BSPs for STM32/Renesas RZ/Raspberry Pi
  etc.: **mentions of Milbeaut/MB86/SC2000/Socionext — 0 files** (checked over the ls-files of all
  nine). Useful only as a reference of the T-Kernel contracts (tk_usercustom), which in the Milbeaut
  world is implemented in `m10v_ca7_rtos/target/if_tkernel/tk_usercustom`.
- `iampaulc_open-camera-firmware\` (13) — unpackers of UPD/.DAT/.bin (Lumix/Leica/Fujifilm/Nikon
  XOR+nkpack).
- `waiw18_video-to-camera-mov\` (71) — a "PC video → camera-playable MOV" converter, verified on the
  Nikon Z5II: 1080p59.94, H.265, PCM24 — **a ready set of the Nikon requirements for MOV** (the frame
  format, timings, audio) for our MOV writer.
- `overscanindustries_koma\` (484) — an Olympus mod tool (Koma), no emulation.
- `FreexFox_project-arcoiris\` (48) — custom firmware of the Nikon D300s (not our pipeline).
- `knowXD_--_nex7-firmware-research\` (287) — NEX-7 (CXD4132, 3×ARM11): JPEG-qscale patches, a recording
  limit; "the video bitrate was not broken through (4 sets of patches, zero effect)" — no emulation.
- `PrintStructor_--_sony-cxd90014-swd-recovery\` (91) — SWD recovery of the a5000/a7rii (hardware).
- `Lost-week-1025_CXD90057-CST\` (38) — the "CRC-Shell-Check" of BIONZ XR: the update verification
  mechanism (the R0-R4 ladder, a WBI snapshot header) — firmware format/protection, unrelated to the
  pipeline.
- `DavidBuchanan314_--_ILCE-7M4-RE\` (83) — BootROM dumps of the CXD90057 Mira / CXD90058 Cetus /
  CXD90201 Argos, serial boot + a fastboot payload, AES-XTS keys of eMMC; the A7M4 memory map (a main AP
  64-bit: System RAM 0x400000000, UART @0xf1000000+, SPACC @0xf7fc0000, eSRAM 0xfe000000,
  BootROM 0xffff0000).
- `DavidBuchanan314_--_Sony-ILCE-7M4-Linux\` — the A7M4 GPL kernel (AArch64):
  `drivers/udif/mach-cxd900xx` (platform.c 605 lines; the reg headers regs-clk/ddrc/gpio/octrl/scu/smc/
  srst/wdt), elpspacc (SPACC crypto). **No video/ISP/codec drivers** (like all Sony GPL releases).
- `arcanelantern_*` (9 folders of open-gate tests, 20-371 files) — [CODE] mods+helpers; the emulation —
  **targeted Unicorn scripts** to check firmware functions against an "image + RAM dumps" model
  (the example `arcanelantern_a6700-open-gate-test\contrib\real57-og57n32\emu.py`: Unicorn ARM64,
  cpapp-b.bin + page-by-page camera dumps, a PT_LOAD loading, a call of the recording function). This is
  "function-level emulation for patch testing", not a camera emulator.
- `soralis0912_--_sony-a7cii-open-gate-test\` (105) — RAM studies of the a7cii sensor tables
  (SENSOR_TABLE/geometry/output-sizes JSON + locate_*.py scripts) — data on the readout modes.
- `RebornTGW_--_Sony-Open-Gate-Lab\` (105) — a PTP/SDIO toolkit, a RAM-only open gate; the sensor+encoder
  tables of 3840×2560 statically annotated; no emulation.
- `Jimmy6Smiles_--_Sony-Alpha-Research\` (12), `1219864497a-tech_A7R3A-Expanded-Menu-P5\` (94),
  `Itinerary200_a7m4-lut\`, `Hearts-Ace_--_sony-a7r5-custom-firmware\`,
  `leogenot_--_sony-a7m4-custom-firmware-open-gate\`, `Erlla_--_sony-a7m4-custom-firmware\`,
  `matheusbgodoi_--_sony-a6700-open-suite\`, `Kagander_a6000-Mods\`, `RafalB82_sony-a6000-re\` (61),
  `3376135811-prog_A7R3-BionzX-cRAW-Research\` (10) — reverse/mods without emulation. Separate pipeline
  data:
  - `RafalB82_sony-a6000-re\docs\en\06-av-dsp-scenario.md`: **the H.264 codec on the a6000 is the SA-DSP
    firmware** (a sabin container `aa 0a 13 91`): `sa_avce_performance_zma.bin` = SA_ZM_AVCEP,
    `sa_avce_quality_zma` = AVCEQ, `AVCEPP`, the decoders AVCDP/AVCDC; SPICA = the main ISP block;
    LFNR = noise reduction; FRC2 = frame-rate converter. Conclusion: at Sony, H.264 is a programmable
    DSP pipeline.
  - `3376135811...\docs\04-06`: **the BIONZ X capture register layer**: SGC0 `0xfc0a1220..`,
    SLVS0 `0xfc0a130c/1320`, AIF0 `0xfc0a1404/1420/143c` (the active window W×H), BIN `0xfc0a1800/1834`,
    SYNC0 `0xfc0ad604/1620`, TG `0xfc0a7014..7064` (the ADC data type 12/14 bit), the CamRdc base
    `0xfc098000/0xfc02b000/0xfc0a9000/0xfc0ac000` + `0x200+(ch<<7)`, lcut/rcut +0x20/+0x24 (a multiple
    of 8 px), a 5-segment compression curve +0x28..+0x44; a 32-byte port descriptor
    `u16[16] {total_w, x0, y0, port_w, port_h, flags…}`, a 3D-DMA with an automatic ring wrap
    (outer_repeat 0xffff).
  - `19h_ida-uniphier-ipp\` (82) — a disassembler/IDA module of the "ipp" architecture (an Instruction
    Parallel Processor, e_machine 0x1040, Panasonic UniPhier) — Socionext relatives, but unrelated to
    the Milbeaut IMP; a tool, not data.
- `soralis0912_MB8AC031-CFW\` (137) — **a correction to the input data**: this is not the Sony a6000,
  but a homemade firmware of USB TV tuners on the Fujitsu/Socionext **MB8AC031** (an FR30 core + aux +
  ARM): there is a Python **emulator of the FR core** (tests/test_frq1.py) and an environment model;
  unrelated to cameras, but it demonstrates emulating the Milbeaut family in Python.
- `t2r05_fx30-senser-map\` (158) — the FX30 (a live camera): the service USB mode, hidden modes, the
  open gate 6.00/6.01 (25p/50p AVC, HEVC Main10 50p 45/150 Mbps, the sensor 5952×3968 → 3840×2560 =
  1.55× supersampling); no emulation, the codec data — the profile of the output MP4.
- `Lincan19540_--_fx30-firmware-research\` (478) — **the A7C II in QEMU (the chocotan/a7c2-qemu
  archive)**: `qemu\code\source\qemu-sony-native.patch` (30 KB, 11 files): the `virt` machine (ARM64) +
  the aliases GIC→0xf13a1000/0xf13a2000, UART→0xf1000000, 4×`sony-hwtimer` @0xf1042000+i*0x1000
  (IRQ 200+i), `sony-spacc-stub` @0xF7FC0000, the catch-all `sony-cxd-bus-stub` @0xF0000000, the input
  `sony-ui-input.c` (host keys → chardev → a guest queue); `qemu-sony-usb.patch` — a sysbus-xHCI.
  Method: **WBI warm-resume** — the firmware starts from a "warm" snapshot (pages/tables from a stage of
  a real camera). Status (qemu/README.md, 2026-10-28): **a boot and a 640×480 picture with the native
  renderer, the menu works**; the first setup falls into a "system error" on the date screen.
  The docs `docs/tech/10-media-frontier.md` and `11-imaging-frontier.md` — **an exact description of
  where the video pipeline stalls**: "the shooting page is drawn, the viewfinder area is black"; JPEG
  encoding (`sdf_encode_jpeg`: a descriptor +0x20 PA, +0x28 len, +0x30/+0x32 W/H; DMM SID 0x0061003c),
  still encoding (`mc_still_enc_encode_frame`, the queue 0x8057060a, cmd 2003:010e, a response +0x10
  status/+0x18 8B), **movie**: `Codec::EncOpen` → the queue 0x8055001f (InfraAvbbcIf, not an executor),
  "EncOpen success ≠ encoded"; a software MP4 muxer found in the firmware; **not a single valid JPG/MP4
  from the original firmware was obtained**; the LIRO frame pairing: the queues
  0x8280074d/0x9088076b/0x8280084d (a descriptor 0x1003, 36 B)/0x8280084e, the completion 0x8288076c
  (0x6003/0x6005), the HOSDAP02 container = a 128B header + 24930 B of metadata + 614400 B
  (640×480 RGBA4444). The SD backend contract `rm-file-device.c`: the signature `55 aa`, 512B sectors,
  BPB == length/512.

---

## A. How Sony is emulated — summary

1. **There is no fully functional "switch it on and it works" Sony camera emulator in the sources.**
   The two closest levels:
   - **ZV-E10 / a6400 (CXD90045, ARMv7): QEMU machines with real device models** (cokeenet_zve10-qemu on
     top of someone else's `hw/arm/bionz.c`; ivica00 `bionz-x-research\qemu-a6400\qemu-overlay\` — a
     self-contained overlay with capture/display/GPU models). The firmware boots to the application; both
     projects stop at av-cam (step 26 / a queue with no receiver). The a6400 display is brought to a
     YUV+OSD composition into the QEMU console; the capture is a synthetic Y8 through a real DMA contract.
   - **A7C II (ARM64): a `virt` machine + aliases + WBI warm-resume** (Lincan19540 fx30 / chocotan
     a7c2-qemu): the firmware "wakes up" from a snapshot, draws the native 640×480 menu; recording was
     not reached — `11-imaging-frontier.md` documents that there are no valid JPG/MP4 from anyone.
2. **The common recipe of all three**: (a) do not emulate the whole SoC, close **the specific
   expectations of the drivers** (const-reg stubs, RF/Z0 rules from logs, "do not invent values");
   (b) **input via the host** (chardev → a guest queue; the ADC ladders of the buttons via an emulated
   DAC); (c) **the display via a DMA model into the QEMU console** (VPH/AIF ch51-58; VIP/CPYFB; ramfb);
   (d) replace the sensor→ISP→encoder pipelines with **stand-ins** instead of modelling — and it is
   exactly here that everyone stops.
3. **Unicorn emulation** (arcanelantern): calling individual firmware functions against an image+dumps —
   for patch testing, not for a camera.
4. **Olympus om-emu** — the only "UI-complete" emulator (18 bodies, µITRON+GUI natively, a card FS),
   also with a stand-in sensor and a harness start instead of a reset.
5. **Conclusion for the Z50**: our QEMU machine of the Z50 (with a boot chain and models) has already
   passed the stage at which the Sony projects are stuck (they do not have even a stable display/input).
   None of them emulated the encoder/recording — there is no direct code anywhere in the sources of "how
   to encode and write a MOV".

## B. Milbeaut hardware data we are missing (block → source → what is known → match with the Z50)

| Z50 block | Data source | What is known [CODE] | Match with the Z50 |
|---|---|---|---|
| **Sensor capture (SLVS/LVDS/MIPI, TG)** | `m10v_mono\...\MILB_Header\include\Image\PRO\__jdspro_*.h` (60 files, the structures `io_sen_top_apb` etc.); `im_pro.h` (SEN: SLVS/LVDS/MIPI-D-PHY/MIPI-C-PHY, 7 IRQ, 11840×8960); the GoPro `rtos_tasks` (SEN_IF0-3/SEN_VD/SEN_HD) | the complete register structures of the SC2000 SEN block @0x28008000+; the LVDS/MPIC/ELF/BUZ/DPC macros | the unit names match the RTOS pipeline of the family; the Z50 base is different (to be checked against the firmware decompilation of services/capture) |
| **ISP pipe (SRO/B2B/STAT/PAS)** | the same place (`__jdspro_sro/b2b/stat/pas_top_apb.h`, aeawb, af_*, hist); `m10v_ca7_rtos\ip\fj_ip\IQBin|ImageTuning|PDAF` | the map: SRO @0x28008000+, B2B @0x28410000, IMG_PIPE[3] @0x28400000 step 0x200000, STAT @0x28860000, PAS @0x28868000 | our IMP (0x20380000, units +0x40000, tiles) is another layer of the same pipe; an offset-to-offset mapping has not been made in any source |
| **B2R / R2Y / LTM / CNR (colour→YUV, tone map, noise reduction)** | `__fb2r6a.h`, `__fr2y6a.h`, `__jdsltm1a_*`, `im_cnr.h`, `im_b2r.h`, `im_r2y.h`, `im_ltm.h`; the GoPro `B2R_INT/LTM_*/R2Y_INT/CNR_OTF` | register headers + SRAM tables; an RTOS task per stage | the names = the tasks of the Z50 family; the Z50 registers exist nowhere |
| **H.264 encoder (our 0x24070000)** | `m10v_ca7_rtos\...\movie\h264\` (RIBERY): h264_ribery.c 3732 lines — the VRAW/VCPB FIFO contract, multichannel, WDT; h264_if_record.c | the record/play APIs, the FIFO structures, PTS/DTS, Y-vectors; the MMIO is hidden behind a library | in the Z50 decompilation (INDEX.csv) there are NO ribery/h264 symbols (0 occurrences; `codec` — 1: services/storage/family1_status_codec) — the IP kinship is not proven; the FIFO model can be matched against our `Z50_LAB_UNMODELED read 0x240704f0` |
| **H.265 encoder** | `m10v_ca7_rtos\...\movie\h265\` (WAVE, the C&M vpuapi/vdi; the firmware @0x7c000000/0xdee00000; the SR "Sirius") | the APIs + maps of the YC DMA banks | the Z50 does not write H.265 (the Z5II does); for reference |
| **MP4/MOV RTOS muxer** | `m10v_ca7_rtos\...\media_meta\mp4\` (mp4_common.c, demux/mux/include) | the skeleton of a muxer on the RTOS side | the Z50 muxer is also on the firmware side — our encoder model can verify the box order |
| **Display (our 0x20140000/0x20144000)** | `m10v_mono\...\drivers\video\fbdev\socionext\disp8m-fb.c|disp8m-dpi.c|f_hdmi_tx14.c|fdb.c`; `mb86s27.dtsi`: the CRTC "jdsdisp2b" APB @0x200f0000 + AHB @0x24000000, IRQ 76/77; DPI @0x20000000; HDMI @0x2c018000 | the full Linux disp8m driver: the registers APB_OSD_GRIPO/OUT_FODATA/OUT_BLANKDT, an ioremap 0x18000000, the fdb bus | **directly in our range** (0x200xxxxx/0x24000000) — the closest source on the Z50 display registers |
| **IPCU (Linux↔RTOS, our "SAPP" link)** | `drivers\sniipcu\` + `drivers\mailbox\f_ipcu.c|snrtos_ipcu.c` + `include\soc\mlb\ipcu.h` + uapi; `m10v_multimedia_server` (IPCU555, SENDID 6/ACKID 7, a frame = SEI+NALU) | the full channel contract + **the list of the pipeline knobs** (ipcu_stream.h: RES/FPS/BITRATE/GOP/3DNR/EIS/LDC/ZOOM…) | the Z50 uses the same scheme "the RTOS encodes → Linux writes"; the Z50 channel is its own, but the parameter set is applicable |
| **EXS/clocks/resets** | `drivers\reset\reset-exstop.c`, `drivers\clk\clk-m8m.c`, `pm_domains.c` (EXS 0x1B110000, the RAM_PD bits, CLKSTOP "2=run") | recipes for enabling the peripherals | the Z50 EXS is shifted (0x04280000), the logic is the same — already partly in our emulator |
| **USB (a known block)** | `drivers\usb\dwc3\dwc3-sn.c` (the glue 0x1B110280, RAM_PD 0x1B110040 bit7) | glue registers, the enabling order | confirmed earlier (doc 40 — document not included: the same block) |

**What exists nowhere** (searched: `git ls-files` + a grep over all the listed repos): the MMIO registers
of the Milbeaut H.264 encoder (RIBERY/WAVE are hidden behind libraries); the IMP/SRO registers of the
Nikon variant specifically (0x2038xxxx); the frame/channel descriptors of the Z50 drivers; a codec
emulator; FDT/dumps of a real Z50; the complete ma1co QEMU fork (bionz.c/bionz_vip.c) — only patches on
top of it.

---

## C. What to take into our Z50 emulator (ranked, with effort estimates)

1. **The jds*/im_* register headers of the SC2000** (`m10v_mono\ca7_rtos\...\MILB_Header\include\`) —
   the skeleton of the register models of capture/ISP: SEN/SRO/B2B/STAT/PAS + LUT/SRAM tables.
   Work: match the offset maps against the writes of the Z50 drivers (the firewere services/capture,
   INDEX.csv; the modules `services/capture` — 4388 functions, `services/movie` — 1448, `drivers/tg` —
   635). Estimate: days; a high effect for the IMP model (currently "registers without pixels").
2. **The a6400 capture model pattern**
   (`bionz-x-research\qemu-a6400\qemu-overlay\hw\misc\cxd90045_cam.c`, 921 lines, GPL-2.0) — a sync
   generator + frame interrupts + a DMA writer of Y8 into guest memory via guest descriptors
   (address+stride from the registers) + AE statistics 8×5. Port to the Z50 capture block (addresses/
   IRQs from the firmware). Estimate: 1-2 days of adaptation.
3. **The Linux↔RTOS contract** (`m10v_multimedia_server\include\ipcu_stream.h` +
   `ipcu555_framed_source.cpp`) — the list of the pipeline knobs (RES/FPS/BITRATE/GOP/3DNR/EIS/LDC/ZOOM)
   and the "SEI+NALU" frame format. Compare with the Z50 knobs; our emulator must answer in this format.
   Estimate: a day of comparison + hours of edits.
4. **The FIFO architecture of the RIBERY codec** (`m10v_ca7_rtos\...\h264\h264_ribery.c`) — if the Z50
   encoder is of the same family, build the model as a FIFO mailbox (VRAW in, VCPB out, PTS/DTS,
   multichannel), not a register one. Kinship check: in the firewere INDEX find the functions reading
   0x2407xxxx. Estimate: 0.5-1 day to check; the encoder model itself — weeks (the largest item).
5. **The Nikon MOV requirements** (`waiw18_video-to-camera-mov\`): the exact parameters of a
   camera-playable MOV (1080p59.94, H.265, PCM24; a software encoder) — a validator of our MOV.
   Estimate: hours.
6. **The VPH display pattern of the a6400** (`hw\misc\cxd90014_vph.c`) — the DMA channels
   (address/bytes-per-line/pitch) + a vsync timer + a composition into the QEMU console; we already have
   a display — use it to verify the geometry. Estimate: hours.
7. **Tooling tricks**: const-reg stubs and WBI loading (cokeenet bionz.patch), RF/Z0 rules from logs
   (cxd90045_camcore.c), lowmem-abort (sony_a6400.c), headless sessions/patch overlays (om-emu
   session.mjs), the principle "do not invent values" (the bionz-x evidence docs).
8. **Not to take**: the Sony addresses 0xF0-0xFC (a different family), the Sony ISP coefficients
   (spica_musashi taps, the S-Log tables), the ipp disassembler (a different ISA), the Sigma fp
   0xC07xxxxx (an unrelated window).

**Summary on the main question**: a ready-made "sensor→ISP→encoder→MOV" model exists neither at Sony
(ZV-E10, a6400, A7C II — all stopped before recording), nor in the GoPro/Milbeaut family (no pipeline
emulation at all), nor at Olympus (a stand-in sensor). But for our pipeline it is realistic to take:
(1) the register skeleton of the Milbeaut ISP (the jds* headers of the SC2000), (2) the working pattern
of DMA models with guest descriptors (the a6400 overlay), (3) the RTOS→Linux contract "SEI+NALU + knobs"
(multimedia_server), (4) the FIFO model of the RIBERY codec + the RTOS MP4 muxer (m10v_ca7_rtos),
(5) the Nikon requirements for MOV (waiw18). The main gap — the registers of the H.264 encoder of the
Z50 specifically (0x2407xxxx): they exist in no source, only in our decompilation.

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
