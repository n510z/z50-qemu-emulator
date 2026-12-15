# z50-qemu-emulator · инструкция (сборка 15.12.2026)

[English](GUIDE.md) · все документы — [DOCS-INDEX.ru.md](DOCS-INDEX.ru.md) · что нового с 07.12 — [UPDATE-2026-12-16.ru.md](UPDATE-2026-12-16.ru.md)

[QEMU] В [S169](workspace-2026-12-16/S169-STATUS-RU.md) прошивка открывала MENU и записывала MOV на виртуальную SD по вызову API записи. Этот опыт не проверял нажатие REC. В [S170](workspace-2026-12-16/S170-STATUS-RU.md) i-меню открыли после диагностического сброса флага.

QEMU 10.2.4 с моделью Nikon Z50 (EXPEED 6 / Milbeaut M-10V). Исполняет **настоящую** прошивку C2.60 (стоковую или нашу):
загрузка до экрана, меню, Live View, запись MOV на виртуальную SD, объектив и FTZ. Сенсор, ISP-пиксели, звук и тайминги — модели.

<!-- gallery-block -->
## Наглядно

<img src="images/boot-sensor-lv-overlay.png" width="380" alt="boot-sensor-lv-overlay.png"> <img src="workspace-2026-12-16/reports/s170-evidence/02-imenu-real-after-12s.png" width="380" alt="02-imenu-real-after-12s.png">

`[QEMU]` Загрузка прошивки до видеорежима · `[QEMU]` i-меню.

Все картинки с подписями — [GALLERY.ru.md](GALLERY.ru.md).

## 1. Установка (Windows x64)

**Из одного клона окно камеры не запустится.** Каталог releases/emulator-windows содержит документацию. Готового QEMU и DLL в нём нет.

1. Откройте [рабочую папку](workspace-2026-12-16/). Все пути ниже отсчитываются от неё. Для сборки используйте отдельную копию исходников. [Генератор](workspace-2026-12-16/emulator/prepare_z50.py) меняет дерево QEMU.
2. Разместите [WonderLantern/z30-qemu](https://github.com/WonderLantern/z30-qemu) в `upstream/z30-qemu`. Нужны `qemu/`, `COPYING`, `tools/rsp.py` и `tools/display_session.py`. Распакуйте QEMU 10.2.4 в `emulator/.build/qemu-10.2.4` и подготовьте libfdt. [Версии и контрольные суммы](docs/setup.ru.md).
3. В MSYS2 MINGW64 с GCC, Python, Ninja, GLib и Tk выполните `bash emulator/build-windows.sh`. Ожидаемый результат — `emulator/.build/build/qemu-system-arm.exe`. [Подробности сборки](docs/build.ru.md).
4. Для запуска нужен собственный распакованный EG. Замените путь `C:\Z50\EG1630WO.BIN` ниже на свой. Пакет обновления Nikon целиком не подходит. Нужен также `emulator/hardware-inputs/nor-s159/nor-13e80000.bin`, соответствующий записи `0x3b` в [манифесте](workspace-2026-12-16/emulator/hardware-inputs/nor-s159/nor-partitions.json). В публичной версии есть только манифест.
5. В PowerShell из рабочей папки установите `py -3.12 -m pip install numpy pillow`. Проверьте входы командой `py -3.12 check_live_inputs.py --firmware C:\Z50\EG1630WO.BIN`. Если есть пропуски, остановитесь. Проверка сверяет SHA-256 NOR, но не моделирует загрузку. Для своего видео нужен PyAV или FFmpeg.

## 2. Запуск

```powershell
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN            # таблица Open Gate 3:2 на «сенсоре»
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN -VideoFile C:\Videos\sample.mp4                          # своё видео на сенсор
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN -LiveView                                                # Live View S179, объектив 50 мм
.\run-live-camera.ps1 -Firmware C:\Z50\EG1630WO.BIN -FtzStream -SaveCard C:\tmp\z50-new.img                  # FTZ + запись на копию карты
```

Всегда указывайте `-Firmware`: путь по умолчанию в скрипте относится к рабочей папке автора.

| Ключ | Что делает |
|---|---|
| `-Firmware PATH` | образ `EG1630*.BIN` |
| `-VideoFile synthetic\|файл\|папка кадров` | источник картинки сенсора (по умолчанию синтетическая таблица) |
| `-SdImage PATH` | образ FAT32 (по умолчанию `C:\tmp\sd-4gb.img`, создаётся сам) |
| `-SaveCard PATH` | писать на новую копию карты (исходный образ не меняется) |
| `-LutFile PATH` | `.cube` для модели View-LUT |
| `-LiveView`, `-FtzLiveView`, `-FtzStream`, `-PacedFtz`, `-VirtualLens`, `-Ftz` | профили Live View/объектива/FTZ (экспериментальные, S179–S188) |
| `-EncodeInput`, `-IipGrid`, `-AllIntra` | экспериментальная подача кадров в IIP/H.264 |
| `-Selector movie\|photo`, `-ModeDial P\|S\|A\|M\|AUTO` | положение переключателя фото/видео и диска режимов |
| `-NoDispLut`, `-NoLiveBridge`, `-UsbIdle`, `-Spi3Idle`, `-LvDiagnostics`, `-KeyWord8`, `-IcountShift` | диагностика (см. комментарии в скрипте) |

## 3. Управление в окне LCD

| Клавиша | Кнопка камеры |
|---|---|
| стрелки | мультиселектор |
| Enter | OK |
| Esc или `m` | MENU |
| `i` | i |
| `r` | REC (видео) |
| пробел | спуск |
| `d` | удаление |
| щелчок по экрану | касание |
| кнопки под экраном | Fn1, Fn2, ISO, главный и вспомогательный диски |

Перед REC дождитесь в строке состояния **Ready 3, Lock 0, SD OK**; перед повторным REC — **Prep 3**; закрывайте окно при **Prep 0**.
Закрытие окна останавливает QEMU. Сеансы пишутся в `C:\tmp\z50-sessions` (переменная `Z50_SESSION_DIR`).

## 4. Карта, дополнения, MOV

- Новая карта: `py -3.12 emulator\create_sd.py C:\tmp\sd.img --size-mib 4096`; содержимое — [`emulator\fat_list.py`](workspace-2026-12-16/emulator/fat_list.py).
- SD-дополнения (меню, LUT): скопируйте файлы из [../releases/luts-and-sd-addons/card-addons-XL](https://github.com/n510z/z50-open-gate/tree/main/collection/releases/luts-and-sd-addons/card-addons-XL) в образ карты и запустите сборку WP…XM.
- Запись MOV сценарием (без окна): `py -3.12 emulator\record_mov_demo.py --firmware <BIN> --preset 1080p-colorbars|4k-compact|opengate-s144 --output C:\tmp\demo.MOV`.
- Проверка MOV: `ffprobe C:\tmp\demo.MOV` — размер, число кадров, частота.

## 5. Тесты и пересборка QEMU

- Тесты моделей и сценариев: `emulator\test_*.py` (например `test_s168_upgrades.py`, `test_s190_*.py`), запускать из папки `emulator`.
- Пересборка QEMU после правки C-моделей (MSYS2 mingw64 в `C:\msys64`, исходники QEMU 10.2.4 и оверлей): `prepare_z50.py`, затем
  `rebuild_fast.py` (~50 с). Полная сборка с нуля — [build.ru.md](docs/build.ru.md), установка окружения — [setup.ru.md](docs/setup.ru.md).
- Свежие исходники устройств — [patches/qemu-overlay-2026-12-15](patches/qemu-overlay-2026-12-15), [patches/models-2026-12-15](patches/models-2026-12-15).

## 6. Что эмулятор умеет и чего нет

| Работает (`[QEMU]`) | Нет / только модель |
|---|---|
| загрузка C2.60 и наших сборок, MENU, i, касания | реальные пиксели ISP, шум, цвет сенсора |
| Live View, объектив 50 мм, FTZ + Sigma 18–35 | автофокус по-настоящему |
| запись MOV 1080p, 4K25/30, Open Gate 3216×2160, 3840×2560, 4176×2784 25p; UHD 40p | реальные тайминги IIP/ISP (очередь 4096×2560 на камере — см. open-gate) |
| виртуальная SD FAT32, MOV читается ПК | звук (тишина) |
| модель View-LUT и MIPU Real-LUT | HDMI, Wi-Fi, Bluetooth |

Результат эмулятора — не результат камеры. Сводка покрытия — [`workspace-2026-12-16/docs/EMULATOR-COVERAGE-2026-12-11-RU.md`](workspace-2026-12-16/docs/EMULATOR-COVERAGE-2026-12-11-RU.md),
ограничения и правила — [capabilities-limits.ru.md](docs/capabilities-limits.ru.md), [SAFETY.ru.md](SAFETY.ru.md).

## 7. Куда смотреть дальше

| Тема | Документы |
|---|---|
| хронология и результаты этапов S158–S230 | [DOCS-INDEX.ru.md](DOCS-INDEX.ru.md), разделы «Этапы» |
| Open Gate в эмуляторе и на камере | [../z50-open-gate/GUIDE.ru.md](https://github.com/n510z/z50-open-gate/blob/main/GUIDE.ru.md) |
| устройство прошивки и видеотракта | DOCS-INDEX → «Устройство прошивки» |
