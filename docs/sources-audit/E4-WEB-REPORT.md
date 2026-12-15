# E4 — Web search: Milbeaut/encoder/ISP models in QEMU and other people's experience of "an emulator that writes video" (2026-12-04)

[Русская версия](E4-WEB-REPORT.ru.md)

> Archival document. Original: [`Z:\proshivka\mv10\sources\`](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.md), 2026-12-04.

Sub-investigation E4 (WebSearch/WebFetch). Every link in this report was opened via WebFetch/WebSearch;
if it could not be opened — marked "not opened".
Labels: [CODE] — a file was read via the link (raw/API), [DOC] — only the page description (not
confirmed by code), [HYP] — a hypothesis, [CODE+DOC] — both the file and the description, [CODE-DOC] —
a document/README read via the link, [CODE-LISTING] — a directory listing obtained via the API,
[CODE, LOCAL] — verified against the local copy, [DOC; series of …] — documentary confirmation from the
research series of the given date. The verification date of each link is given as "opened 2026-12-04";
"did not open" = taken from the search results without following the link.

Already present (in `<workspace>\mv10\sources\`, not recommended for re-downloading unless stated
otherwise):
`abaeyens_qemu-expeed`, `WonderLantern_{z7,z7ii,z30,z63,z8,z9,zr,z5}-qemu` etc., `new-Beginner_nikon-z62-qemu`,
`nightglasses_z7ii-qemu`, `Fly-beep-256_z62_qemu`, `LuoStickmin_{D750,D780,D850}-QEMU`, `cokeenet_zve10-qemu`,
`DavidBuchanan314_--_{ILCE-7M4-RE,Sony-ILCE-7M4-Linux}`, `ma1co_OpenMemories-Docs`, `ma1co_Sony-PMCA-RE`,
`fujihack_fujihack`, `ricoh-imaging_oss` (GR IV 1.21 + GR III 2.21 kernels), `m10v_mono`, `m10v_ca7_rtos`,
`linux-mainline-milbeaut`, `hypoxic_{GP2-linux-4.19.124,gopro-HERO7}`, `sony-zve10-gpl-2.02`, `flatpanda_om-emu`,
`soralis0912_MB8AC031-CFW`, `tron-forum_*` (T-Kernel).

---

## 1. Official/industrial Milbeaut models in QEMU or other simulators

### 1.1. Upstream QEMU: a Milbeaut machine does NOT exist (a negative, verified against the primary source)

The assumption that "upstream QEMU had a Milbeaut M10V machine from Socionext" — **this is not so**:

- The `hw/arm` listing in the qemu/qemu mirror via the GitHub API
  (https://api.github.com/repos/qemu/qemu/contents/hw/arm, opened 2026-12-04): 122 files,
  none named milbeaut/m10v/socionext/uniphier. There are allwinner, aspeed, bcm283x, fsl-imx*,
  tegra, npcm, stm32, zynq/versal — Milbeaut is absent. [CODE]
- `hw/arm/milbeaut.c`: the raw files at https://raw.githubusercontent.com/qemu/qemu/master/hw/arm/milbeaut.c
  and https://gitlab.com/qemu-project/qemu/-/raw/master/hw/arm/milbeaut.c — both 404 (opened 2026-12-04). [CODE]
- The commit history of the path: https://api.github.com/repos/qemu/qemu/commits?path=hw/arm/milbeaut.c —
  an empty array (the path never existed; opened 2026-12-04). [CODE]
- `hw/char` — there are no milbeaut/m10v/socionext files
  (https://api.github.com/repos/qemu/qemu/contents/hw/char, opened 2026-12-04). [CODE]
- The documentation page https://www.qemu.org/docs/master/system/arm/milbeaut.html — 404
  (opened 2026-12-04). [DOC]
- No "milbeaut" patches were published on qemu-devel: a search (WebSearch, 2026-12-04) finds only
  the 2019 Linux kernel series "Add basic support for Socionext Milbeaut M10V SoC"
  (https://lkml.iu.edu/1902.2/02222.html — v2, not opened by me; quoted by the search) and
  https://lkml.rescloud.iu.edu/hypermail/linux/kernel/1903.0/01378.html — v4, not opened by me.
  The page lore.kernel.org/qemu-devel/?q=milbeaut returned 404 to WebFetch (opened 2026-12-04),
  patchwork.ozlabs.org — a timeout. I consider the conclusion reliable on the whole: neither the machine
  nor patch attempts exist. [DOC]

A clarification on the kernel support: the mainline M10V support (clocks, timers, UART, pinctrl, the DT
`milbeaut-m10v-evb.dts`) was merged into Linux ~5.1–5.4 from Socionext (Sugaya Taichi) — we already have
it (the `linux-mainline-milbeaut` folder in sources); it is not QEMU.

Practical conclusion for the Z50: an official M-10V model does not exist in QEMU or anywhere else;
our homemade emulator is the only one of its kind; one cannot rely on "someone else's official Milbeaut
model".

### 1.2. Socionext's proprietary "Milbeaut simulator / emulation environment"

Searches (WebSearch 2026-12-04: "Socionext Milbeaut SDK simulator emulation environment tool",
"github milbeaut emulator OR qemu machine SC2000"): no public materials. Socionext sells an
ISP platform with tuning tools, but no public pages/archives of the simulator were found —
only marketing (socionext.com/en/products) and third-party projects (stubby, hackaday GR III).
Note: the reference page https://www.socionext.com/en/products (opened via search, not fetched —
the content was not checked in detail). SC2000A eval materials beyond the already downloaded SC2000
brief (a6-docs) were not found by search. [DOC]

### 1.3. UniPhier models

- UniPhier is absent from QEMU (see the hw/arm API listing above — no uniphier files). [CODE]
- UniPhier lives in TF-A/U-Boot/Linux: the Trusted Firmware-A documentation
  "Socionext UniPhier platform" https://trustedfirmware-a.readthedocs.io/en/v2.2/plat/socionext-uniphier.html
  (search results, not opened by me — not checked in detail); the DT `uniphier-ld20-ref.dts` in the kernel.
  The UniPhier platform in TF-A is announced for deprecation (no code owner):
  https://lists.trustedfirmware.org/archives/list/tf-a@lists.trustedfirmware.org/thread/BEZNZQLCVACANXPZTDVBWAVZXYY4G5YP
  (search results, not opened). [DOC]
- Conclusion: there is no UniPhier emulator scene either — only BSP sources. For the Z50 this is beside
  the point (UniPhier = the TV/automotive SoC of Panasonic/Socionext, a different IP generation).

## 2. Sony: camera emulation (BIONZ X/XR, MB8AC031)

### 2.1. ma1co/OpenMemories-CI + the ma1co/qemu fork — "QEMU for Sony BIONZ image processors" (the main web find on Sony)

- Repo: https://github.com/ma1co/openmemories-ci (opened 2026-12-04): "This repository emulates several Sony
  cameras in qemu. The tests run automatically on GitHub Actions"; screenshots — working menus/playback on
  **CXD4108** (DSC-T100, DSC-G3). 51 commits, 30★. [DOC]
- The fork https://github.com/ma1co/qemu — the description "QEMU for Sony BIONZ image processors",
  GPL-2.0, 26★, a QEMU ~5.x base (79 thousand upstream commits; VERSION not shown). [DOC]
- `hw/arm/bionz.c` (47 KB, https://raw.githubusercontent.com/ma1co/qemu/master/hw/arm/bionz.c, opened
  2026-12-04): **five Sony machines**: cxd4108 (2×ARM926, UART 0x74200000, DMA 0x70500000, SDHCI 0x50000000,
  JPEG 0x78c00000, rate controllers 0x79200000, cpyfb 0x79700000, VIP 0x79800000, cam_sync 0x78100000,
  sysv 0x76700000, audio 0x79900000), cxd4115/cxd4132 (arm11mpcore), **cxd90014 and cxd90045 (Cortex-A5,
  "main+boss"), SDHCI 0xf0304000**; firmware loading via three paths: `-kernel` (a trampoline into the boot ROM
  `0xe51ff004`), `-bios` into the boot ROM, **a parser of NAND images with the "EXBL" signature** (the offset/size/base
  fields of the boot block 0x40/0x44/0x50). [CODE]
- Device models by files: `hw/dma/bionz_{cpyfb,dma,jpeg}.c`, `hw/misc/bionz_{boss,cam_sync,ldec,meno}.c`,
  `hw/timer/bionz_{hwtimer,sysv}.c` (GitHub API listings, opened 2026-12-04). [CODE]
- **`hw/dma/bionz_jpeg.c` (opened 2026-12-04) — an ideal sample of the "registers + guest-RAM + host-codec
  + IRQ" pattern**: 3 descriptor channels (ctrl/data/addr/num_cpy/num_skip/num_repeat, a 0x80 step), the
  quantisation tables the guest writes into registers 0x6c–0xEB; on a command the model assembles a JPEG
  header of 0xa9 bytes (a QEMU_BUILD_BUG_ON on the size) from the guest q-tables, reads the entropy data
  from the guest memory (`cpu_physical_memory_read`), **decodes on the host with libjpeg** (jpeg_mem_src,
  raw_data_out 4:2:2/4:2:0), writes the pixels into the guest memory by the stride from the descriptor and
  raises an IRQ (`s->reg_intsts |= 1 << (i*4)`). Scaling — powers of two via `reg_scale_ctrl`. This is the
  mirror analogue of what we need for the Z50 H.264 encoder (they have JPEG-decode, we need H.264-encode),
  the only public example of such a pattern at the level of a whole device found on the web. [CODE]
- What is absent: there is no framebuffer/scanout at all (no display device in hw/arm/bionz.c); no video
  pipeline (H.264/encoder) — the "rc" blocks are the JPEG rate controller; video recording (MJPEG movies of
  the T100) is not emulated. The CXD4108 platform = the Sony "Prius" of 2007, **not a Milbeaut** (locally:
  `sources\ma1co_OpenMemories-Docs\hardware.rst:17-19` — the CXD4108 Prius ≠ the MB8AC102 Gaia). [CODE]
- Applicability to the Z50: an architectural example (the bionz_jpeg.c pattern), not code. The cxd90045
  family (a6400/ZV-E10) in the fork runs on Cortex-A5 — the same "Linux camera" generation, but a Sony chip.

### 2.2. chocotan/a7c2-qemu — the A7C II (BIONZ XR CXD90057) in QEMU ARM64, H.264 recording declared but NOT completed

- Repo: https://github.com/chocotan/a7c2-qemu (opened 2026-12-04): "Reproducible ILCE-7CM2 firmware boot
  experiment", MIT, 12★, 69 commits, the documentation in Chinese, activity in the progress files —
  October–November 2026. The real machine is two-chip: "AP (ARM64 Linux) + CP (协处理器与 ISP / 编码 / 显示 ASIC)" —
  in the emulator the AP is alive, **the CP is modelled on the host**. [DOC]
- Composition (GitHub API listings, opened 2026-12-04): `source/qemu-sony-native.patch` (30 KB) — a QEMU
  patch on the `virt` machine: sony-hwtimer timers 0xf1042000 (modelled on ma1co/bionz_hwtimer), a crypto
  stub of SPAcc 0xF7FC0000 (polling bits for eMMC re-keying), a catch-all stub 0xF0000000–0xFFFFFFFF,
  GIC/UART aliases; **no encoder/ISP in the patch**. `source/cp-boot/` — native models of the CP peripherals:
  GPIO, SCU, TPU, eDMA, PL080-route, p1-spi-monitor/ssi, **notify-IPC + native-peer-ram-qemu.c
  (shared RAM AP↔CP)**, test drivers (run-native-cp.py 54 KB). [CODE]
- **On video recording — two contradictory sources from the same repo:** the README [DOC] declares "640×480
  H.264 recording" and "the video codec is a software model, recording to card — via the stock firmware
  interfaces"; but the most recent `docs/tech/10-media-frontier.md`
  (https://raw.githubusercontent.com/chocotan/a7c2-qemu/main/docs/tech/10-media-frontier.md, opened
  2026-12-04) says the opposite: "Movie 另缺实际初始 extent/source/ring、自然 Stop/Close、Combine 最终 MP4",
  "最新原生没有媒体作业或产物", **"capture_verified=false", not a single original JPG/MP4 obtained**.
  What reliably works is different: **the stock storage stack of the firmware (RM/Fsys) against a virtual
  FAT16 card** — the backend contract `rm-file-device.c` (the signature "55 aa", 512-byte sectors,
  BPB = length/512), an original Open/Read/Close checker. For us this is a direct reference to our
  criterion "the firmware itself writes the file to the card". [DOC]
- Conclusion: the repo is active (November 2026), but "a camera emulator that writes video" **cannot be
  concluded from it** — their pipeline is as unclosed as ours. Value: the pattern "AP in QEMU + the CP
  natively on the host via peer-RAM", the rm-file-device contract, the discipline of progress documents.

### 2.3. chocotan/zve10-qemu — the ZV-E10 2.03 in QEMU 11.1.2

- https://github.com/chocotan/zve10-qemu (opened 2026-12-04): booting the real ZV-E10 2.03 stock:
  the system command line, **the original 640×480 menus drawn by the original AP software**, navigation
  through the original EventManager/UI flow; explicitly "没有实时取景、拍照或录像" — **no live view, shooting
  or recording**; the sensor/lens/ISP processor are not emulated. MIT, 3★, 14 commits, QEMU 11.1.2 +
  a Bootlin ARMv7 toolchain, the firmware is not in git ([docs/setup.md](../setup.md)). [DOC]
- Value for us: a fresh machine on the **CXD90045 = the Sony generation closest to our ARMv7 world**;
  someone else's way of "the original AP draws the frames, the host only exports 640×480" (we do the same —
  gui-latest.ppm); [docs/setup.md](../setup.md) = a recipe for unpacking the ZV-E10 firmware. Having simultaneously at
  cokeenet (local) and chocotan (on the web) two independent ZV-E10 emulators — useful to compare.

### 2.4. nolan2628/ZVE10-Astra-Public — porting the ZV-1M2 touch menu → ZV-E10 + one's own zve10 QEMU machine

- https://github.com/nolan2628/ZVE10-Astra-Public (opened 2026-12-04): GPLv3, 198★, 9 commits; the machine
  `-M zve10` with a **software rasteriser "640×480 Morton Z-order RGBA4444"** (a non-standard tile order of
  the frame — useful to know about the Sony framebuffer format), a browser remote control (astra_web_qemu.py),
  a Bootlin ARMv7 cross-toolchain, **a Zig build of shim libraries** (SONAME rewriting, renaming 557 conflicting
  symbols, appFw.so on a separate 16 MB stack). It references chocotan/zve10-qemu and chocotan/a7c2-qemu
  as upstream studies. [DOC]
- No ISP/encoder. For the Z50: the "shim libraries + Zig" technique and the browser remote control — methods;
  the Morton Z-order RGBA4444 — a hint about the ASTRA frame formats (Milbeaut has different ones).

### 2.5. The rest on Sony (briefly, verified against the local copies)

- `ivica00/bionz-x-research` — already in our sources (`sources\bionz-x-research`): on the web it is presented
  as "QEMU + Unicorn, booting the real a6400 firmware" (Reddit/HN/DigitalCameraWorld via a search
  2026-12-04; HN: https://news.ycombinator.com/item?id=50667212 — not opened). Inside they already have
  `qemu-a6400` and the docs `EMULATOR_ENHANCEMENT_GUIDE.md`, `QEMU_UNICORN_BLOCKER_PLAN.md` — this belongs to
  sub-investigation E3 (a local analysis); there is nothing to add from the web. [DOC]
- `DavidBuchanan314/Sony-ILCE-7M4-Linux` and `ILCE-7M4-RE` — already in our sources. A local check
  (2026-12-04): the first = a GPL kernel tree (linux-kernel + elpspacc), the second = bootrom/emmc_boot/
  payloads/tools (a fastboot exploit). **Buchanan has no hardware/emulator models at all** — he boots
  a real Linux on the camera. The question "how it was brought up" — the answer: not by emulation, but by a
  BootROM exploit and native booting. [CODE, LOCAL]
- `cokeenet/zve10-qemu` — already in our sources; on the web it is described as a map of the CXD90045/ASTRA
  structure + a full unpack/repack of the official firmware (GEN1_SYSTEM_STRUCTURE.md etc.). [DOC]
- MB8AC031 emulation: a search (Chinese, 2026-12-04) gave nothing beyond our `soralis0912_MB8AC031-CFW`
  (in our sources); there is no separate a6000 emulator (MB8AC031 — an interpretation of the original question;
  in fact the a6000 = a BIONZ X of the CXD90045 class, the predecessor CXD90044?): the queries
  "a6000 qemu firmware emulation" found only RafalB82 (in our sources) and the same projects.

## 3. Other cameras with emulators: how their pipeline to a video file is done

### 3.1. Canon / Magic Lantern (qemu-eos) — the most mature camera emulator, NO codec

- The main source: the `qemu` branch at https://foss.heptapod.net/magic-lantern/magic-lantern/-/tree/branch/qemu/contrib/qemu
  (Mercurial, HeptaPod). README.rst opened as a raw file
  https://foss.heptapod.net/magic-lantern/magic-lantern/-/raw/branch/qemu/contrib/qemu/README.rst
  (opened 2026-12-04). [CODE-DOC, README read]
- What is modelled (by the README): the bootloader + AUTOEXEC.BIN/DISKBOOT.BIN (DIGIC 2–7); the **DryOS/VxWorks
  heartbeat timer and task switching** on all supported models; UART/DrySh (DIGIC 4–7);
  **EDMAC memcpy with geometry** ("matches the hardware closely, but not perfectly"); cache hacks
  (partial), RTC, MPU properties (partial), serial flash; **file I/O on SD/CF on most models**;
  GUI/menus on ~20 EOS DIGIC 3–5 models (limited DIGIC 6/7 and PowerShot); buttons are keyboard keys,
  the layout is specific to each model ("Press F1 … they are model-specific"); the secondary DryOS
  cores (Eeko, the AE processor of the 5D4) — partial. The base is **QEMU 2.5.0**. [DOC]
- **What is NOT modelled** (the WIP/not done section): "Most hardware devices (audio chip, ADTG, FPGAs,
  **JPCORE**, image processing engine…)", the sensor, LiveView/shooting — WIP, dual-core IPC, touch screen.
  **JPCORE = the Canon codec block, explicitly named non-emulatable** — video/codec is not mentioned in the
  README at all, i.e. the pipeline to a movie is as unclosed at the Canon emulator as at ours. [DOC]
- The GitHub mirror `reticulatedpines/magiclantern_simplified` (checked via the API, opened 2026-12-04):
  it has NO qemu part (no contrib/qemu) — they take it only from HeptaPod. [CODE]
- Applicability to the Z50: the same mosaic as ours (menus/buttons/file I/O present, no codec) —
  it gives no encoder samples; useful as the longest-lived example of the discipline "a device model =
  analysis from the firmware" and as a source of EDMAC-geometry techniques (ours is the resizer/IMP).

### 3.2. Fujifilm (fujihack) — no emulator, only a Unicorn harness

- A local check of `sources\fujihack_fujihack` (2026-12-04): the whole "emulator" is `etc\unicorn\main.py`
  (Unicorn ARM, printing registers, substituting snippets; entry.S/stub.S/rust.rs — harnesses) +
  `etc\screen.c`. There is no full camera emulator. [CODE, LOCAL]
- The web: a search for "fujihack fujifilm firmware emulator qemu" (2026-12-04, the search limit — the answer
  of the model, not sources; but the local fact closes the question). The hypothesis of a "QEMU Fujifilm
  emulator in the FujiHack wiki" is not confirmed by code. [CODE]

### 3.3. GoPro — no emulator

A search for "GoPro firmware emulator HERO8 qemu" (2026-12-04): not a single GoPro firmware emulation
project; the finds are general QEMU guides and GoPro Labs (https://gopro.github.io/labs — official
experimental firmware, not an emulator). For the GP1/GP2 (our silicon!) an emulator does not exist —
our z50 emulator is in fact the only one in the M10V/M20V family. [DOC]

### 3.4. Ricoh/Pentax — no emulator; the RTOS confirmed as the eSOL eT-Kernel

- A search (2026-12-04): there is no QEMU machine for the GR III/Pentax; the active work is
  `hhornbacher/gr3x-fw-hack` (already in our sources as `gr3x-fw-hack`), hackaday.io/project/191721
  "Ricoh GR3(x) firmware exploration and hacking" — running one's own applications without firmware edits. [DOC]
- The eSOL press release "RICOH IMAGING Selects eSOL's eT-Kernel Platform"
  (https://esol.com/news/news_16.html, from the search results, not opened) — a confirmation that the RTOS
  of Ricoh/Pentax = eT-Kernel (its own kind of T-Kernel, like our Z50). [DOC]
- "GR III doom" / GRKit — native code in the RTOS, not emulation (we have it all analysed). The yunhyok
  analyses execute the original code in angr/Unicorn in pieces — not a camera emulator. [DOC]

### 3.5. Hasselblad — no emulator; X2D/X2DII: an Android part without camera-pipeline emulation

- A search for "Hasselblad X2D Android emulator AOSP" (2026-12-04): no emulator; found
  https://github.com/Konamill-bot/x2d-cim-notes (in our sources) — **a negative result** of RE of the X2D CIM
  firmware, and a Reddit post about the RE of the X1D-50c (https://www.reddit.com/r/hasselblad/comments/1xjnpqf/,
  not opened). DigitalCameraWorld: Hasselblad lawyers pressured a jailbreak project (the page not opened). [DOC]
- An Android emulator for the X2DII (and the X2DII really is Android-class) was not found publicly;
  the local `Jimmy6Smiles_Hasselblad-X2DII-400MP-Source` and `derrickyau9_--_Hasselblad-X2DII-ADB-Enable`
  are materials on ADB/sources, not an emulator. [DOC]

### 3.6. Olympus/OM, Sigma, Leica — unchanged: no complete emulators

- Olympus: the only meaningful one is `flatpanda/om-emu` (already in our sources; MN10300, an OSD engine,
  a VSC — without a video pipeline). The web gave nothing new (looked at in earlier series; no search effort
  spent in this series). Sigma fp/Leica: by the search queries of this series there are no emulators — only
  mods/patches (fp-codec-lab, fpl-modkit, leica-m10-toolkit — all already in our sources). [DOC]

### 3.7. Ambarella and i.MX/OMAP/STM32 cameras

- Ambarella: no QEMU machine (a search, a model-limited answer; the fact itself agrees with the listing
  of upstream hw/arm — there are no ambarella files, checked in item 1 via the same API listing). [CODE+DOC]
- i.MX: upstream QEMU has the fsl-imx25/31/6/6ul/7/**8mm/8mp** machines (the same hw/arm API listing,
  opened 2026-12-04) — i.e. the SoC itself is modelled, but **the ISP/codec of the i.MX8 are not modelled**
  (upstream hw has not a single codec — see item 4). [CODE]
- OMAP/STM32: upstream machines exist (omap, stm32f1xx/f2xx/f405/l4x5 in the same listing), no media blocks
  (IVAHD etc.) in the models. [CODE]

### 3.8. An interim conclusion on item 3

Not a single camera (Canon, Fuji, GoPro, Ricoh, Hasselblad, Olympus, Sigma, Leica, Ambarella) has **a
complete emulator with a video pipeline**. The closest to the goal are chocotan/a7c2-qemu (item 2.2: recording
declared, not completed) and the WonderLantern zr-qemu (in our sources: recording really works, see item 6).
Canon has the largest worked-out base of peripheral models (EDMAC, MPU, file I/O); ma1co has the best
"registers+RAM+host-codec+IRQ" pattern (bionz_jpeg.c, item 2.1).

## 4. Hardware video encoder models in QEMU at large

### 4.1. Upstream QEMU: not a single codec device (a negative, by code)

- In the upstream QEMU hw the `video` directory does not exist: hw/meson.build
  (https://raw.githubusercontent.com/qemu/qemu/master/hw/meson.build, opened 2026-12-04) contains
  only `subdir('display')` and `subdir('virtio')` of the media names. [CODE]
- goldfish upstream — RTC only: hw/rtc/meson.build
  (https://raw.githubusercontent.com/qemu/qemu/master/hw/rtc/meson.build, opened 2026-12-04) —
  the single line `CONFIG_GOLDFISH_RTC → goldfish_rtc.c`; no goldfish lines in hw/misc/meson.build
  (opened 2026-12-04). There are no goldfish cameras/codecs upstream — they live in a dedicated QEMU fork
  inside the Android Emulator (android.googlesource.com/platform/external/qemu), where the camera is served
  to the guest via a goldfish pipe from the host side (webcam0/emulated/virtualscene), i.e. it is a frame
  transport, not a register-level codec model; the exact file path of the camera service in the current tree
  was not found (tried android/…/emu/ — a listing without "camera"; marked "the exact file not opened").
  [CODE+DOC]

### 4.2. OpenIPC/qemu-bench — THE MAIN FIND OF THE TASK: register-level video encoder models for camera SoCs, with real encoding

- Repo: https://github.com/OpenIPC/qemu-bench (opened 2026-12-04): "QEMU models of IP-camera, DVR/NVR
  and STB SoCs — HiSilicon, Goke, Xiongmai, Anyka, SigmaStar, Novatek; boots unmodified OpenIPC and
  vendor firmware". ~147 machines, 592 commits, 25★; a QEMU v10.2.0 base (setup.sh downloads the QEMU tree
  and applies its own hw/include/patches). The SPDX of the models — GPL-2.0-or-later (2026, Dmitry Ilyin /
  OpenIPC). [DOC]
- **`qemu/hw/misc/hisi-vedu.c` — exactly the pattern "registers + DMA from guest RAM + encoder + ring +
  IRQ" that we lack** (the raw file read:
  https://raw.githubusercontent.com/OpenIPC/qemu-bench/master/qemu/hw/misc/hisi-vedu.c, opened
  2026-12-04): [CODE]
  - MMIO 0x10000 at 0x11410000: INTMASK 0x0000 (bit 0 EOP), INTCLR 0x0004 (write-1-clear),
    START 0x0008, PIC_SIZE 0x0014 ((W−1)|(H−1)<<16), RESET 0x004C, REG_IMAGE 0x0058 (the address
    of the "register picture" in DDR), INTSTAT 0x3000, RAWINT 0x3004, BUS_IDLE 0x3010;
  - **most of the configuration lives in a DDR "register image"** (`vedu_fetch()` on START):
    the luma/chroma addresses at +0x104/+0x108, the stride +0x1f4, the base/size of the stream ring
    +0x16c/+0x4a0, the WP/RP cells +0x12c/+0x130, the slice QP +0x61c, the PTS +0x4a4/+0x4a8 — the same
    technique of "descriptor banks in RAM" as in our Z50 encoder (the banks 0x470/0x474/0x490, the ring
    0x4B0/0x4B4 at abaeyens);
  - input: `vedu_dma_read()` → `dma_memory_read(&address_space_memory,…)`, `vedu_load_nv12()` reads
    NV21 line by line with padding/edge handling; output: `ring_write()` of packets "a 64-byte header
    (length, NAL type, channel, PTS, the last-slice bit) + payload" into the guest ring and an update of
    the WP cell (`vedu_stl(wp_cell, c->scanned)`);
  - **the encoding is real, without external libraries**: the model parses the SPS/PPS OF THE GUEST'S OWN
    DRIVER (`hevc_parse_sps/pps`, `h264_enc_parse_headers`), writes its slice headers with a
    BitWriter (`bw_ue/bw_se`) and calls `h264_pic_slice_cabac/cavlc` from `hantro-h264.c` or
    `hevc_enc_slice_data` from `hevc-enc.c` (the repo contains `hantro-h264.c` + the tables
    `hantro-h264-tables.h` + `hantro-h264-inter.c.inc` and `hevc-enc.c` + `hevc-enc-inter.c.inc` —
    that is inter-frame encoding, not an I_PCM/skip stub);
  - completion: a timer +1 ms of virtual time after START, then an IRQ (SPI 47/48, two SysBus
    IRQs), the statuses EOP/BUF_FULL/RING_FULL; tracing `dump-dir` → `vedu-<n>.h264/.h265/.mjpeg`;
  - the limitations are honestly listed in the code: PIC_MAX 4096, a ring ≤64 MiB, ≤8 channels, no B-slices/
    weighted pred/tiles/WPP, the deblock always (0,0), the reference — only its own previous frame.
- **The other codecs of the same repo** (a listing of qemu/hw/misc, opened 2026-12-04): [CODE-LISTING]
  - `gm-h264e.c` — a Grain Media MCP280 H.264 encoder ("producing real slices" per the README); next to it
    a full Grain Media camera harness: `gm-vcap.c`, `gm-cap020.c`, `gm-isp.c`, `gm-3dnr.c`, `gm-scaler.c`,
    `gm-scal010.c`;
  - `hevc-enc.c` — a general H.265 encoder (also used for Novatek "H.26x engine codes real H.264/
    H.265 under the native driver headers" per the README);
  - `hisi-vdec.c`, `hisi-jpgd.c`, `hantro-h264.c` — decoders (Hantro VC8000D/G2, a WAVE5 at SigmaStar —
    per the README via libavcodec);
  - **the capture pipeline**: `hisi-vi.c`, `hisi-viu.c`, `hisi-vou.c`, `hisi-mipi-rx.c`, `hisi-scene.c`
    (VI/VPSS with "frames" — a synthetic frame source); at Axera — `axera-vin.c`, `axera-vcmd.c`,
    `axera-ivps-engine.c`; at Ambarella — `amb-dsp.c`; at Anyka — `ak-isp.c`; at Fullhan — `fh-isp.c`,
    `fh-v200-isp.c`, `fh-v200-vpu.c`, `fh-csi.c` — i.e. both the sensor side, and the ISP, and the scalers,
    and the encoder are modelled — a complete pipeline analogous to our "sensor → ISP → resizer → encoder";
  - the README (93 KB) declares booting unmodified firmware to a "full Linux userspace" and an example:
    Xiongmai "streams H.265 over RTSP from a test picture" — i.e. the video pipeline passes through the
    model end to end. [DOC]
- Applicability to the Z50: **not a Milbeaut family, but an architectural donor without licence restrictions
  (GPL-2.0+)**: (a) ready-made H.264 CABAC/CAVLC + H.265 encoders that can be reused instead of the I_PCM
  stub of abaeyens; (b) the pattern of a DDR register image/packet ring with WP/RP — to compare against our
  Z50 driver protocol (the statuses 0x240704F0/4F4, the ring); (c) the synthetic scene in `hisi-scene.c` —
  a sample for our sensor; (d) the discipline "the model reads the headers of the guest driver instead of
  inventing a protocol".

### 4.3. virtio-video / vhost-device-video — a host codec via V4L2, but not a register-level model

- vhost-device-video (Rust, staging):
  https://raw.githubusercontent.com/rust-vmm/vhost-device/main/staging/vhost-device-video/README.md
  (opened 2026-12-04): "virtio-video device using the vhost-user protocol", it translates virtio-video
  v3 into a **V4L2 mem2mem stateful decoder** ("targets Arm SoCs that implement stateful decode/encode
  devices such as Qcom Venus, RPi, MediaTek"); for testing — vicodec (FWHT 640×480); "work-in-progress",
  the guest needs an out-of-tree driver; QEMU connects it via `-device vhost-user-video-pci` + a chardev
  socket + `share=on`. No encoder backend yet (only v4l2-decoder and null). [DOC]
- There is no virtio-video device in mainline QEMU (a discussion of 2020-05:
  https://lists.nongnu.org/archive/html/qemu-devel/2020-05/msg05882.html — from the search results, not
  opened). The mature implementation of the protocol — crosvm (a doc: https://crosvm.dev/doc/devices/virtio/video/
  index.html — from the search results, not opened). [DOC]

### 4.4. virtio-media (ChromeOS) — V4L2 into the guest via virtio; crosvm-only

- https://github.com/chromeos/virtio-media: the README
  (https://raw.githubusercontent.com/chromeos/virtio-media/main/README.md, opened 2026-12-04):
  "encapsulation of V4L2 API into virtio", the virtio device ID 48, commandq+eventq; the modes:
  a passthrough of a host V4L2 device (`v4l2_device_proxy.rs`) and emulation (`simple_device.rs`,
  an FFmpeg decoder in extras). TRY_IT_OUT.md (opened 2026-12-04) — all the examples are only on crosvm
  (`--simple-media-device`, `--v4l2-proxy /dev/video0`, `--media-decoder=ffmpeg/vaapi`);
  **there is no QEMU implementation in the repo** (a top-level listing: only device/driver/extras). [CODE+DOC]

### 4.5. The RFC "QEMU video subsystem" (2025-03) — only a proposal, about cameras, not about codecs

- https://lists.gnu.org/archive/html/qemu-devel/2025-03/msg02804.html (opened 2026-12-04): David
  Milosevic (9elements), "video subsystem in QEMU … similar to how QEMU handles audio"; the first step —
  UVC emulation with V4L2/GStreamer/libcamera backends (`-videodev v4l2,id=cam0,… -device usb-video`);
  virtio-video/virtio-media mentioned as "future extensions"; no code in the letter. [DOC]

### 4.6. Xilinx VCU — no model

- The Xilinx/AMD wiki "QEMU Device Model Development"
  (https://xilinx-wiki.atlassian.net/wiki/spaces/A/pages/861569267/, opened 2026-12-04) — a tutorial
  "write the model yourself" (a fictional amd-xor-test, 2 registers); **not a word about the VCU/codec**. A search
  for "Xilinx VCU encoder QEMU device model" (2026-12-04) finds no model; conclusion: the VCU (H.264/H.265
  4K60) has no QEMU model; the VCU stack requires hardware. [DOC]

### 4.7. hantro / venus / cedrus / rkvenc / exynos MFC / OMAP IVAHD — no models

- A search for "qemu device model "hantro" OR "cedrus" OR "rkvenc" OR "exynos mfc"…" (2026-12-04): no models;
  only Linux drivers with register descriptions exist (cedrus — drivers/staging/media/sunxi/
  cedrus, LWN https://lwn.net/Articles/752333/ — from the results, not opened; hantro — staging/media/
  hantro; s5p-mfc; the rk trees) — **these drivers are the best register reference**, if a foreign
  register-level sample is ever needed. Before OpenIPC/qemu-bench this would have been an empty item; now
  there are samples (item 4.2). [DOC]

### 4.8. i.MX8 ISP — no model

- Upstream hw/arm has the fsl-imx8mm/imx8mp machines (the API listing of item 1), but there is not a single
  ISP device upstream (hw/meson.build contains no "isp" subdirectory; the whole codec/ISP layer is absent).
  A search for "i.MX8 ISP qemu" gave no separate projects. [DOC]

### 4.9. Summary of item 4

Until this series, the public sample of "registers+DMA+host-codec+IRQ" was unique of its kind —
`expeed6_h264.c` at abaeyens. Now there are three classes: (1) **OpenIPC/qemu-bench — register-level models
of the encoders of camera SoCs with real CABAC/CAVLC/HEVC encoding** (the best donor), (2) ma1co/bionz_jpeg
(a host libjpeg, a decoder pattern), (3) virtio-video/virtio-media (a host V4L2, not a register level).
Register-level models of a Milbeaut encoder still exist nowhere — the protocol will have to be extracted
from the Z50 firmware, but the encoding engine itself can be taken ready-made from qemu-bench.

## 5. Milbeaut M-10V / EXPEED 6 documentation and GPL sources with codec/ISP/capture

### 5.1. Register manuals — still NOT publicly available (confirmed by this series)

- A search for ""Milbeaut" "hardware manual" SC2000 OR M10V OR MB86S22 register specification pdf"
  (2026-12-04): there are no register documents; only the briefs are public. The "SC2006A LSI Specification"
  was again not found (it matches the conclusion of doc. 47 §4.1 — document not included — and the series
  of 24.11: the only mention is the bibliography in the GP2 kernel's `Documentation/driver-api/clk-m10v.rst`,
  in our `sources\hypoxic_GP2-linux-4.19.124`). [DOC]
- The SC2000 brief (https://socionextus.com/wp-content/uploads/2017/07/SC2000__SNA-Info_high-res-.pdf,
  from the search results, not downloaded by me — **we already have it** in a6-docs, doc. 47 §4.3).
  The analysis by gethypoxic "Socionext GP1 Research, SC2000a, M10v"
  (https://gethypoxic.com/blogs/technical/socionext-gp1-sc2000a-study — from the results; the text is already
  saved in our [`a1-github\web\hypoxic_gp1_sc2000a_study.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a1-github/web/hypoxic_gp1_sc2000a_study.md)); a fresh fragment of it from
  a HERO6 teardown (opened 2026-12-04: https://gethypoxic.com/blogs/technical/gopro-hero6-teardown-preliminary):
  "GP1 is very close to a Socionext Milbeaut SC2000A EVB w/ RTOS" — an independent confirmation of the
  GP1↔EVB kinship and of the presence of a Cortex-M0 coprocessor. [DOC]
- An "SC2000A datasheet" beyond the brief does not exist. A "Milbeaut M-10V hardware manual" is not indexed.
  The conclusion of the earlier series (replace the manual with GPL sources) still stands. [DOC]

### 5.2. The Ricoh OSS portal — the COMPLETE list of archives (this is the main "datasheet without an NDA" on the M-10V)

The page https://www.ricoh-imaging.co.jp/english/products/oss/ (opened 2026-12-04, the full list
obtained; the base www.ricoh-imaging.co.jp). The key archives (only two are already downloaded,
`GRIV_121` and `GRIII_221`, into `sources\ricoh-imaging_oss\_tarballs\`): [DOC]

| Product | Versions | Direct link (path) |
|---|---|---|
| **PENTAX K-3 III Monochrome** | 1.00, 2.00–2.20 | `/japan/products/oss/k-3-3-mono/K3mkIIIMC_220.tar.gz` (2.20), `…/K3mkIIIMC_213.tar.gz` etc. |
| **PENTAX K-3 III** | 1.00–2.20 (23 versions) | `/japan/products/oss/k-3-3/K3mkIII_220.tar.gz` (2.20) etc. |
| **GR IV / GR IV HDF** | 1.01–1.21 | `/resources/japan/products/oss/gr-4/GRIV_121.tar.gz` etc. |
| **GR IV Monochrome** | 1.00–1.11 | `/resources/japan/products/oss/gr-4/GRIVMC_111.tar.gz` etc. |
| GR III / HDF | 1.00–2.21 | `/resources/japan/products/oss/gr-3/GRIII_221.tar.gz` etc. |
| GR IIIx / HDF | 1.00–1.71 | `/resources/japan/products/oss/gr-3x/GRIIIx_171.tar.gz` etc. |
| G900SE / II | 1.00–1.06 | `/japan/products/oss/g900se/G900SE_106.tar.gz` etc. |

- **An important correction to the series of 24.11:** in sub-investigation A1 `GRIIIx_141` and `K3mkIII_220`
  gave 404s — because they sit under `/japan/products/oss/…`, not under `/resources/…` (there only the "fresh"
  GR IV and GR III live). Now the paths are known exactly: the K-3 III, the K-3 III Mono and the G900SE are
  under `/japan/`.
- What is inside the archives (by the already downloaded GR IV/GR III): a Linux 5.15.182 kernel / the custom
  1.21.2, the stubby bootloader with the configs `config-sc2000-{rtos,rtos-2core,linux}.h`, busybox, systemd.
  **The K-3 III Mono is the only archive with a Milbeaut board of the Mono modification; by composition it must
  match the K-3 III 2.20** (the same SC2000A SoC). [DOC; the series of 24.11 + this list]

### 5.3. The mainline paths of the Milbeaut drivers (verified by raw links, opened 2026-12-04)

The base torvalds/linux (a GitHub mirror); all files GPL-2.0, Socionext 2018: [CODE]

| Driver | Verified direct link | What it gives for the Z50 |
|---|---|---|
| UART USIO | https://raw.githubusercontent.com/torvalds/linux/master/drivers/tty/serial/milbeaut_usio.c | the "ttyUSI" UART — our console path (matches the "verified Socionext UART source" of the K-3 III) |
| Clock controller | https://raw.githubusercontent.com/torvalds/linux/master/drivers/clk/clk-milbeaut.c | the M10V clock map (note: the file is flat in drivers/clk, NOT in a subdirectory) |
| HDMA | https://raw.githubusercontent.com/torvalds/linux/master/drivers/dma/milbeaut-hdmac.c | the M10V slave-DMA engine — a sample of DMA registers |
| XDMA | https://raw.githubusercontent.com/torvalds/linux/master/drivers/dma/milbeaut-xdmac.c | the second DMA engine |
| Timer | https://raw.githubusercontent.com/torvalds/linux/master/drivers/clocksource/timer-milbeaut.c | the system timer (socionext,milbeaut-timer) |
| SDHCI | https://raw.githubusercontent.com/torvalds/linux/master/drivers/mmc/host/sdhci-milbeaut.c | the card controller |
| EVB DT | https://raw.githubusercontent.com/torvalds/linux/master/arch/arm/boot/dts/socionext/milbeaut-m10v-evb.dts | the "socionext,milbeaut-m10v-evb" board + "socionext,sc2000a"; **there are NO display/panel nodes** — confirms "the display belongs to the RTOS" |

- **There is no codec/ISP/capture in mainline** — the tree has only clk/timer/serial/dma/mmc (+pinctrl).
  The Milbeaut SLVS-EC/MIPI-RX are absent from mainline. [CODE]
- We already have these files as a selection (`sources\linux-mainline-milbeaut\` — 10 files), i.e.
  no download is needed; the links are given for spot checks against future kernel versions.

### 5.4. The codec/ISP/capture drivers in the vendor Milbeaut trees — where to look pointwise

- **There is NO kernel-driver codec (H.264/H.265) in the public Milbeaut trees**: the encoder belongs to the
  RTOS world (GR IV: `camera-controller`, `camera-ipcu-spec` in /etc/revisions — userland daemons;
  the kernel has no VPU drivers). Therefore "direct links to the codec driver files" do not exist in the GPL
  trees — the encoder protocol can only be extracted from the firmware (our path) or the ready-made engine
  taken from qemu-bench (item 4.2). [DOC; consistent with 24.11]
- **Capture/ISP**: the closest is the GR III kernel (custom 1.21.2): `drivers/video/fbdev/mlb_ipcu_fb.c`,
  `drivers/video/fbdev/socionext/{disp8m-fb,disp8m-dpi,fdb,f_hdmi_tx14}.c`, `drivers/sniipcu/*`,
  `drivers/mailbox/{f_ipcu,snrtos_ipcu,ipcu_client}.c` — already extracted by us
  (`sources\ricoh-imaging_oss\GRIII_221\`). There is no Milbeaut MIPI-RX in the GR III/IV kernels (the RTOS
  owns the sensor). [DOC; the series of 24.11; the composition confirmed earlier by sub-investigation A1]
- **The GoPro HERO6/7 (GP1) GPL kernel**: the official OSS page — community.gopro.com/s/article/
  Open-Source-Software — a JS shell, does not render (opened 2026-12-04); https://gopro.com/en/us/legal/opensource
  — 403 (opened 2026-12-04); no direct links to the GP1 kernel found on the web (a search of 2026-12-04),
  and the hypoxic teardown gives no GPL links either (opened 2026-12-04). It matches the earlier conclusion
  of A1: "hypoxic has no separate repos with the GP1 kernel". If a GP1 GPL kernel was ever published — only
  on request via GoPro support. [DOC]
- **The Sony ZV-E10 GPL** — already in our sources (`sony-zve10-gpl-2.02`, a 3.0.27 kernel mach-cxd900x0); there
  is no codec/ISP there (all of it in the CP/RTOS), as in the Milbeaut trees. [DOC; the series of 03.12]
- **MB9AF1xx** (mentioned in the original question next to the M-10V) — this is the **Fujitsu FM3, Cortex-M3 MCU**
  family up to 144 MHz, now Infineon; unrelated to the M-10V codec; in our context a false trail
  (check: a search for FM3 MB9AF1xx, 2026-12-04; the Infineon FM3 page —
  https://www.infineon.com/products/microcontroller/32-bit-fm-arm-cortex-microcontroller/fm3-32-bit-arm-cortex-m3
  — from the search results, not opened). [DOC]

### 5.5. Other things confirmed in this series by documents

- The press release SC2000 = the 8th generation M10V (eu.socionext.com/nextnews/…, from the search results,
  not opened; we have a similar sn_pr set in a6-docs/datasheets). [DOC]
- The Design & Reuse page of the Milbeaut SC2000 (https://www.design-reuse.com/ip/view/MMV_334/…) —
  a marketing description of the IP, no registers (from the search results, not opened). [DOC]

## 6. Other people's experience of "a full camera emulator that writes video"

### 6.1. Arne Baeyens (qemu-expeed) — a blog post of 08.11.2026: there is NO video recording, but MIPU is partly modelled

- https://arnebaeyens.com/blog/2026/doom-on-nikon-z6ii (opened 2026-12-04): "Features currently
  supported include photo live view, menu navigation, image playback, still image capture, auto
  exposure"; "I've also emulated part of Nikon's 'MIPU' … so live view passes through the emulated
  RAW development pipeline rather than just a JPEG pasted into the display scanout memory". **The post says
  nothing about video recording and the H.264 encoder** (the expeed6_h264.c encoder is in his code — it
  apparently serves the live view; "writing the movie file" is not declared). The post date —
  08.11.2026; the repo https://github.com/abaeyens/qemu-expeed; "over 16k lines of QEMU C code" (LLM-
  assisted); the periphery "resembles GoPro GP1/GP2 SoCs"; DOOM boots as a T-Kernel task.
  The repo is already in our sources (`abaeyens_qemu-expeed`, updated 12.01 per the series of 03.12) — the
  blog adds only the statuses and the confirmation of the "GP1 likeness". [DOC]

### 6.2. WonderLantern — the only scene where video is really written in an emulator (EXPEED 7)

- **z63-qemu** README (https://raw.githubusercontent.com/WonderLantern/z63-qemu/main/README.md,
  opened 2026-12-04): "the capture models and the Wave5 (HEVC/AVC) encoder of WonderLantern's
  zr-qemu are in, but **no recording has completed on this body yet**"; the body MCU — a model of an
  STM32F4 (Cortex-M4); the TCG plugins z63log/z63watch/z63ftrace ("firmwares' own log calls to fw.log");
  the discipline: "an access that no model claims **stops the VM and prints the PC. It never returns an
  invented value**", everything declared is marked `DECLARED`, regressions — smoke.sh. The repo is already
  in our sources. [CODE-DOC]
- **z9-qemu** README (https://raw.githubusercontent.com/WonderLantern/z9-qemu/main/README.md, opened
  2026-12-04): "The shared devices and functional HE codec now have **complete ZR C1.11 two30-second
  Main10/R3D recording evidence**"; the caveat "This is not Z9 VIDEO qualification"; in Chinese:
  "整轮录像失败结果" — the full recording cycle with the original algorithms did NOT pass ("original codec
  arithmetic… not qualified"); the host dependencies: `libx265-dev libx264-dev libjpeg-dev`; it is written
  directly: "original ISP/DSP/codec algorithms remain unimplemented". I.e. the recording goes **through the
  host codecs x264/x265 + an own GPL "forward encoder"**, not through a restored camera algorithm. The repo
  is already in our sources (both copies: `WonderLantern_z9-qemu`, `s3lemming_z9-qemu`). [CODE-DOC]
- **zr-qemu** [NOTICE.md](../../NOTICE.md) (https://raw.githubusercontent.com/WonderLantern/zr-qemu/main/NOTICE.md,
  opened 2026-12-04): "functional forward encoder and C API bridge" — GPL-2.0-or-later; "Public
  x265/x264 encode diagnostic data and are not Nikon/RED implementations"; the HE inverse path — from
  the public LibRaw PR826 (LGPL-2.1). NEW for us: **`docs/recording-qualification221.json`**
  (https://raw.githubusercontent.com/WonderLantern/zr-qemu/main/docs/recording-qualification221.json,
  opened 2026-12-04) — a ready-made recording qualification template: `native_checks` (809/1027),
  `original_inputs_consumed`, the sha256 of the result/audit/binary (identical in two runs),
  menu roundtrips with per-state SHA-256, frame/duration counters, a byte-equality repeat-check,
  for R3D — `red_images` (6) and `minimum_green_rank_correlation` (~0.957); explicit
  `original_algorithms_verified: false`. **This is the best public acceptance checklist for "an emulator
  writes video" — to take for our U3 criteria** (doc. 47 §7.3). [CODE]
- **A NEW repo: `WonderLantern/zf-qemu`** — NOT in sources. README (opened 2026-12-04, raw): a machine
  of the Nikon Zf C3.01 on QEMU 10.2.4, devices from the Z9/Z6III/ZR work; a CLI launcher + a browser
  console (a localhost WebUI, LCD/EVF 3 fps), buttons/dials, SD booting; source-only, synthetic frames,
  no recording claims. [DOC]
- A search summary on zr-qemu (2026-12-04) further refines the statuses: the zr-qemu NOTICE — "Movie recording
  incomplete" (a limitation disclaimer), z63 — a Wave5 port without a completed recording, z9/ZR —
  "recording evidence" exists. To compare with the local `WonderLantern_zr-qemu` (in our sources, from the
  series of 03.12 it came as "really writes 4K HEVC Main10 and 6K R3D") — no contradiction: the recording is
  confirmed for the ZR configuration of the shared devices, NOT for a "physical" qualification. [DOC]

### 6.3. LuoStickmin (EXPEED 4/5) — validation prototypes, no recording

- All the key repos are already in our sources (`LuoStickmin_{D750,D780,D850}-QEMU`,
  `Nikon-Expeed-4-and-5-firmware-tool`, `E4_HQ_VID`, `FAILED_RESEARCHING`). From the web (a search
  2026-12-04): D750-QEMU = "QEMU validation prototype (M0), LCD dump, 1080p 64/60 Mbps bitrate
  patcher"; issue #2 (https://github.com/LuoStickmin/Nikon-Expeed-4-and-5-firmware-tool/issues/2,
  from the results, not opened) — the D7500 0112 validation moved to D850-QEMU. About video recording —
  nothing. [DOC]

### 6.4. RdWing — no new texts found

A search over the RdWing WriteUp articles gave no new materials (the repos are known, the Wave5/display
models already analysed in the series of 24.11/03.12: RdWing has a model of a Wave5-compatible VPU at
`0x16010000` with x265/x264 on the host and a file written by the firmware itself — doc. 47 §7.4).
[DOC; earlier series]

### 6.5. A synthesis of item 6

A complete "camera emulator → video file" exists publicly only at WonderLantern (ZR/Z9, EXPEED 7) and is
arranged the same way as our U3 plan: the encoder model accepts the firmware's commands, takes the frames
from the guest RAM, encodes **on the host (x264/x265 + an own GPL forward encoder)**, places the bitstream
and raises an IRQ; the firmware itself writes the file to the virtual card. Nobody (neither abaeyens, nor
LuoStickmin, nor Canon/ML, nor the Sony projects) has reached their own movie file on EXPEED 6.
Hence: our U3 is not "lagging behind", it is the cutting edge; what is missing — only the Z50 encoder
protocol, which exists nowhere on the web, and the encoding engine, which is now available at qemu-bench.

---

## Summary: what to download first (ranked)

Checked against the list of `<workspace>\mv10\sources\` (247 folders, one `ls` of 2026-12-04): none of the
items below is in sources. Nothing was downloaded into sources — recommendations only.

| № | What to download (repo/file/archive) | Where to | Why (justification) | Size estimate |
|---|---|---|---|---|
| **1** | **OpenIPC/qemu-bench** — https://github.com/OpenIPC/qemu-bench (the master branch) | `sources\OpenIPC_qemu-bench` | **The main donor for U3 (the encoder model)**: `qemu\hw\misc\hisi-vedu.c` — a code-verified sample of "MMIO registers + a DDR register image + DMA from guest RAM + a packet ring with WP/RP + a timer/IRQ + bitstream dumps"; `hantro-h264.c` + `hantro-h264-tables.h` + `hantro-h264-inter.c.inc` — **a real H.264 CABAC/CAVLC encoder with inter-frame encoding** (GPL-2.0+), `hevc-enc.c` — H.265; plus capture pipeline models (`hisi-vi/viu/mipi-rx/scene`, `gm-vcap/cap020/isp/3dnr/scaler`, `axera-vin/ivps`, `amb-dsp`, `ak-isp`, `fh-isp/csi`) — samples for our sensor/ISP/resizer; 147 machines, boots unmodified firmware; QEMU 10.2.0. No address match with the Z50 (HiSilicon/Novatek ≠ Milbeaut) — it is an architectural donor of engine and discipline, the protocol still has to be extracted from the EG1630 | the whole repo is small (hw/include/patches + docs; ~a few MB; setup.sh pulls QEMU separately — it need not be downloaded) |
| **2** | **ma1co/qemu** — https://github.com/ma1co/qemu (only `hw/arm/bionz.c` + `hw/{dma,misc,timer}/bionz_*` + `include/hw/...`) and **ma1co/openmemories-ci** — https://github.com/ma1co/openmemories-ci | `sources\ma1co_qemu` (sparse possible: only the bionz files), `sources\ma1co_openmemories-ci` | **The best "registers + guest-RAM + host-codec + IRQ" pattern** (`bionz_jpeg.c`: assembling a 0xa9 header from the guest q-tables, a libjpeg decode on the host, a per-channel IRQ); 5 Sony machines (CXD4108/4115/4132/**90014/90045**), a NAND "EXBL" parser; the CI repo will show which tests run the firmware; 26★/30★. Milbeaut-incompatible, but for comparison with sub-investigation E3 on Sony — the base | a QEMU 5.x fork is huge as a whole — download ONLY a sparse selection of the bionz files (tens of KB) + the CI repo (small) |
| **3** | **chocotan/a7c2-qemu** — https://github.com/chocotan/a7c2-qemu | `sources\chocotan_a7c2-qemu` | The most recent "camera emulator" of the Sony class (active 11.2026): the virtual card contract `rm-file-device.c` ("55 aa", BPB=length/512) — a direct reference to our criterion "the firmware writes the file itself"; the AP(QEMU)↔CP(native, peer-RAM + notify-IPC) pattern; tech docs 01–12 + progress journals with honest statuses; MIT, 12★ | medium (source/patches + python; no firmware) |
| **4** | **chocotan/zve10-qemu** — https://github.com/chocotan/zve10-qemu | `sources\chocotan_zve10-qemu` | A CXD90045 machine (the Sony generation closest to our ARMv7): 640×480 frames from the native AP, EventManager input; [`docs/setup.md`](../setup.md) — a recipe for unpacking the ZV-E10 2.03; MIT. To compare with the local `cokeenet_zve10-qemu` (another project on the same camera) | small |
| **5** | **Ricoh OSS: K-3 III and K-3 III Monochrome** — https://www.ricoh-imaging.co.jp/japan/products/oss/k-3-3/K3mkIII_220.tar.gz and https://www.ricoh-imaging.co.jp/japan/products/oss/k-3-3-mono/K3mkIIIMC_220.tar.gz | `sources\ricoh-imaging_oss\_tarballs\` (next to the already downloaded GRIV_121/GRIII_221) | K-3 III Mono is named explicitly in the original question; it is the third/fourth independent Milbeaut SC2000A example (after GR IV and GR III): a kernel + stubby; it will extend the comparison "what the SC2000A trees have in common" (and the check that Mono has the same absence of a codec in the kernel). A path correction: K-3 III/Mono/G900SE under `/japan/products/oss/…`, GR under `/resources/…` | large (~200+ MB each) — download only 2.20, not all versions |
| **6** | **nolan2628/ZVE10-Astra-Public** — https://github.com/nolan2628/ZVE10-Astra-Public | `sources\nolan2628_ZVE10-Astra-Public` | A 640×480 Morton Z-order RGBA4444 software rasteriser, a browser remote control, a Zig-shim toolchain (SONAME rewriting, 557 symbols) — methods for our "draw on the host + load into the guest"; 198★, GPLv3 | medium |
| **7** | **WonderLantern/zf-qemu** — https://github.com/WonderLantern/zf-qemu | `sources\WonderLantern_zf-qemu` | A new machine (Zf C3.01, EXPEED 7) with a browser console; devices from the Z9/Z6III/ZR work — a cross-check with our z63/zr copies and an extra source of device roles | medium |
| 8 (opt.) | `rust-vmm/vhost-device` → `staging/vhost-device-video` — https://github.com/rust-vmm/vhost-device | for reference | If we ever go the virtio-video way — a reference of a V4L2-m2m backend; otherwise not needed | small |
| 9 (opt.) | The HeptaPod `magic-lantern` `qemu` branch (Mercurial, not git!) — https://foss.heptapod.net/magic-lantern/magic-lantern/-/tree/branch/qemu/contrib/qemu | for reference | The largest base of "camera peripheral models" (EDMAC with geometry, MPU, file I/O) — but no codec there; a heavy Mercurial tree; take pointwise if the EDMAC techniques are needed | large |

Not to download (verified): the GoPro GP1 GPL kernel (not published — only via GoPro support),
`gopro.com/legal/opensource` (403), the GoPro community page (a JS shell), the upstream "hw/arm/milbeaut"
(does not exist), the ML mirrors on GitHub (no qemu part), `magiclantern_simplified` (without contrib/qemu),
virtio-media (crosvm-only, beside the point for us).

## An honest answer: does a complete model of the "sensor → ISP → encoder → MOV" pipeline for Milbeaut/EXPEED exist anywhere publicly

**No — it does not.** Across all six directions (items 1–6):

1. There is no official Milbeaut model in QEMU and there never was (verified via the API/history of the qemu
   repo and via qemu-devel); Socionext's proprietary simulator is not public; there are no UniPhier machines either.
2. Sony has no video pipeline model: ma1co — a JPEG decode on the host without recording; chocotan/a7c2 —
   recording declared in the README, but their own most recent tech doc records "capture_verified=false, not a
   single MP4/JPG obtained"; the zve10 emulators — only menus/frames.
3. Not a single camera (Canon's JPCORE is explicitly named non-emulatable; Fuji/GoPro/Ricoh/Hasselblad/Olympus/
   Sigma/Leica/Ambarella) has an emulator with video recording, except...
4. ...WonderLantern zr/z9 (EXPEED 7, NOT our chip): the recording works through host codecs (x264/x265) +
   their own GPL forward encoder, with an honest caveat "original codec arithmetic not
   implemented". It confirms our U3 plan and gives an acceptance template, but not a Milbeaut protocol.
5. Register documents of a Milbeaut encoder/ISP/capture (the SC2000A LSI Specification etc.) are still not
   publicly available (confirmed by a repeated search); the "datasheet without an NDA" — only the GPL trees
   of Ricoh (already downloaded, no codec in the kernels — the encoder is in the RTOS).
6. The protocol of the EXPEED 6 H.264 encoder (the 0x2407xxxx addresses of the Z50) is not described publicly
   anywhere: abaeyens has a model of the same block, but no comparison with the Z50 was made (doc. 47 §7.4);
   the others have no encoder at all.

**What this means practically**: the missing links of the Z50 pipeline exist publicly as building blocks, but
not as a ready model: (a) the encoding engine — take from OpenIPC/qemu-bench (hantro-h264/hevc-enc, GPL-2.0+);
(b) the "registers+DMA+ring+IRQ" frame — the same qemu-bench (hisi-vedu.c) + our local abaeyens
`expeed6_h264.c`; (c) the acceptance template — `recording-qualification221.json` at zr-qemu (already
downloaded); (d) what is missing and irreplaceable from the web — the exact addresses/registers/protocol of
the Z50 encoder and capture pipeline: they exist in no public source; they can only be extracted from the
EG1630 firmware (which we have started: the encoder_geometry_lab stand, 89 records).

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
