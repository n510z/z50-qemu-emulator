# z50-qemu-emulator · guide (build of 2026-12-15)

[Русская версия](GUIDE.ru.md) · all documents — [DOCS-INDEX.md](DOCS-INDEX.md)

[QEMU] In [S169](workspace-2026-12-16/S169-STATUS-RU.md) the firmware opened MENU and wrote MOV files to the virtual SD through recording API calls. That run did not test the REC key. In [S170](workspace-2026-12-16/S170-STATUS-RU.md) the i-menu opened after a diagnostic flag reset.

QEMU 10.2.4 with a Nikon Z50 model (EXPEED 6 / Milbeaut M-10V). Runs the **real** C2.60 firmware (stock or ours): boot to the
screen, menus, Live View, MOV recording to a virtual SD card, lens and FTZ. Sensor, ISP pixels, audio and timing are models.

<!-- gallery-block -->
## At a glance

<img src="images/boot-sensor-lv-overlay.png" width="380" alt="boot-sensor-lv-overlay.png"> <img src="workspace-2026-12-16/reports/s170-evidence/02-imenu-real-after-12s.png" width="380" alt="02-imenu-real-after-12s.png">

`[QEMU]` Firmware boots into movie mode · `[QEMU]` The i menu.

All pictures with captions — [GALLERY.md](GALLERY.md).

## 1. Installation (Windows x64)

**A clone alone cannot open the camera window.** The releases/emulator-windows folder contains documentation. It provides no QEMU executable or DLLs.

1. Open the [workspace](workspace-2026-12-16/). Paths below are relative to it. Use a separate QEMU source copy because the [generator](workspace-2026-12-16/emulator/prepare_z50.py) modifies it.
2. Place [WonderLantern/z30-qemu](https://github.com/WonderLantern/z30-qemu) in `upstream/z30-qemu`. Keep `qemu/`, `COPYING`, `tools/rsp.py` and `tools/display_session.py`. Extract QEMU 10.2.4 into `emulator/.build/qemu-10.2.4` and prepare libfdt. See [versions and checksums](docs/setup.md).
3. In MSYS2 MINGW64 with GCC, Python, Ninja, GLib and Tk, run `bash emulator/build-windows.sh`. Expect `emulator/.build/build/qemu-system-arm.exe`. See [build notes](docs/build.md).
4. Supply an extracted EG image. Replace `C:\Z50\EG1630WO.BIN` below with your path. A packaged Nikon update cannot be used directly. The launcher also needs `emulator/hardware-inputs/nor-s159/nor-13e80000.bin` matching item `0x3b` in the [manifest](workspace-2026-12-16/emulator/hardware-inputs/nor-s159/nor-partitions.json). Only the manifest is public.
5. In PowerShell in the workspace, run `py -3.12 -m pip install numpy pillow`. Run `py -3.12 check_live_inputs.py --firmware C:\Z50\EG1630WO.BIN`. Stop if any input is missing. The check verifies the NOR digest without booting QEMU. Custom video requires PyAV or FFmpeg.

## 2. Running

```powershell
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN            # 3:2 Open Gate chart on the "sensor"
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN -VideoFile C:\Videos\sample.mp4                          # your video on the sensor
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN -LiveView                                                # S179 Live View, 50 mm lens
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN -FtzStream -SaveCard C:\tmp\z50-new.img                  # FTZ + recording to a card copy
```

Always pass `-Firmware`: the script's default path refers to the author's workspace.

| Switch | Does |
|---|---|
| `-Firmware PATH` | `EG1630*.BIN` image |
| `-VideoFile synthetic\|file\|frame folder` | sensor picture source (default: synthetic chart) |
| `-SdImage PATH` | FAT32 image (default `C:\tmp\sd-4gb.img`, created automatically) |
| `-SaveCard PATH` | write to a new card copy (the source image stays unchanged) |
| `-LutFile PATH` | `.cube` for the View-LUT model |
| `-LiveView`, `-FtzLiveView`, `-FtzStream`, `-PacedFtz`, `-VirtualLens`, `-Ftz` | Live View/lens/FTZ profiles (experimental, S179–S188) |
| `-EncodeInput`, `-IipGrid`, `-AllIntra` | experimental frame feed into IIP/H.264 |
| `-Selector movie\|photo`, `-ModeDial P\|S\|A\|M\|AUTO` | photo/video selector and mode dial |
| `-NoDispLut`, `-NoLiveBridge`, `-UsbIdle`, `-Spi3Idle`, `-LvDiagnostics`, `-KeyWord8`, `-IcountShift` | diagnostics (see comments in the script) |

## 3. Controls in the LCD window

| Key | Camera button |
|---|---|
| arrows | multi-selector |
| Enter | OK |
| Esc or `m` | MENU |
| `i` | i |
| `r` | REC (movie) |
| space | shutter |
| `d` | delete |
| click on the screen | touch |
| buttons below the screen | Fn1, Fn2, ISO, main and sub dials |

Before REC wait for **Ready 3, Lock 0, SD OK** in the status line; before another REC — **Prep 3**; close the window at **Prep 0**.
Closing the window stops QEMU. Sessions go to `C:\tmp\z50-sessions` (variable `Z50_SESSION_DIR`).

## 4. Card, add-ons, MOV

- New card: `py -3.12 emulator\create_sd.py C:\tmp\sd.img --size-mib 4096`; contents — [`emulator\fat_list.py`](workspace-2026-12-16/emulator/fat_list.py).
- SD add-ons (menus, LUTs): copy files from [../releases/luts-and-sd-addons/card-addons-XL](https://github.com/n510z/z50-open-gate/tree/main/collection/releases/luts-and-sd-addons/card-addons-XL) into the card image and boot a WP…XM build.
- Scripted MOV recording (no window): `py -3.12 emulator\record_mov_demo.py --firmware <BIN> --preset 1080p-colorbars|4k-compact|opengate-s144 --output C:\tmp\demo.MOV`.
- Check the MOV: `ffprobe C:\tmp\demo.MOV` — size, frame count, rate.

## 5. Tests and rebuilding QEMU

- Model and scenario tests: `emulator\test_*.py` (e.g. `test_s168_upgrades.py`, `test_s190_*.py`), run from the `emulator` folder.
- Rebuild QEMU after editing C models (MSYS2 mingw64 in `C:\msys64`, QEMU 10.2.4 sources and the overlay): `prepare_z50.py`, then
  `rebuild_fast.py` (~50 s). Full build from scratch — [build.md](docs/build.md), environment — [setup.md](docs/setup.md).
- Current device sources — [patches/qemu-overlay-2026-12-15](patches/qemu-overlay-2026-12-15), [patches/models-2026-12-15](patches/models-2026-12-15).

## 6. What the emulator can and cannot do

| Works (`[QEMU]`) | Missing / model only |
|---|---|
| boot of C2.60 and our builds, MENU, i, touch | real ISP pixels, noise, sensor colour |
| Live View, 50 mm lens, FTZ + Sigma 18–35 | real autofocus |
| MOV recording 1080p, 4K25/30, Open Gate 3216×2160, 3840×2560, 4176×2784 25p; UHD 40p | real IIP/ISP timing (the 4096×2560 backlog on the camera — see open-gate) |
| virtual FAT32 SD, MOV readable on a PC | audio (silence) |
| View-LUT and MIPU Real-LUT models | HDMI, Wi-Fi, Bluetooth |

An emulator result is not a camera result. Coverage summary — [`workspace-2026-12-16/docs/EMULATOR-COVERAGE-2026-12-11-RU.md`](workspace-2026-12-16/docs/EMULATOR-COVERAGE-2026-12-11-RU.md),
limits and rules — [capabilities-limits.md](docs/capabilities-limits.md), [SAFETY.md](SAFETY.md).

## 7. Further reading

| Topic | Documents |
|---|---|
| chronology and results of stages S158–S230 | [DOCS-INDEX.md](DOCS-INDEX.md), "Stages" sections |
| Open Gate in the emulator and on the camera | [../z50-open-gate/GUIDE.md](https://github.com/n510z/z50-open-gate/blob/main/GUIDE.md) |
| firmware and video path internals | DOCS-INDEX → "Firmware and video path internals" |
