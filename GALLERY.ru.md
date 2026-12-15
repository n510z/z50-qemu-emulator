# z50-qemu-emulator · галерея: что показывает эмулятор

[English](GALLERY.md) · инструкция — [GUIDE.ru.md](GUIDE.ru.md)

Экраны, которые рисует **настоящая** прошивка C2.60 в QEMU. Сенсор и пиксели ISP — модели, поэтому вместо сцены — чёрный фон или тестовые полосы.

Метки: `[CAM]` — снято или измерено на камере, `[QEMU]` — настоящая прошивка в эмуляторе, `[UNI]` — настоящий ARM-код на стенде Unicorn/ПК, `[STATIC]` — расчёт, модель или макет без запуска. Картинки лежат в репозитории, здесь только ссылки на них.

## 1. `[QEMU]` Загрузка стоковой прошивки до видеорежима

<img src="images/boot-sensor-lv-overlay.png" width="640" alt="boot-sensor-lv-overlay.png">

Стоковая прошивка загрузилась до видеорежима: оверлей Live View (M, AF, остаток записи 01m31s) рисует код Nikon; сцены нет — модель сенсора не даёт картинку.

## 2. `[QEMU]` Live View с тестовыми полосами

<img src="workspace-2026-12-16/reports/s168-evidence/02-stock-after-viewlut.png" width="640" alt="02-stock-after-viewlut.png">

Live View с тестовыми цветными полосами вместо сенсора (S168): модель подаёт кадр, прошивка накладывает интерфейс 1080p60.

## 3. `[QEMU]` i-меню

<img src="workspace-2026-12-16/reports/s170-evidence/02-imenu-real-after-12s.png" width="640" alt="02-imenu-real-after-12s.png">

Настоящее i-меню поверх полос через 12 с после загрузки (S170).

## 4. `[QEMU]` Меню фотосъёмки

<img src="workspace-2026-12-16/reports/s169-evidence/03-menu-photo-shooting-clean.png" width="640" alt="03-menu-photo-shooting-clean.png">

Меню фотосъёмки без артефактов отрисовки (S169).

## 5. `[QEMU]` Экран ошибки захвата

<img src="images/boot-error-dialog.png" width="640" alt="boot-error-dialog.png">

Ошибка «Turn camera off and on again» в эмуляторе. Такой же экран камера показала на отказе захвата S23 `[CAM]` — эмулятор полезен, чтобы поймать её до прошивки камеры.

---

Ещё: `images/` и папки `workspace-2026-12-16/reports/s1xx-evidence`, `s2xx-evidence` (снимки клавиш `key-*.png`, кадры с виртуальной карты `fat-*.png`). Наше SD-меню и приложения — [../z50-sd-mods/GALLERY.ru.md](https://github.com/n510z/z50-sd-mods/blob/main/GALLERY.ru.md).
