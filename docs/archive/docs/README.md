# Attempt to port Wonder Lantern to the first-generation Nikon Z50

[Русская версия](README.ru.md)

> Archival document. Original: %USERPROFILE%\Desktop\emulator workspace, 2026-10-30 to 2026-11-04.

## Current: S89 does not finalise the file; S90-r1 for localisation, 2026-11-04

[Current status and the evidence map](OPEN-GATE-STATUS-20261104.md).
The S89 control closes ordinary 4K; the 3968 experiment remains in state 2, including
when the filter is kept until Stop ends. The cause of the hang is not established yet.
S90-r1 and instructions (output/open-gate-s90-r1/INSTALL-RU.md — document not included) adds only the RAM marks
of early stop and finalisation; it is not verified on the camera. The best confirmed
shooting variant remains S57 with pasp, not a true 3:2 file without stretching.

The emulator takes the IMP rectangle into account and checks the agreement of the quarter/eighth
buffers by executing the selected EG ([`emulator/downstream_contract_lab.py`](../../../workspace-2026-12-16/emulator/downstream_contract_lab.py)).
End-to-end live view and recording are still not confirmed. An analysis of the new user
document: applicability of the links ([research/OPEN-GATE-DOCUMENT-20261104-RU.md](../../../workspace-2026-12-16/docs/research/OPEN-GATE-DOCUMENT-20261104-RU.md) — document not included).

## Current: emulator v11 ported, S78/S79 on the camera, 2026-11-03

The index of all documentation: [docs/INDEX](INDEX.md).
The emulator from `%USERPROFILE%\Desktop\emulator` (v10 + v11 measurements) was ported into the
project: 261 tests passed in its folder, QEMU was rebuilt here from the ported
sources; the backup of the replaced files is `emulator/backups/before-v11-port-*.zip`,
the list is `reports/v11-port-*.json`. The best verified open gate is still
S57. Width 3446 (S71–S79): the resizer passes a frame at b=738, but the double IMP
gives status 0x2000 and the recording hangs ([analysis](IMP-2000-INVESTIGATION.md)).
S79 on the camera: USB disappeared ~2 s into the recording, the snapshot was lost; the client was fixed
to read it first ([report](S79-CAMERA.md)).

## Current: S59/S60 — the true 3328×2160 resolution instead of pasp, 2026-11-01

S57 was verified on the camera: open gate 4K is recorded, pasp 56:65 is in place,
all frames are alive. S58-r1 recorded all the dumps from the camera. Resource 0x3b is real,
but the AVC parameters did not get into the dump: by the moment of the snapshot the object had already been freed.
All the places where a 4K clip gets the 3840×2160 size were found.
S59 (probe) and S60 (3328×2160 without pasp) (output/open-gate-s60/INSTALL-RU.md — document not included),
[analysis](../emulator/OPEN-GATE-REAL-RESOLUTION.md). After the v8 audit the emulator was
installed into the project, 133 tests pass ([audit](../emulator/AUDIT-V8.md)).
100 % of the height is not there yet (97.9 %, the cause is described in the analysis).

## Earlier: S37 — the RAW capture window in 4K at the full height, 2026-10-31

The S34–S36 logs: the matrix in 4K reads the whole 3:2 frame, but the RAW capture window
is passed from the driver settings according to the old 4K mode. S37 — EG1630T9.BIN (output/open-gate-s37/INSTALL-RU.md — document not included)
replaces this window with the full height (verified in the emulator on the firmware code).
Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: S35 — 4K receives the sensor settings of the full-frame mode, 2026-10-31

The S34-diag log: the matrix in 4K works in mode 21 (3728 lines), and the RAW capture
block is set up according to the old 4K mode (186/3174), because the sensor settings
are selected by the request type. S35 — EG1630T6.BIN (output/open-gate-s35/INSTALL-RU.md — document not included)
(1 byte) gives the 4K settings block the native request of mode 21.

## Earlier: the matrix in 4K reads the full height, S34 — capture at the full height, 2026-10-31

The S33-diag log from the camera: in 4K the matrix reads 3728 lines (a full 3:2), but the
capture kept 3174. S34 — EG1630T4.BIN (output/open-gate-s34/INSTALL-RU.md — document not included)
changes one instruction so that the 4K capture also takes 5600×3728.
Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: S33 records as ordinary 4K, the S33-diag check, 2026-10-31

S33 recorded 4K and 1080p without errors, but the picture is standard.
S33-diag (output/diag-s33/INSTALL-RU.md — document not included) will show how many lines the matrix really
reads in 4K. A third-party archive of emulator v2 was analysed and not integrated
(in detail in the analysis — [research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md), document not included).

## Earlier: S32 found the bottleneck, the open gate attempt S33, 2026-10-31

S32: in 1080p with S24 the sensor and processing work at 30 fps, the frames are lost by the
1080p encoder, then the whole pipeline stalls. S33 — EG1630T2.BIN (output/open-gate-s33/INSTALL-RU.md — document not included)
— the first open gate attempt through the working 4K pipeline: S13 + 4K reads the full height
of the matrix (mode 21, 5600×3728). 1080p and photo are unchanged.
Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: S31 on the camera, the logger S32, 2026-10-31

S31 showed: in 1080p open gate, several seconds into the recording, the whole
capture pipeline stops (all live buffers at once), not only the encoder; 4K is alive.
Reading the `0x8…` buffers on the camera is safe.
S32 — EG1630T1.BIN (output/diag-s32/INSTALL-RU.md — document not included) measures every 33 ms
the recording rate of 16 buffers. Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: the emulator improved, the logger S31, 2026-10-31

An MMIO journal with PC/LR and a search of polling loops was added, along with a check
of the cache contract of the loggers and a check of photo-mode safety. The MMU map
shows that the `0x8…` buffers are accessible to the processor.
S31 — EG1630T0.BIN (output/diag-s31/INSTALL-RU.md — document not included) dumps the slot memory
of all the pools, including `0x8…`. Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: S29 on the camera, the logger S30, 2026-10-31

S29 covered the preview and the whole 1080p recording: buffer 0x1b, which we patched since
S19, is not used during recording (it holds the factory filler). The frames go
through other buffers. S30 — EG1630SZ.BIN (output/diag-s30/INSTALL-RU.md — document not included)
dumps the whole buffer table in 4K and 1080p for comparison.
Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: S28 on the camera, the logger S29, 2026-10-31

The S28 tests in bright light and in the dark gave the same ~5 fps and a freeze,
so it is not about the shutter speed. The logs showed that the "1080p recording" hook
fires when the recording **stops**. S29 — EG1630SY.BIN (output/diag-s29/INSTALL-RU.md — document not included)
starts the measurements already when entering video mode. Analysis ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included).

## Earlier: S27 on the camera, the logger S28, 2026-10-31

**There is no ready open gate.** The S27 logger fired on the camera for the first time: WK/WT
were written. However, it wrote to the card already after the end of the clip. The frame analysis
corrected the earlier conclusion: S24 and S27 in 1080p give only ~5 new frames/s,
a smeared frame every other frame and a freeze after ~3–4 s, not "15 fps of good
video". Both buffer slots of 0x1b are written with stride 1392. The new diagnostic
S28 — EG1630SX.BIN (output/diag-s28/INSTALL-RU.md — document not included) writes during recording
a time series into memory with cache cleaning, and to the card only afterwards.
Analysis and checks ([research/DIAG-S28-RU.md](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md) — document not included). The clip check:
[`tools/analyze_movie_frames.py`](../../../workspace-2026-12-16/tools/analyze_movie_frames.py).

## Earlier: S26 analysed, S27 tests the logger, 2026-10-31

**There is still no ready open gate.** S24 gave the full 3:2 area every other frame;
S26 left no logs on the camera. The cause was reproduced in the full QEMU:
a change of the task quantum and its launch were confused. The fixed diagnostic
S27 — EG1630SW.BIN (output/diag-s27/INSTALL-RU.md — document not included) really writes and closes
the logs on a virtual FAT card through the firmware core. Two runs, a 530800-byte
file, all 8 artificial windows matched. On the camera S27 is not verified yet;
fixing the logger does not fix the distorted frames of S24.

The current analysis, T-Kernel and the research guide ([research/TKERNEL-S27-RU.md](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md) — document not included).
The extended guide to the Z50 firmware and the emulator ([research/Z50-FIRMWARE-MANUAL-RU.md](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md) — document not included)
combines the ABI, SMP, flags, memory/DMA/cache, SD, the video pipeline and the archive library.
The hardware-verified base of ordinary recording is S13. The old reviews below are kept
as history; the "not verified" marks in them do not cancel the later hardware failures.

## Historical review of S16-r1

**There is no ready open gate yet.** A new experimental firmware was built,
S16-r1 — EG1630SG.BIN (output/open-gate-s16-r1/INSTALL-RU.md — document not included), SHA-256
`aeb9739c8e54e5fe7f90cfbc412ac7b9e0a5d221d336edf72193f9dd8cb9e70a`.
On top of the verified S13 and the S14 experiment, the full area in six FHD capture
packages and a consistent selection of the stock ISP line 1388×926 are implemented.
The statistics and the encoder output are not yet consistent for 3:2 recording; the build is
not verified on the camera. What was changed, the checks and the next steps (research/OPEN-GATE-S16-RU.md — document not included).
The camera-verified base remains S13. The S16 draft `305a683b…` is rejected;
use only the corrected **S16-r1** for research.

## Earlier review: open gate research, 2026-10-30

**Summary and open gate plan — the beginning of [research/OPEN-GATE-RU.md](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md) (document not included).**
The atlas of the existing exports (reports/firmware-atlas/INDEX.md — not included in the repository) combines 160
C/ASM exports with addresses, SHA-256 and decompiler warnings.

In short: there is no ready build with open gate. It was established how the matrix delivers the frame for
4K (5600×3174 lines), 1080p and photo LV (3:2, 1864×1242), all the tables that will have
to be changed were found, as well as the map of the EXPEED 6 blocks. The experimental **S14**
was built (`output/install-safe/EG1630SE.BIN`, 1080p from the photo LV readout) — **not verified on the camera**.
In the emulator: launching live view from z7-qemu (+ a NOR-flash model); on 30.10 the check
of the sensor version (0x23) passed, the whole MCU family-1 dialogue (requests 1/8/10/12) and the MCU serial line.
**Step 22: the rollback mechanism from live view found completely** — the instant FrontEnd response
to op-4 (the gate `0x101432fe`: the property `0x1a0b` empty) sends the notification `0x04150004`,
the receiver `0x101fcd40` publishes upon it the shim `0x1020501d` = "mode 0" — hence the rollback
of the service and the power automaton. The watchdog "CapStWD" (`0xc23879b0`, limit `0x13ec` ticks) is
the timeout insurance. Next: what fills `0x1a0b` and the check of the op-4 completion,
the PREPRO exception (resource `0x29`, manager `0xc18db65c+0x24`), then the commands to the matrix
(channels 6/8) and the readout window; verify S14 on the camera.

According to the user's hardware reports, S11 records 4K High/Normal, S13 shows
High/Normal/Low with captions at first opening, all the values are recorded.
These confirmations concern quality/bitrate, not open gate. The results of the early
bench are preserved below; the current details are in the report above and the emulator README.

## Recording bench without reflashing the camera

The [recording bench and the emulator instructions](../emulator/README.md) was added. It takes
the saved EG images, executes the connected chain of ARM functions and shows the address
of the fault. **This is not yet a full video-recording emulator.** Passing a separate function
or a start check is no longer considered proof that the camera will record a clip.

- Comparison of 13 images, 260 scenarios (reports/recording-lab.md — not included in the repository): the stock firmware,
  D1/D2 and S0–S9; 10 video modes, both quality values.
- The map of the related constraints (reports/video-map.md — not included in the repository) and
  machine-readable tables, addresses, units and link candidates (reports/video-map.json — not included in the repository).
- Ghidra is installed locally. The C-like code of the stock firmware (reports/ghidra-stock/INDEX.md — not included in the repository)
  and S8 (reports/ghidra-s8/INDEX.md — not included in the repository), named fields, instructions and function links.
  Launching the export: [`tools/decompile_z50.ps1`](../../../workspace-2026-12-16/tools/decompile_z50.ps1).
- QEMU accepts S0–S9 and `--firmware path`, connects a virtual FAT32 card
  in snapshot mode; virtual menu commands and an experimental RAW input are available.

The D2/S1–S4 failures were reproduced on a large card: `0x1026cbe6` rejects a time above
the old boundary. S5 passes this check. **S7/S8 in 4K normal also pass it**:
their failure on the camera is not localised yet. In S8 the values 144/120 reach the encoder
parameter block, but the hardware encoding is not executed.

In the full QEMU the virtual card is detected by the controller. The UI initialisation is
not finished yet: `normal` does not change the quality property, opening the quality page
does not return within the set time. Connecting a RAW file so far gives zero
frame transfers. These results are recorded as gaps of the model, not as the health
of the firmware. Reports: `reports/qemu-s8-*.log`, `emulator/.local/*/session.json`.

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython emulator/recording_lab.py --all-safe --free-gib 256
& $nikonPython -m unittest discover -s emulator -p test_recording_lab.py -v
```

**A correction to the earlier conclusions:** S8 is a repair attempt; its 48 old checks
tested only reading a table row. They did not prove the start of recording.
The user's confirmation for S5 refers to recording longer than 30 minutes; it is not a
laboratory verification of a full 125-minute file. The historical
results of the early builds are preserved below; their statuses must be read with this section in mind.

## Archive of the early builds

**New build v7:** the blocking of "Video Quality" in 4K fixed (menu rule 0x48), the EG1630V7.BIN file and the installation procedure (output/install-v7/INSTALL-RU.md — document not included). Build: [`tools/build_video_v7.py`](../../../tools/build_video_v7.py), check: [`tools/verify_video_v7.py`](../../../workspace-2026-12-16/tools/verify_video_v7.py).

**Build v6:** three bitrate profiles for 4K and Full HD in the menu, the EG1630V6.BIN module file and instructions (output/install-v6/INSTALL-RU.md — document not included). Build: [`tools/build_video_v6.py`](../../../workspace-2026-12-16/tools/build_video_v6.py), check: [`tools/verify_video_v6.py`](../../../workspace-2026-12-16/tools/verify_video_v6.py). Not tested on the camera.

**Build v5:** a video quality menu of three items (4K 60/120/180 Mbit/s) by the WonderLantern Z50 method (ha1vk) (VIDEO-V5-RU.md — document not included). Includes v4: the recording limit raised to the structural ceiling of the firmware (VIDEO-V4-RU.md — document not included). An experimental EG, not an installable package.

**Build v3:** a built-in handler of three profiles, 625 checks of ARM code and the actual result of the loading attempt (VIDEO-V3-RU.md — document not included). This is an experimental EG; the installable container and the three-item menu are not ready yet.

**Continuation of the video research:** the 4K quality selection, the 60-minute experiment, the prototype of three bitrates and the card speed check (VIDEO-V2-RU.md — document not included). The new results are located separately in `output/video-v2/`; the description below refers to the first fixed Full HD builds.

**Two experimental modified EG modules for Z50 C 2.60** were obtained. The fixed Full HD bitrate increase was ported. The source image, the checksums, all the changes and the execution of the stock video-parameter reading function were verified.

**This is not yet a ready verified firmware for installation into the camera.** No full update package with a verified header was created, installing a separate EG on a Z50 was not verified, the camera was not connected. These files are intended for further research. The porting of all the Z30/Z6 extensions is not finished.

## Result files

| File | Content |
|---|---|
| Moderate bitrate (output/z50-c260-balanced.experimental.eg.bin — not included in the repository) | A self-contained EG module, 31 404 090 bytes |
| High bitrate (output/z50-c260-high.experimental.eg.bin — not included in the repository) | A self-contained EG module, 31 404 090 bytes |
| Report of the moderate variant (output/z50-c260-balanced.experimental.eg.json — not included in the repository) | Addresses, original and new bytes, SHA-256 |
| Report of the high variant (output/z50-c260-high.experimental.eg.json — not included in the repository) | Addresses, original and new bytes, SHA-256 |
| Checks (reports/verification.json — not included in the repository) | 90 checks of the execution of the stock ARM code |
| [Builder](../../../tools/build_z50.py) | A reproducible build only from the exact Z50 2.60 original |
| Verification script (tools/verify_z50.py — not included in the repository) | Unicorn, comparison of all the entries and the buffer boundaries |
| Unpacking and analysis (reports/firmware-analysis.json — not included in the repository) | Modules, their sizes and hashes, search results |
| Disassembly (reports/z50-disassembly.txt — not included in the repository) | The Z50 code on which the conclusions are based |
| Repository snapshots (reports/source-snapshots.json — not included in the repository) | All 11 repositories and the exact Git commit IDs |
| Author's discussions (reports/upstream-issues.json — not included in the repository) | Issues/PR and the comments of Z30, Z6 and the key-tool |

The values below are the **maximum / average target bitrate, Mbit/s**, not measurements of the recorded files:

| Video mode, HIGH quality | Nikon | Moderate | High |
|---|---:|---:|---:|
| 1080p 60/50 | 56 / 48 | 84 / 70 | 108 / 90 |
| 1080p 30/25/24 | 28 / 24 | 48 / 40 | 72 / 60 |

The builds use fixed values. There is no profile switch in the menu. The 4K, 100/120p, slow motion, Normal quality, resolution, frame rate, GOP and duration-limit modes remained original.

## Which original was taken

According to the [official Nikon Z50 catalogue](https://downloadcenter.nikonimglib.com/en/products/526/Z_50.html), the latest available version for the first generation is **C 2.60 of 23.04.2025**. "The first version" in the request was interpreted as the first generation of the Z50 camera, not firmware 1.00 and not the Z50II.

The [official Z_50_0260.bin](https://download.nikonimglib.com/archive7/7lhGs007FRpa07LBmsY183TvKr69/Z_50_0260.bin) was downloaded, 31 972 272 bytes. SHA-256:

```text
69745c9e8f3156e936918e62a4a1fad18e7078e9ea3b95d8b8e08144b1542e49
```

The hash matched the known Z50 2.60 in `nikon-fw-key-tool/extract_key.py`. To restore the common XOR mask, the [official Z30 1.20](https://download.nikonimglib.com/archive7/0tErF003na2o07Cel9919YVUzB70/Z_30_0120.bin) was used, with a check of both SHA-256 provided by the author: the container and the EG. The obtained keys were not substituted into the sources; the mask is derived from the verified source file at run time.

The container structure, the module boundaries, the CRC of each module and the CRC of the container were successfully verified for the Z50:

| Z50 module | Size with CRC |
|---|---:|
| `ex1630_021000.bi` | 524 290 |
| `_tpt01_0091.bin` | 43 700 |
| `eg1630_026000.bi` | 31 404 090 |

The source main module has SHA-256 `57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1`. The originals are saved separately in `firmware/`; no files were written to the camera or to the memory card.

## What was studied of the author's

All 11 public repositories of the organisation were downloaded. For the projects most relevant to the task, the sources, the build instructions, the verification documents and the discussions were studied. For the others — the purpose, the limitations and the entry points; this is not a line-by-line audit of the whole QEMU.

| Project | Value for the Z50 |
|---|---|
| [wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30) | The main source material: verifiable patches, unpacking, the EG module, functions and tests |
| [WonderLantern-z6](https://github.com/WonderLantern/WonderLantern-z6) | Z6 C3.80: sound and long exposures, separate binary cores; no ready sources of a portable builder in this snapshot |
| [nikon-fw-key-tool](https://github.com/WonderLantern/nikon-fw-key-tool) | The container format, the common XOR mask, the CRC check; the stock header solver is designed for Z8/Z9 |
| [z30-qemu](https://github.com/WonderLantern/z30-qemu) | Modelling of the Z30 interface with external help at boot; no Z50 profile |
| [z6-qemu](https://github.com/WonderLantern/z6-qemu) | An experimental Z6 machine, useful as an example of memory and peripheral layout |
| [z7-qemu](https://github.com/WonderLantern/z7-qemu) | The original platform of a number of emulators; tied to the Z7 |
| [z9-qemu](https://github.com/WonderLantern/z9-qemu) | Another architecture and model; research of RAW/ISP/interface, not Z50 patches |
| [zr-qemu](https://github.com/WonderLantern/zr-qemu) | Research of ZR emulation; not directly applicable to the Z50 |
| [z63-qemu](https://github.com/WonderLantern/z63-qemu) | A Z6III emulator, separate CPU/MCU/Linux and peripherals |
| [e7-bird-network](https://github.com/WonderLantern/e7-bird-network) | Reproducing the EXPEED7 bird-detection neural network on a computer; not a ready Z50 autofocus extension |
| [.github](https://github.com/WonderLantern/.github) | The organisation description |

In [Z30 issue #14](https://github.com/WonderLantern/wonder-lantern-z30/issues/14) there are reports of installing a self-contained EG on a Z30 and a Z fc. They do not prove that the build under study is accepted by a Z50. In [issue #12](https://github.com/WonderLantern/wonder-lantern-z30/issues/12) the need to find the addresses and structures anew for another model was separately confirmed. In [Z6 #1](https://github.com/WonderLantern/WonderLantern-z6/issues/1) the removal of 29:59 is discussed; the author's promise is not a ready patch for the Z50.

## Feature status after the Z50 research

| Feature | Result of this attempt |
|---|---|
| Bitrate increase | **Implemented offline**, two fixed profiles, checks on the Z50 code performed |
| Bitrate selection in the menu | Not ported: it depends on the common system of additional menus and settings persistence |
| Slow motion extension | The constant `180000` ms was found at `0x1026EFFC` and the instruction reading it `0x1026EEE4`; the file-count function `0x1026EE52` was found. No changes made: the capacity of the MOV/MP4 container tables of exactly the Z50 must be checked |
| Extension of ordinary recording | Not implemented. Both boundaries must be checked: the recording stop and the internal limit of the packer, including the index tables |
| M900 | The common getter `0x100C487C` was found. The property `0x11A3` exists, but the descriptor differs from the Z30: type 6 instead of 7; the same `movw r0,#0x11A3` command was not found. The purpose of the property and the Z50 long-exposure path are not established |
| Shutter sound | Not ported. The addresses of the audio services, shooting events, queues, file operations and the Z50 interface are needed |
| SD modules | Not ported. Verified memory allocation, the inter-core cache and the Z50 menu are required |
| Histogram + level + info | The gate candidate `0x1040DB82` was found; the status field differs (`0x192` in the Z50 against `0x196` in the Z30). Transferring the address alone is not enough |
| MTP-fast | A strong builder candidate `0x1053C0DC` was found; the acquire/release check, object ownership and a comparison of the USB responses are still needed |
| Video orientation | The getter candidate `0x101AF4CE` and configure `0x102C4EDA` were found; the matrix binding, its life cycle and a check of all the directions are still needed |
| Photo proportions / XPAN / mask | Not ported. The frame processing, the JPEG/NEF previews, the live view and the playback of the Z50 must be connected |
| Zebra in photo | A ready match of the two callback functions was not found; the common menu system is not ported either |
| Wi-Fi profile 7 | The only matching row `AA / 7 / 7` was found at `0x112B6D60`. It was not changed: the match of the table consumers and the result of the Z50 driver operation are not verified |

The results of the heuristic search in `homology-candidates.json` are **candidates**, not confirmed addresses for patching. For example, the first slow-length candidate `0x10428524` was not accepted: upon disassembly it turned out to be insufficiently similar. The real reference to the slow motion constant was found separately. This shows why automatic address replacement by a short signature is unsuitable.

The [Z30 documentation on bitrate and duration](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/bitrate-slowmo-uncap.md) describes the overflow of the index tables and file corruption when the limits are increased excessively. The 25-minute slow motion limit of the Z30 cannot be automatically considered acceptable for the Z50.

## Why the bitrate increase could be ported

A single full match of **840 bytes** was found: 30 records of 28 bytes. In the Z30 the table is placed at `0x10713154`, in the Z50 — at `0x106459CC`. The match covers all the fields, not only similar bitrate numbers.

In the Z50 the stock index selection is at `0x103542DC`, the record copying — `0x103543C4`. The reference from this function to the found table was verified. In Unicorn the original selection and copying functions and a real ARM memcpy at `0x10172FB4` are executed, without replacing memcpy with Python code.

Five u32 pairs were changed at the offsets relative to the extracted EG:

```text
0x625A88  1080 60p HIGH
0x625AC0  1080 50p HIGH
0x625AF8  1080 30p HIGH
0x625B30  1080 25p HIGH
0x625B68  1080 24p HIGH
```

These are 40 bytes of the permitted fields and two CRC bytes. In each variant 34 bytes actually differ including the CRC; the rest of the bytes match. The module size is preserved, no additional executable code was added.

## The checks performed and the limits of the result

- SHA-256 of the originals and of the extracted modules.
- The container structure and all its CRCs.
- The full identity of the original Z30/Z50 video table and the reference to it from the Z50 function.
- The original bytes of all five replacements, non-overlap and boundaries.
- The CRC of the modified EG and a check of the full binary diff.
- Byte-for-byte reproducibility of the build and the reverse restoration of the original EG.
- **90 executions of the stock function**: 30 records × original / moderate / high profile; including the service 720p records.
- For each call: the whole record, the guard bytes around the output buffer, the restoration of the stack and the callee-saved registers.
- A builder refusal for a truncated EG, a modified EG and an EG of another model.

These checks confirm the change of the table and its reading by the stock code. **They do not confirm the acceptance of the update by the camera, the boot of the whole system, the codec operation on hardware, the real bitrate, heating, the card speed or the integrity of long recordings.**

SHA-256 of the finished modules:

```text
balanced: 5e50ba3a132ff4470ef2057d9fbcf3490f15016c4d413dc92f34d98d2de7c598
high:     944579152e8983c59cc2e55cb047e5b48f96780fce225a9efd913f941f64b170
```

## The full container and installation

The stock `nikon-fw-key-tool` restores the header only for Z8/Z9. For the Z50 this path cannot be enabled by removing the model check.

In the studied Z50 code a call of the header-check configuration was found: `0x101B924E → 0x101C0806`. It receives the pointer `0x10000088`, which lies outside the extracted EG (`0x10020000–0x11E1303A`). This is an observation, not a statement about the impossibility of restoring the key: further analysis of the corresponding memory/bootloader is required. A verified Z50 header key was not obtained in this work.

An ordinary `Z_50_0260.bin` with modified content and the old header was not created. The names of the research EGs deliberately differ from the stock update name. The confirmed EG installation process on the Z30/Z fc cannot be declared a Z50 verification.

## Reproduction on this computer

In PowerShell from this folder:

```powershell
$nikonPython = '%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $nikonPython -X utf8 tools/inspect_firmware.py
& $nikonPython -X utf8 tools/verify_z50.py

# The builder refuses to overwrite existing files.
& $nikonPython -X utf8 tools/build_z50.py --profile balanced --output output/repeat-balanced.experimental.eg.bin
& $nikonPython -X utf8 tools/build_z50.py --profile high --output output/repeat-high.experimental.eg.bin
```

Another Python needs NumPy, Capstone 5.0.9 and Unicorn 2.1.4. In the current folder the dependencies are installed isolated in `python-libs/`; NumPy is available in the indicated Python. Keystone 0.9.2 is installed for studying the author's code, but the current bitrate builder does not need it. The `upstream/` snapshots must be kept: the decoder, the validator and the verified byte-replacement mechanism are imported from them.

## Further work

1. Confirm the mechanism of accepting a self-contained EG by exactly the Z50 and the available recovery path before the physical tests.
2. Check short recordings of both profiles on a Z50, their parameters and integrity; then check stopping, the card/space and long recordings.
3. For the new features, port the ABI, RAM, properties and callback functions separately. The presence of EXPEED6 alone does not provide this.
4. For removing the limits, research the index tables and the Z50 packer separately. For M900, first determine the correct property and the stock long-exposure path.

This is an independent research port. The original WonderLantern licences are preserved in the cloned repositories. The original firmware and the extracted Nikon data remain the user's local materials; this work publishes nothing.
