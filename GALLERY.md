# z50-qemu-emulator · gallery: what the emulator shows

[Русская версия](GALLERY.ru.md) · guide — [GUIDE.md](GUIDE.md)

Screens drawn by the **real** C2.60 firmware in QEMU. The sensor and ISP pixels are models, so instead of a scene you see black or test bars.

Tags: `[CAM]` — captured or measured on the camera, `[QEMU]` — the real firmware in the emulator, `[UNI]` — real ARM code on the Unicorn/PC stand, `[STATIC]` — a calculation, model or mock-up, nothing ran. The images live in the repository; this page only links them.

## 1. `[QEMU]` Stock firmware boots into movie mode

<img src="images/boot-sensor-lv-overlay.png" width="640" alt="boot-sensor-lv-overlay.png">

The stock firmware booted into movie mode: the Live View overlay (M, AF, 01m31s remaining) is drawn by Nikon code; no scene — the sensor model gives no picture.

## 2. `[QEMU]` Live View with test bars

<img src="workspace-2026-12-16/reports/s168-evidence/02-stock-after-viewlut.png" width="640" alt="02-stock-after-viewlut.png">

Live View with test colour bars instead of the sensor (S168): the model feeds a frame, the firmware draws its 1080p60 interface over it.

## 3. `[QEMU]` The i menu

<img src="workspace-2026-12-16/reports/s170-evidence/02-imenu-real-after-12s.png" width="640" alt="02-imenu-real-after-12s.png">

The real i menu over the bars 12 s after boot (S170).

## 4. `[QEMU]` Photo shooting menu

<img src="workspace-2026-12-16/reports/s169-evidence/03-menu-photo-shooting-clean.png" width="640" alt="03-menu-photo-shooting-clean.png">

The photo shooting menu without drawing artefacts (S169).

## 5. `[QEMU]` Capture error screen

<img src="images/boot-error-dialog.png" width="640" alt="boot-error-dialog.png">

The "Turn camera off and on again" error in the emulator. The camera showed the same screen on the S23 capture failure `[CAM]` — the emulator helps to catch it before flashing a camera.

---

More: `images/` and the `workspace-2026-12-16/reports/s1xx-evidence`, `s2xx-evidence` folders (key screenshots `key-*.png`, frames from the virtual card `fat-*.png`). Our SD menu and apps — [../z50-sd-mods/GALLERY.md](https://github.com/n510z/z50-sd-mods/blob/main/GALLERY.md).
