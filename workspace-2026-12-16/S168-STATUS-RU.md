# S168: тулчейн установлен, QEMU пересобран, сняты 4 блокера UI (АКБ, 4 ГБ SD, TFTTILT, live-видео + View-LUT), 10.12.2026

**Статус:** автономный штатный экран видеосъёмки (**нормальная ориентация, без «Err», без перечёркнутого REC, питание AC, остаток `[17m16s]`**, живое движущееся 3:2 Open Gate видео под реальным OSD + аппаратный View-LUT JDSDISP3A) **подтверждён в пересобранном QEMU**. Запись `.MOV` самой прошивкой по кнопке REC и отрисовка полного экрана MENU **пока не подтверждены** (честные границы ниже).

## 1. Установленный тулчейн на Windows-хосте

- **MSYS2 + MinGW64** (`C:\msys64\mingw64\bin`): `gcc 16.2.0`, `ninja 1.13.2`, `glib2 2.90.2`, `pixman`, `pkgconf`, `tk 8.6.18` (`wish.exe`), `zlib`, `zstd`, `make`.
- **Python 3.12.10** (`%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe`): `pillow 13.0.0`, `numpy 2.5.5`, `unicorn 2.1.4`, `capstone 5.0.9`, `keystone-engine 0.9.2`, `pyelftools 0.33`.
- **FFmpeg 9.1** (`ffmpeg`, `ffprobe`, `ffplay`).
- Пересборка QEMU автоматизирована скриптом [`emulator/rebuild_fast.py`](emulator/rebuild_fast.py) (~50 с).
- Актуальный бинарник: `emulator/.build/build/qemu-system-arm.exe` (SHA-256 `7263d0bacc26e5b3864d494a0523c0360705f402c08dd9e5bcee9e2377d4988a`, сверяется с `z50-build.json`: `source_matches_build_manifest: true`, `binary_matches_build_manifest: true`). Бэкап S167 сохранён как `qemu-system-arm-s167-backup.exe`.

## 2. Четыре снятых блокера (почему в S167 был красный АКБ, «Err», «--m--s» и заблокированное меню)

| # | Что было в S167 | Первопричина в коде прошивки C2.60 | Исправление (строго opt-in `Z50_*`) | Подтверждённый результат в QEMU |
|---|---|---|---|---|
| 1 | Красный пустой значок АКБ (0 делений) | Без NOR-таблиц батареи (`0x30`/`0x1a`) `0x101f9850` при `DAT_c235833c==0` отдаёт 0 мВ / 0 делений | `z50_input.battery_info_body(full_battery=True)`: `body[4]=2, body[6]=1` (декодер `0x102428e2` → ветка AC 9000 мВ / 4 деления в `0x101f9850`) | Значок **сетевого питания (вилка AC)** на LCD, 0 предупреждений об АКБ ([`test_s168_upgrades.py`](emulator/test_s168_upgrades.py) Unicorn + живой QEMU) |
| 2 | `[--m--s]`, «Err», перечёркнутые REC и камера | Карта 512 МиБ + неактивный захват приводили к `recordable_time_ms == 0` и запрету записи | 4 ГиБ FAT32 SDHC (`create_sd.py --size-mb 4096`) + `Z50_V6_SENSOR/FRAME/RESIZER_MODEL` | **`[🎥 17m16s]`** (`0xfcee0 = 1 036 000 мс` в `0xc288fc70+0xbc`), `0xc18e70c0 = 1`, `0xc18e70c4 = 0`, «Err» и перечёркнутый REC исчезли |
| 3 | **Камера загружалась в режим селфи (отзеркаленный OSD, заблокированы MENU / i!)** | Задача `TFTTILT` (`0x10252722` / `0x10252760`) читает датчик Холла наклона экрана: **GPIO ресурс `0x5F` = `0x04282018` бит 2 (`0x0004`)**. Низкий уровень `0` → возврат `2` (экран откинут на 180° — режим автопортрета!), высокий `1` → возврат `1` (обычное положение). В QEMU пин читал `0` | `Z50_TFT_TILT_NORMAL=1` в `z50_exmcu_test_access` и `z50_setup_access` ([`prepare_z50.py`](emulator/prepare_z50.py)), включён по умолчанию в `z50_input.shooting_env()` | Панель переключилась с `Z50_PANEL_TX 1c02` (зеркало) на **`1c00`** (норма); отобразился **полный штатный экран видеосъёмки Z50** (`M`, `MF`, `1080p60`, `WB A1`, `PicCtrl A`, аудиометры L/R, `[hand AF]`, `[i]`, `WIDE`, `MIC A`, `AC`, `F--`, `[S]`) |
| 4 | `shooting_env()` зависал в `SVCLENS` (питание 0) | `shooting_env()` удалял `Z50_EXMCU_SYSTEM_PUSH` и слал статус один раз до ответов R8/R10/R12 → бесконечные повторы `channel 13 cmd 4` | В `z50_input.shooting_env()` сохранён `Z50_EXMCU_SYSTEM_PUSH` | Стабильная загрузка [`live_camera.py`](emulator/live_camera.py) до **питания 4** и OSD |

## 3. Новые подсистемы эмулятора (все opt-in)

1. **Кодер H.264 EXPEED 6 ([`emulator/models/nikon-z50-h264.h`](emulator/models/nikon-z50-h264.h), `Z50_H264_MODEL=1`):**
   - База `0x24070000`, **исправлен GIC IRQ `106 → 110`** (`0x6E`).
   - Динамические SPS/PPS/IDR/P_SKIP из `0xE00`/`0xE04` с `frame_cropping_flag`, чтение `0xD08` (макроблоки), fallback банка 1 на `0x498`, защита от переполнения банка (`IDR_PCM` либо бит-точный `IDR_DC` с `Intra16x16DCLevel` CAVLC `TotalCoeff=0`), опция `Z50_H264_ALL_INTRA=1`, контроль аппаратного бюджета EXPEED 6 (`1.31M MB/s` и `width > 3840`).
   - **Проверено реальным `ffprobe -v error` (0 предупреждений/ошибок)** на трёх потоках: **1920×1080**, **3840×2160 (4K)** и **3840×2560 (Open Gate 3:2)**.
2. **Подача движущегося видео на виртуальную матрицу ([`emulator/models/nikon-z50-frame-device.h`](emulator/models/nikon-z50-frame-device.h), [`emulator/video_source.py`](emulator/video_source.py), `Z50_FRAME_VIDEO`, `Z50_LCD_LIVE_BRIDGE=1`):**
   - Формат `.z50vid` (32 Б заголовок `Z50V` + кадры RGGB12 LE16) из любого `.mp4`/`.mov` (через `ffmpeg`), папки PNG/JPG (Pillow) или встроенной анимированной таблицы **`synthetic`** (с явными верхними/нижними полосами зоны 3:2 Open Gate).
   - Поддержка полноэкранного **3:2 `720×480` NV16/NV12** в `z50_lcd_present_camera` и моста `Z50_LCD_LIVE_BRIDGE=1` (демозаика с учётом активного соотношения сторон `720×480` 3:2 vs `720×404` 16:9 поверх студийно-чёрного `Y <= 0x12` буфера).
3. **Аппаратный View-LUT JDSDISP3A (`Z50_DISP_LUT_MODEL=1`, `prepare_z50.py`):**
   - Применяет 3×32 12-битную гамма-таблицу из реальной SRAM `0x24052000` (GTBLA) / `0x24052100` (GTBLB), управляемую `LTBLASET` (`0x201444C0`, биты 9 `GMEN`, 10 `GMTSL`), **строго к видеослою ДО альфа-композитинга OSD**.
   - **Подтверждено в живом QEMU** (`reports/s168-evidence/01-stock-before-lut.png` → `02-stock-after-viewlut.png`): голубая полоса `(1, 212, 212) → (3, 151, 65)`, зелёная `(1, 212, 1) → (3, 151, 0)`, при этом все значки OSD остались чисто белыми.
4. **Open Gate прошивка S144 (`output/open-gate-s144/EG1630WE.BIN`):**
   - Загружена в пересобранном QEMU до питания 4, маски `0x4000`, `720×480` NV16 и полного нормального OSD поверх движущегося 3:2 видео (`reports/s168-evidence/03-opengate-s144.png`).
5. **Удобный запуск и GUI:**
   - Обновлены `lcd_window.tcl` (полный пульт Z50 + телеметрия) и добавлен однокомандный лаунчер **`run-live-camera.ps1`** (сам настраивает `PATH`, `Z50_SESSION_DIR`, создаёт 4 ГиБ SD-карту и запускает `live_camera.py`).

## 4. Пройденные тесты (все зелёные)

- `test_s168_upgrades.py`: **4/4 OK** (движение `.z50vid`, Unicorn-проверка 4 делений / 9000 мВ, GCC + `ffprobe -v error` 0 ошибок на 1080p/4K/3840×2560 Open Gate, консистентность `shooting_env` и `z50-build.json`).
- `test_z50_c_models.py`: **11/11 OK** (включая `gcc -fsyntax-only -Wall -Wextra -Werror` на `nikon-z50-display.c`).
- `test_lcd_camera_layout.py`: **4/4 OK** (попиксельная сверка NV12 + OSD).
- `test_boot_battery.py` (2/2), `test_boot_lens.py` (2/2), `test_boot_health.py` (3/3), `test_boot_calibration.py` (4/4), `test_orientation_device.py` (1/1), `test_orientation_variant.py` (1/1), `test_z50_device_dispatch.py` (1/1), `test_camera_input.py` (6/6), `test_camera_console.py` (4/4), `test_frame_device.py` — **все OK**.

## 5. Честные границы (что ещё не смоделировано)

1. **Кнопка MENU и переход в приложение меню (`0xc1833138`):** нажатие `MENU` штатно доходит по всей цепочке (`key_worker → 0x10058d6d → 0x10090eb6 → 0x10090f0a`) и переключает активное приложение с Live View (`0xc1824ef8`) на меню (`0xc1833138`), после чего буфер OSD `0xed127000` заливается чёрным фоном (`color=ff000000`), но отрисовка пунктов меню пока не завершается (следующий этап — отладить ожидание `0xc1833138` / `Z50_PANEL_TX` и таймера автоотключения ~30 с).
2. **Полная автономная запись `.MOV` по кнопке `REC`:** кнопка `REC` доходит до `0x101454c2` (`capture: check movie preparation state`), но пока захват Live View (`StartLV`) не перевёл `movie_prepare_state` (`0xc18c0609`) из `0` в активное состояние с ненулевым буфером `0xc18c06c8` (неотвеченные запросы MCU каналов 10/17 и запуск реального пайплайна захвата `StartLV`). Модель `nikon-z50-h264.h` готова к приёму кадров и проверена автономно через `ffprobe`, но создание `.MOV` самой прошивкой в QEMU ещё впереди.
