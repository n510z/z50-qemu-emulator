# REPORT — sub-investigation E1 "inventory" (2026-12-04)

[Русская версия](E1-REPORT.ru.md)

> Archival document. Original: C:\tmp\z50-r3\work\e1-inventory\, 2026-12-04.

Task: a complete census of the 247 folders of `<workspace>\mv10\sources\` by one criterion — is there an
emulator, or data for the sensor → ISP → encoder → MOV pipeline of the Z50 emulator. Method and results — in
[E1-INVENTORY.md](E1-INVENTORY.md), row-by-row data — [E1-inventory.csv](E1-inventory.csv), raw material —
`lists\` (git ls-files / ls of every folder).

Key findings (summary):
1. Emulators with QEMU machines of cameras — 30+ (36 counting hybrids). A complete functional pipeline
   "Bayer → ISP functionality → Wave5 encoder → file on exFAT" is proven only in `WonderLantern_zr-qemu`
   (ZR C1.11: 2×30 s of 4K HEVC Main10 and 6K R3D; the encoder is host-side x264/x265, "functional", not
   register-level). Z8/Z9 — the same set of devices.
2. Register-level EXPEED 6 models (the SoC class of the Z50) exist only in `abaeyens_qemu-expeed`:
   `expeed6_h264.c` (17.6K), `iip_model.c` (30K, ISP), `mipu_model.c` (19.5K, video codec), `sensor_model.c`,
   `fe_model.c`, `jpeg_model.c`, `expeed6_disp.c`. Per the README, video recording is "partially, file has
   empty frames" — the shell is there, the stream is not.
3. A Z6II set of models with real DMA and ISP statistics — `new-Beginner_z62-qemu` (CaptureWork), but native
   encoding/recording is level D (not implemented), video is software H.264 640×424.
4. No folder contains a complete native pipeline inside the firmware; the "Nikon MOV specification" is
   described in practical terms in `waiw18_video-to-camera-mov` (an ISO-BMFF subset, GOP, field alignment —
   实测).
5. For E2a (abaeyens)/E2b (Nikon-QEMU)/E3 (Sony/GoPro/Pentax/Milbeaut) — priorities in §3–§5 of
   [E1-INVENTORY.md](E1-INVENTORY.md).
6. State: full checkout 225, tree only 6 (`scanfsec_--_hasselblad-x-unleashed`, `keowu_--_sjcam`,
   `PacoZhou1_--_Open-Hasselblad`, `gopro_OpenGoPro`, `i-am-shodan_PHDK`, `scanfsec_--_cim-diffs-public`),
   empty git 1 (`Thresher1861_NikonAIControl`), non-git 11, .md files 4.

Files: [E1-inventory.csv](E1-inventory.csv) (247×10), [E1-INVENTORY.md](E1-INVENTORY.md), `lists\`
(249 listings), `table.tsv`, `analysis.json`, `readmes.txt`, `model-dirs.txt`, `checkout-state.txt`
(locally in `<tmp>\z50-r3\work\e1-inventory\`, a copy of the results is in this folder).

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the temporary directory of the workstation `C:\tmp`.
