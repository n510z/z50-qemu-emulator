# INVENTORY — complete census of the 247 folders of `<workspace>\mv10\sources\` (sub-investigation E1, 2026-12-04)

[Русская версия](E1-INVENTORY.ru.md)

> Archival document. Original: C:\tmp\z50-r3\work\e1-inventory\, 2026-12-04.

Question: do the downloaded repositories contain an emulator, or data that would make the pipeline
**sensor → ISP → encoder → MOV** work in the Nikon Z50 emulator. The answer is based on files, not on names.
Evidence classes: [CODE] — a file/code was read (path given), [DOC] — README only, [UNI] — executed by the
emulator's author, [CAM] — shot on the camera, [DOC+UNI] — stated in the README and executed by the emulator's
author, [DOC+CODE] — stated in a description and read in the code, [CODE-MODS] — code of firmware mods,
[DATA] — data/fragments, [DOC/CODE] — description and code.

## 1. Method

1. Top-level listing: 247 entries, of which 4 are `.md` files (not folders), 243 folders.
2. `.git` is present in 232 folders → for each, `git -C <folder> ls-files` (index only) → local listings
   `<tmp>\z50-r3\work\e1-inventory\lists\<name>.txt` (218 993 lines in total). No recursive scans of Z: were
   performed.
3. 11 folders without `.git` — level-by-level `ls` (1–2 levels), listings in the same place.
4. Analysis of the local listings only: Python (`-I -B -X utf8`), scripts `analyze.py`, `gen_csv.py` — 30
   keywords over file names (qemu, unicorn, emu, ghidra, h264, h265, enc, vpu, codec, dec, isp, iip, imp,
   capture, sensor, csi, mipi, slvs, dma, scaler, mov, mp4, mux, exfat, fat, sdhci, lcd, disp, mcu, btn, dts,
   kbuild…), camera/SoC — from the READMEs (first ~120 lines, 58 folders, `readmes.txt`) and from file names.
5. Inspection of the emulator folders: `ls` of specific `qemu/` directories with file sizes
   (`model-dirs.txt`) — names and sizes of the device models [CODE]. Parsing the C files themselves is the
   task of E2a/E2b/E3; this document is only an inventory.
6. Checkout state: nfiles=0 in the index → "tree only"; a sample of 3 files written to disk →
   tree-only/partial (`checkout-state.txt`).

## 2. Summary by type

| Type | Count | Note |
|---|---|---|
| Emulators (QEMU/Unicorn/proprietary emulation core) | 36 | incl. 30 pure emulators, 6 "emulator+reverse/mod" |
| Firmware mods (camera-side) | ~75 | WonderLantern Z30/Z50/Z5, the Fenestra family, Ricoh GR, Sony open-gate etc. |
| Reverse analysis (Ghidra/notes/dumps) | ~45 | Z5II containers, K10D, Hasselblad, Leica, Coolpix etc. |
| BSP/kernels (Linux GPL, RTOS T-Kernel) | 17 | Sony A7M4, GoPro GP2, GR III/IV, Milbeaut mainline/mono, T-Kernel |
| Tools/data/documents | ~70 | unpackers, converters, dumps, protocols |
| Empty / tree only | 7 | 1 empty git + 6 tree-only |
| `.md` files (not folders) | 4 | results of earlier searches |

State: full checkout 225; tree only 6; empty git 1; non-git (ls-inspected) 11; files 4.
Tree-only: `PacoZhou1_--_Open-Hasselblad`, `gopro_OpenGoPro`, `i-am-shodan_PHDK`, `keowu_--_sjcam`,
`scanfsec_--_cim-diffs-public`, `scanfsec_--_hasselblad-x-unleashed`. Empty: `Thresher1861_NikonAIControl`.

## 3. Emulator table (score — suitability for the Z50 pipeline)

| Folder | Camera/SoC | What it models (main files, sizes) [CODE] | Score |
|---|---|---|---|
| `abaeyens_qemu-expeed` | Z6II, EXPEED 6 | register-level models `qemu/expeed6_h264.c` 17.6K (H.264), `iip_model.c` 30K (ISP), `mipu_model.c` 19.5K (MIPU video codec), `jpeg_model.c`, `sensor_model.c`, `z6ii_sensor.c`, `fe_model.c`, `expeed6_disp.c`, NOR/SD/NVMe | **5** |
| `new-Beginner_z62-qemu` | Z6II C1.70 | CaptureWork backend with real DMA (13 DMA/13 ACK), ISP statistics, software video H.264/MP4 640×424, FAT object map; r110+Fenestra r19 | **5** |
| `WonderLantern_zr-qemu` | ZR C1.11, EXPEED 7 | `nikon-z9-lab.c` 1.14M, `nikon-z9-wave5.h` 39K (encoder), `nikon-he-forward.inc`+`he-runtime.cpp` (HE/HE★ RAW), sensor-fifo/capture-pool, NV16, NVMe/exFAT; **recording of 2×30 s of 4K HEVC Main10 and 6K R3D verified** [DOC+UNI] | **5** |
| `WonderLantern_z9-qemu` | Z9 C5.32 | the same board set + `nikon-z9-video-raw.h` 36K, pcie/NVMe; full Bayer→NV16→Wave5→file | **5** |
| `WonderLantern_z8-qemu` | Z8 C3.11 | `nikon-z8-lab.c` 1.14M, `nikon-z8-wave5.h` 58K, `z8-video-raw.h` 31.6K, lossless/HE, STM32-MCU 125K; bounded Movie recording and playback | **5** |
| `Fly-beep-256_z62_qemu` | Z6II dual EXPEED 6 + STM32F412 | `hw/arm/nikon-z6ii.c` 127K, `nikon-z6ii-devices.h` 216K, `nikon-ex1850-reset.c` 190K, `nikon-z6ii-bayer-qemu.h` 25K, `functional-isp.h`, `ipu2402.c`, HDMI ~120K, slave pipeline | **4** |
| `WonderLantern_z63-qemu` | Z6III (3×A53 RTOS + Linux) | 61 patches: MCU 1.19M, capture models from zr (patch 0049, 733K), TENC/TDEC (0013), JPEG to card (0039), synthetic lens (0057); movie recording not completed | **4** |
| `s3lemming_z9-qemu` | Z9 (P315) | `nikon-z9-lab.c` 1.07M, `wave5` 33.7K, `z9-cxx-isp/packet/ring` (Bayer transport, NR, owners), audio clocks | **4** |
| `YCX81_z8-qemu` | Z8 + Fenestra V71.7 | `nikon-z9-lab.c` 841K, Wave5 H264/HEVC + Live-audio overlays in `experiments/`, exFAT card, MOV Live clips | **4** |
| `ephowe_nikon-z8-halfpress-raw-precapture` | Z8 | `nikon-z8-lab.c` 861K, capture-nv16, owned-raw; half-press → 27 NEF with an audit | **3** |
| `new-Beginner_nikon-z62-qemu` | Z6II/Z7II | `nikon-z72.c` 135K, `z62-lcd.c`, `z62-sensor-config.c`, full controller set; menu + virtual SD work, no pipeline | **3** |
| `xiaoqingfeng0526_z62-qemu-lab` | Z6II/Z7II | patch 525K: pflash NOR `0x10000000`/MAIN `0x10020000`, LCD 1024×682 YYUV422A, GPU FIFO `0x20180000`, CVP (no answer) | **3** |
| `z5-qemu` | Z5 C1.50 | `reference/z5-qemu/qemu/nikon-z5.c` 196K, `functional-isp.h`, `gpu.h`, `isp-pixels.h`; GUI works, `firmware_pipeline=0` | **3** |
| `WonderLantern_z30-qemu` | Z30 C1.20 | `nikon-z30-display.c` 181K, `z30-gpu.h` 28K, `z30-isp.h`+pixels; EXPEED 6 | **3** |
| `cokeenet_zve10-qemu` | Sony ZV-E10 CXD90045 | QEMU boot, eMMC partition map, fastboot rescue; display pipeline not finished | **3** |
| `bionz-x-research` | Sony a6400 (+13 bodies) | QEMU 11.1.3 machine (4×A5, 40 .ko, av-cam LIRO, im.elf) + Unicorn L2/L3; opt-in luma→LCD; no encoder | **3** |
| `Lincan19540_--_fx30-firmware-research` | Sony FX30/A7C II | `qemu-sony-native.patch`+`usb.patch`, 85 scripts; A7C2 boots to the menu; service USB 054C:0336 | **3** |
| `cskx097986_nikon-d5300-firmware-patch` | D5300 EXPEED 4 | `qemu/d5300.c` 84K + `d5300-capture.c.inc` 31.6K + `d5300-jpeg.c.inc` 16K; RAW patch verified on the camera [CAM] | **2** |
| `nightglasses_z7ii-qemu` | Z7II | CaptureWork studies (capture 61, disp 16) — source of ideas for new-Beginner | **2** |
| `tylermcm_WonderLanternZ7` (+`tylermcm_nikon-z7-extensions`) | Z7 C3.80 | `z7-qemu/qemu/nikon-z7-lab.c` 169K, `z7-isp.h`, `z7-gpu.h`; + real LCD mods | **2** |
| `WonderLantern_z7-qemu` = `FenchylFeng_z7-qemu` = `n3therlands_z7-qemu` | Z7 | `nikon-z7-lab.c` 169K, isp/gpu (frozen parent branch) | **2** |
| `Pinksert_D300-emulator-analysis` | D300 (Fujitsu FR, RealOS) | own FR30 emulator in Python (`emu/fr_emu.py`, `fr_itron.py`, `frbox/bexpeed.py`), dump `A3000111.bin` | **2** |
| `flatpanda_om-emu` | Olympus OM (TruePic A53) | HLE emulator, `analysis/olyom-isp-bench`, `docs/hle-gaps/*`, .dis patches | **2** |
| `LuoStickmin_D750/D850/D780-QEMU` | EXPEED 4/5/6 | boot labs: D850 base `0x10020000`, MIDR gate, T-Kernel locate; D780 peripherals `0x04266000` | **1** |
| `xtd1145_z6ii-fw-lab` | Z6II | QEMU 11.1.2 hw/arm + HookPack (17 hooks) + PTP read of `0xC5EFF000`; machine files from the index were not found on disk during inspection | **2** |
| `Anasshlaibi_nikon-zr-opengate-lab` | ZR | does not emulate, but provides the R3D/TICO-RAW format (slices 0xFF20, FxCaptureProfile 144B) | **2** |
| `Penth4x_k10d-firmware-c` | K10D (FR60Lite) | the whole firmware in C + QEMU machine `k10d` (a separate qemu-frn); the codiff method | **2** |
| `FreexFox_project-arcoiris` | D300S | Java emulator + .dtx dumps, live-histogram patches | **1** |
| `z6-qemu-ref` | Z6 | a single file `nikon-z6.c` (reference) | **1** |
| `arcanelantern_*-open-gate-test` (9 folders) | Sony/Fuji | open-gate RAM patches, codec/MP4 parameters | **1–2** |

## 4. An honest answer: is there anywhere a complete sensor → ISP → encoder → MOV pipeline?

**No folder out of the 247 contains a complete native pipeline.** But the chain exists in three disjoint forms:

1. **Functional pipeline (host-side encoding, proven)** — `WonderLantern_zr-qemu` [DOC+UNI]: synthetic Bayer
   (NZ9RAW1 RGGB/u16) → sensor-fifo/capture-pool → NV16/ISP functionality → Wave5 model (host x264/x265) →
   file on a virtual CFexpress/exFAT. 2×30 s of 4K HEVC Main10 **and** 6K R3D verified (frames and containers
   decoded independently). The Z8 variant is bounded Movie with playback. This is "how to get the bytes to a
   file", not registers.
2. **Register-level EXPEED 6 models (our SoC class, but without a proven stream)** — `abaeyens_qemu-expeed`
   `expeed6_h264.c`/`iip_model.c`/`mipu_model.c`/`sensor_model.c` [CODE]; README [DOC]: video recording
   "partially, file has empty frames" — i.e. the register shell is there, the data does not arrive. Address
   match with the Z50 not verified (task E2a).
3. **A register-level Z6II set with real DMA but a software encoder** — `new-Beginner_z62-qemu` [DOC+UNI]:
   CaptureWork DMA backend (13 DMA/13 ACK), ISP statistics, software H.264/MP4; **native encoding and recording
   to card — level D ("not done")** — documented explicitly.

I.e. "sensor→ISP→encoder→MOV" has not been run anywhere inside a single firmware image: either there is a
stream and the encoder is host-side (WonderLantern ZR/Z8/Z9), or there are registers and no stream (abaeyens,
xiaoqingfeng), or everything is software (new-Beginner). **For the Z50 (EXPEED 6) the closest set is
abaeyens_qemu-expeed + Fly-beep-256_z62_qemu + WonderLantern_z30-qemu (the same EXPEED 6 class).**

## 5. Lists by pipeline stage

### (a) Repositories with video encoder models (H.264/H.265/VPU)
- `abaeyens_qemu-expeed` — `expeed6_h264.c` 17.6K [CODE], `mipu_model.c` 19.5K (EXPEED 6!)
- `WonderLantern_zr-qemu` / `z9-qemu` — `nikon-z9-wave5.h` 39K + `nikon-he-forward.inc` 16.5K + `he-runtime.cpp` [CODE]
- `WonderLantern_z8-qemu` — `nikon-z8-wave5.h` 58K, `z8-video-raw.h` 31.6K [CODE]
- `s3lemming_z9-qemu` — `nikon-z9-wave5.h` 33.7K [CODE]
- `YCX81_z8-qemu` — Wave5 H264/HEVC + Live-audio overlays in `experiments/` [CODE]
- `new-Beginner_z62-qemu` — software H.264/MP4 encoder (host) [DOC+UNI]
- `PIPA12344_Fenestra-Z8-C311-source` + `XinmiaoZhao_NikonFirmwarePatch` + `RdWing_z63patch` — H.265/ProRes mods of EXPEED 7 [CODE-MODS]
- `cqkking_ricoh-gr4-4k-mod` — enabling 4K/H.265 on the Milbeaut GR4 [CODE-MODS]
- `knowXD_--_nex7-firmware-research` — h264 fragments of the NEX-7 [DATA]

### (b) Repositories with ISP/capture models
- `abaeyens_qemu-expeed` — `iip_model.c` 30K + `iip_regs.h`, `fe_model.c` (front-end), `sensor_model.c`, `z6ii_sensor.c` [CODE]
- `Fly-beep-256_z62_qemu` — `nikon-z6ii-functional-isp.h`, `nikon-z6ii-bayer-qemu.h` 25K, `ipu2402.c`, `image-*-map.h` [CODE]
- `WonderLantern_zr/z9/z8-qemu`, `s3lemming_z9-qemu` — `nikon-expeed-sensor-fifo.h`, `capture-pool`, `z*-capture-nv16.h`, `z9-cxx-isp.h`, `temporal-bayer.h` [CODE]
- `WonderLantern_z30-qemu` — `nikon-z30-isp.h` + `isp-pixels.h` (EXPEED 6) [CODE]
- `z5-qemu`, the `z7-qemu` family — `functional-isp.h`, `nikon-z7-isp.h`, `isp-pixels.h` [CODE]
- `cskx097986_nikon-d5300-firmware-patch` — `d5300-capture.c.inc` [CODE]
- `nightglasses_z7ii-qemu` — CaptureWork (61 capture files) [DOC]
- `new-Beginner_nikon-z62-qemu` — `z62-sensor-config.c` [CODE]

### (c) GPL drivers of the Milbeaut BSP family (M10V and relatives)
- `ricoh-imaging_oss` — **official GPL kernels**: GR IV `linux-5.15.182`, GR III `linux-kernel-1.21.2` (full trees on disk) — the main source of Milbeaut camera drivers [CODE]
- `linux-mainline-milbeaut` — `sdhci-milbeaut.c`, `milbeaut-hdmac/xdmac/usio.c`, `clk-milbeaut.c`, `m10v.dtsi`/`evb.dts`, `platsmp.c` [CODE]
- `m10v_mono` — 1802 files, drivers 832, arch 110 (the M10V tree) [CODE]
- `m10v_ca7_rtos` — a T-Kernel 2.0 platform for the M10V Cortex-A7 (config/lib/target/mptk) [CODE]
- `tron-forum_mtk3_bsp`, `mtk3_bsp2`, `mtk3_ext_sec`, `mtk3bsp2_samples`, `mtkernel_3`, `t2ex`, `tkernel_2` — the T-Kernel BSP of Milbeaut [CODE]
- `tkernel` — T-Kernel 2/SMP specifications (PDF) + sources; the RTOS inside EXPEED 4/5 (confirmed by D850-QEMU) [DOC+CODE]
- `hypoxic_GP2-linux-4.19.124` — the GoPro GP2 kernel (Socionext class, m10v/socionext mentions 89/91) [CODE]
- `zhaoo_m10v`, `radium-wang_ricoh-gr4-…`, `gr3x-fw-hack` — practical patchers of the GR Milbeaut firmware [CODE]
- `i-am-shodan_PHDK` — Pentax K30 on **MB91696AM (Milbeaut FR80)** — tree only [DOC]

### (d) Codec/muxer/file recording
- `waiw18_video-to-camera-mov` — a video-to-camera-MOV converter: the docs «MOV与MP4结构差异», «尼康ISO-BMFF子集-参考», «相机GOP结构-实测», «码流字段对齐-实测», `tools/box-mutant.py`/`box-tree.py` [CODE] — **a ready practical specification of the Nikon MOV container**
- `abaeyens_qemu-expeed` — SD/NOR/NVMe models [CODE]; `new-Beginner_z62-qemu` — FAT/MP4 object map [DOC]
- `WonderLantern_zr/z9/z8-qemu` — NVMe CFexpress + exFAT card, MOV Live clips (YCX81) [CODE]
- `jeromykovatana_opengate-studio` — native 3:2 MP4 headers of Sony + the `rtmd` gyro track [CODE]
- `scanfsec_--_hasselblad-x-unleashed` — in-camera MP4 video recording (enc 120, dec 244 in the index) — tree only
- `Anasshlaibi_nikon-zr-opengate-lab` — the R3D/IntoPIX TICO-RAW container [CODE]
- `lukaj99_ticoraw` — TICO-RAW decoding [CODE]
- `hypoxic_GP2-linux-4.19.124` — V4L2 codecs/ceu/jpu in the kernel [CODE]

### (e) "Useful, but not an emulator" (data, datasheets, traces)
- `wonder-lantern-z50-firmware` — the only mod directly for the **Z50** C2.60 (`eg1630_026000_patch.bin`, an EG container) [CODE]
- `Origami-Forever_nikon-z50-3x3-grid`, `Aristyo2006_z50-HighBitrate` — Z50 mods (grid, bitrate) [DOC/CODE]
- `WonderLantern_wonder-lantern-z30` — Gyroflow telemetry (NCTG) in a Nikon video file [CODE]
- `He0xD4C0_Nikon_Z5_2-firmware-research` — containers/keys of all Nikon generations, CEVA-XM6 DSP strings (44k lines) [CODE]
- `DavidBuchanan314_--_ILCE-7M4-RE` — the memory map of the CXD900xx (/proc/iomem, BootROM) [CODE]
- `DavidBuchanan314_--_Sony-ILCE-7M4-Linux`, `sony-zve10-gpl-2.02`, `PacoZhou1_--_Open-Hasselblad` — GPL kernels of cameras [CODE]
- `zynqmp-regs-trm-md-usb3-fragments`, `dwc3-reference-fragments` — TRM register tables [DOC]
- `Narrowcat_FReLIT-CMOS`, `t2r05_fx30-senser-map` — sensor maps [DOC]
- `gh-search-2026-11-20`, `GITHUB-*.md` — earlier searches [DOC]

## 6. Output files
- [E1-inventory.csv](E1-inventory.csv) — 247 rows × 10 columns (type, camera/SoC, technology, models, pipeline stages, state, score, useful/not useful).
- [E1-INVENTORY.md](E1-INVENTORY.md) — this file.
- Raw material: `lists/*.txt` (249 listings), `table.tsv`, `analysis.json`, `readmes.txt`, `model-dirs.txt`, `checkout-state.txt`.

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
