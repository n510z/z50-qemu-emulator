# Upstream repositories: what exists and how to obtain

[Русская версия](upstream-repos.ru.md)

← [Table of contents](../README.md)

The QEMU tree is not part of this repo — it is assembled from upstream. The
list is verified against the local upstream mirror (the mirror roots are in
"Provenance" at the end) and the E1–E4 audit of 2026-12-04.

## Already downloaded (in the local mirror)

| Directory | What it is | Role for the Z50 |
|---|---|---|
| `emulator/upstream/wonder-lantern-z30` | WonderLantern Z30 (EXPEED 6) | the base: the Z50 model is generated from it |
| `emulator/upstream/z30-qemu` | Z30, same engine | TG pulses, 4-channel handshake, MCU SPI; `nikon-z30-isp*.h` — the "descriptor → NV12 → IRQ" transaction |
| `emulator/upstream/z6-qemu` | Z6 (EXPEED 6), continuous LV | the reference for an honest live-view start (`--photo-liveview`, SDES/RAW/ISP/LCD) |
| `emulator/upstream/z7-qemu` | Z7 | model comparison |
| `emulator/upstream/z5mod` | a Z5 modification | comparison |
| `emulator/upstream/nikon-fw-key-tool` | firmware key tool | obtaining the decoded EG |
| `mv10/sources/abaeyens_qemu-expeed` | abaeyens, Z6II (EXPEED 6) | **`qemu/expeed6_h264.c` — the encoder register protocol, matches the Z50 driver** (commit b0d6d4a verified) |

## Exists but not downloaded

| Repository | What it gives | Needed? |
|---|---|---|
| [WonderLantern/z5-qemu](https://github.com/WonderLantern/z5-qemu), `z30-qemu`, `z63-qemu`, `zr-qemu` (the WonderLantern org; also z6/z7/z8/z9/zf) | EXPEED 6/7 models; **only EXPEED 7 (zr/z9/z8) actually records a movie**: `nikon-z9-wave5.h` + `nikon-wave5-codec.h`, 2×30 s (4K HEVC Main10) | zr/z9/z8 — yes, for the recording architecture; the rest — optional |
| [OpenIPC/qemu-bench](https://github.com/OpenIPC/qemu-bench) | a real in-tree encoder: `hantro-h264.c` (53 KB), `hantro-h264-inter.c.inc` (89 KB), `hevc-enc.c` (74 KB), the `hisi-vedu.c` framework; parses the guest driver's SPS/PPS and encodes itself | only for plan step 3 (a real encoder instead of a frame copy); downloaded? no — the decision is still open |
| [abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed) | see above (already downloaded to [`mv10/sources`](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.md)) | yes — the encoder protocol |
| Sony: `bionz-x-research/qemu-a6400`, chocotan/a7c2-qemu (fx30), `cokeenet/zve10-qemu`, ma1co/qemu + OpenMemories | techniques, not code: "constant registers to match driver expectations", "unknown → stop and print PC", the `bionz_jpeg.c` template | no (mirror-useful, but none reached the encoder) |
| Milbeaut: `m10v_mono` (the K-3 III Mono GPL kernel), `hypoxic_gopro-HERO7`, `m10v_multimedia_server` | PRO-pipeline register headers (`im_pro.h`, 13 263 lines), the pipeline task list, the pipeline handles | for a future ISP model "with pixels"; the Z50 base addresses are different |

## How to obtain

1. `git clone` from GitHub (URLs above) — into a separate `sources\` folder of
   the workspace, not inside [`emulator/`](../workspace-2026-12-16/).
2. QEMU 10.2.4 — the archive from qemu.org, SHA-256 checked against
   [NOTICE.md](../NOTICE.md) ([setup.md](setup.md), §1).
3. Check licenses: the WonderLantern and abaeyens models are GPL-2.0-or-later
   (compatible with QEMU); the WonderLantern README states "original ISP/DSP/codec
   algorithms remain unimplemented".

## Family resemblance (what matches where)

- EXPEED 6 = Z50/Z30/Z5/Z6/Z6II/Z7/Z7II/D780 — one architecture, different
  device profiles; the model is generated from z30 profiles (`prepare_z50.py`).
- The Z50 encoder = the same protocol as the abaeyens Z6II (the `0x24070000`
  window).
- Recording (EXPEED 7): "frame from guest RAM → host codec → bitstream to
  guest RAM → IRQ → the firmware itself writes the file" — transfers to the
  `0x2407xxxx` registers.

## Provenance

- workspace: `Z:\proshivka\emulator\upstream\` — the local mirror of the WonderLantern upstream models (the "Already downloaded" table).
- workspace: [Source index (`sources`)](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.md) — the local mirror of the other external sources (incl. `abaeyens_qemu-expeed`).
