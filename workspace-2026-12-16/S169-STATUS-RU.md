# S169: реальное интерактивное MENU и сквозная запись валидных `.MOV` (1080p, 4K, Open Gate 3216×2160) реальной прошивкой Nikon Z50, 10.12.2026

**Статус:**
1. **Полное интерактивное меню Nikon Z50 (`APPMENU`, `0xc1833138`)** без артефактов просвечивания Live View **подтверждено визуально** (`PLAYBACK MENU`, `PHOTO SHOOTING MENU`, вложенные подменю, переключение вкладок кнопками `MENU`/`LEFT`/`DOWN`/`RIGHT`).
2. **Реальная запись валидных QuickTime `.MOV` (`major_brand=qt  `, `compatible_brands=qt  niko`) на виртуальную FAT32 SD-карту силами самой ARM-прошивки Nikon Z50** через цепочку `DCF (0x1026e9b9) → MOVS_RM (0x1026cf3f/0x102772ef/0x1026cf95/0x1026cf9f/0x1026cfb7) → EXPEED 6 H.264 (0x24070000, IRQ 110) → MOVFS_R → XDMAC (Z50_COPY_FILL_MODEL=1) → SDHCI FAT32` **подтверждена тремя файлами, прошедшими `ffprobe -v error` (0 ошибок) и декодирование в `ffmpeg`:**
   - **Стоковая C2.60 (`EG1630WO.BIN`), 1080p 29.97p `IDR_PCM` с реальными SMPTE-полосами из DRAM:** `/DCIM/100NZ_50/DSC_0001.MOV` (**3 182 803 Б**, `1920×1080`, `High@L4.0`, `bt709`, 15 кадров, декодирован в `reports/s169-evidence/04-mov-1080p-colorbars-frame0.png`).
   - **Стоковая C2.60 (`EG1630WO.BIN`), 4K 29.97p:** `/DCIM/100NZ_50/DSC_0001.MOV` (**98 110 Б**, `3840×2160`, `High@L5.1`, `bt709`, 30 кадров, `1.001 s`).
   - **Open Gate S144 (`output/open-gate-s144/EG1630WE.BIN`), 3:2 Open Gate 29.97p:** `/DCIM/100NZ_50/DSC_0001.MOV` (**87 580 Б**, **`3216×2160`**, `High@L5.1`, `bt709`, 30 кадров, `1.001 s`).
3. **Честная граница:** `.MOV` записаны путём вызова родных API записи прошивки (`0x1026e9b9`, `0x1026cf3f`, `0x102772ef`, `0x1026cf95`, `0x1026cf9f`, `0x1026cfb7`) после полной загрузки RTOS в QEMU; автономный запуск записи физической кнопкой `REC` из Live View (`APPLV`) пока остаётся следующей задачей (см. раздел 5). Хост не создаёт и не правит `.MOV` — файл полностью формирует прошивка на FAT32-образе.

## 1. Изменения в эмуляторе и пересобранный QEMU

- **Пересобранный QEMU:** `emulator/.build/build/qemu-system-arm.exe` (SHA-256 `9ed10b3fb1db7a92f6929e4345cd7d3a527d99780d1c47fe37a6149cdb09f040`, `z50-build.json`: `source_matches_build_manifest: true`, `binary_matches_build_manifest: true`).
- **[`emulator/models/nikon-z50-h264.h`](emulator/models/nikon-z50-h264.h) (протокол EXPEED 6 `0x24070000`, IRQ 110):**
  - Добавлен режим one-shot синхронизации `sync_only` для `0x0454 = 1/2` (поднимает только бит 7 `0x80` без сброса `frames`/`bank_off`/`ring_off`, поскольку драйвер `0x104d57c8` вызывает `0x0454 = 2` после каждого закодированного кадра).
  - Сброс `frames`/`bank`/`ring` выполняется только при настройке кольца `0x04b0` и старте сессии `0x0e00 & 0x8000`.
  - Команда `0x0c00 = 0x8000` кодирует ровно 1 кадр (`0x1000 | 0x80`, и на каждом 3-м кадре выставляет биты освобождения входного банка `0x10000`/`0x20000`).
  - Команда `0x0c00 = 0x2000` ставит `h->ending = true`, который **не затирается** последующей записью `0x0454 = 2` (`0x104d6108 → 0x104d6142`), и выдаёт `0x8000 | 0x80` (`Z50_H264_STOP`) с публикацией финального `0x04ac = bank_off` и `0x04a4 = bank_b ? 0x20 : 0`.
- **[`emulator/prepare_z50.py`](emulator/prepare_z50.py):**
  - **Защита от просвечивания Live View в `APPMENU`:** в `z50_lcd_present_camera` добавлена проверка непрозрачности OSD (`> 60 %` пикселей с `alpha >= 0xe0` → `Z50_LCD_LIVE_BRIDGE` не подставляет видео под полноэкранное меню).
  - **Opt-in модель `Z50_COPY_FILL_MODEL=1` (`s->copy_fill_model`):** поддержка XDMAC fixed-source fill (`r[3] == 0x30f04`, `r[4] == 0x30f00`, `r[5] == 0`) из OCRAM (`0x04000000..0x0400fffc`, например `0x04008fe8`) или RAM, используемого `MOVFS_R` (`0x102c5758 → 0x102ce64c → 0x101c37a8`) для обнуления рабочего буфера контейнера `0xadf000` (~11.4 МБ). По умолчанию выключена (`False`) для сохранения стокового поведения.
- **[`emulator/record_probe.py`](emulator/record_probe.py):** исправлен `call_on()` (прокрутка виртуального времени `session.run_for(0.15)` между раундами по 16 остановов, устраняет таймауты `Checkpoint never reached on thread 02`).
- **[`emulator/session_z50.py`](emulator/session_z50.py), [`emulator/live_camera.py`](emulator/live_camera.py), `run-live-camera.ps1`:** проброшен opt-in флаг `copy_fill_model=False` / `--copy-fill-model`.
- **[`emulator/record_mov_demo.py`](emulator/record_mov_demo.py):** воспроизводимый CLI-инструмент для записи и `ffprobe`-валидации `.MOV` прошивкой (`--preset 1080p-colorbars | 4k-compact | opengate-s144`).

## 2. Подтверждённые артефакты (`reports/s169-evidence/`)

| Файл | Что подтверждает |
|---|---|
| [`reports/s169-evidence/01-liveview-stock.png`](reports/s169-evidence/01-liveview-stock.png) | Штатный Live View (`M`, `MF`, `1080p60`, `[🎥 17m16s]`, `AC`, движущееся 3:2 видео) |
| [`reports/s169-evidence/02-menu-playback-clean.png`](reports/s169-evidence/02-menu-playback-clean.png) | Реальное `PLAYBACK MENU` (`0xc1833138`) с **нулевым** просвечиванием Live View |
| [`reports/s169-evidence/03-menu-photo-shooting-clean.png`](reports/s169-evidence/03-menu-photo-shooting-clean.png) | Реальное `PHOTO SHOOTING MENU` после навигации `LEFT → DOWN` (`Storage folder NZ_50`, `File naming DSC`, `DX`, `NORM`, `14-bit`) |
| [`reports/s169-evidence/04-mov-1080p-colorbars-frame0.png`](reports/s169-evidence/04-mov-1080p-colorbars-frame0.png) | Первый кадр, декодированный `ffmpeg` из реального `DSC_0001_1080p_colorbars.MOV` — чёткие 8 SMPTE-полос + маркерные шашки |
| `reports/s169-evidence/DSC_0001_1080p_colorbars.MOV` | **3 182 803 Б**, `1920×1080`, `29.97p`, `High@L4.0`, `IDR_PCM`, `qt  niko`, `ffprobe -v error`: 0 ошибок |
| `reports/s169-evidence/DSC_0001_4k_stock_firmware.MOV` | **98 110 Б**, `3840×2160` (4K), `29.97p`, `High@L5.1`, 30 кадров, `qt  niko`, `ffprobe -v error`: 0 ошибок |
| `reports/s169-evidence/DSC_0001_opengate_s144_3216x2160.MOV` | **87 580 Б**, **`3216×2160` (3:2 Open Gate S144)**, `29.97p`, `High@L5.1`, 30 кадров, `qt  niko`, `ffprobe -v error`: 0 ошибок |

## 3. Команды воспроизведения

```powershell
# 1. Интерактивный эмулятор с Live LCD, меню, движущимся видео и View-LUT:
.\run-live-camera.ps1

# 2. Запись реального 1080p29.97 SMPTE color-bar .MOV стоковой прошивкой на виртуальную SD:
python emulator\record_mov_demo.py --preset 1080p-colorbars --output C:\tmp\demo_1080p.MOV

# 3. Запись реального 4K 3840x2160 .MOV стоковой прошивкой:
python emulator\record_mov_demo.py --preset 4k-compact --output C:\tmp\demo_4k.MOV

# 4. Запись реального 3:2 Open Gate 3216x2160 .MOV прошивкой Open Gate S144 (EG1630WE.BIN):
python emulator\record_mov_demo.py --preset opengate-s144 --output C:\tmp\demo_opengate.MOV
```

## 4. Пройденные регрессионные тесты (48/48 OK)

Запуск в [`Z:\proshivka\emulator\emulator`](emulator/):
- `test_s168_upgrades.py`: **4/4 OK** (обновлён под реальный EXPEED 6 протокол `0x454=1/2` + `0xC00=0x8000` + `0xC00=0x2000`/`0x454=2`; `ffprobe` на `1920×1080`, `3840×2160`, `3840×2560`).
- `test_s169_upgrades.py`: **4/4 OK** (полная машина состояний EXPEED 6 H.264, release `0x10000`/`0x20000`, `0x04ac`/`0x04a4` на STOP, `ffprobe` на `3248×2160`, opt-in `Z50_COPY_FILL_MODEL`, guard непрозрачного OSD, `source_matches_build_manifest` + `binary_matches_build_manifest`, стоковый default `copy_fill_model=False`).
- `test_z50_c_models.py` (11/11), `test_lcd_camera_layout.py` (4/4), `test_boot_battery.py` (2/2), `test_boot_lens.py` (2/2), `test_boot_health.py` (3/3), `test_boot_calibration.py` (4/4), `test_orientation_device.py` (1/1), `test_orientation_variant.py` (1/1), `test_z50_device_dispatch.py` (1/1), `test_camera_input.py` (6/6), `test_camera_console.py` (4/4), `test_frame_device.py` (1/1) — **48/48 OK, 0 падений**.

## 5. Честные границы и следующий шаг (S170)

1. **Автономный старт записи по физической кнопке `REC` из `APPLV`:** нажатие `REC` доставляется в `APPLV` (`0xc1824ef8`), но пока уходит в ветку фото-режима (`0x10337d88` / `f2`), так как `capture_frame_code` (`0xc18c05fb`) остаётся `2` (`photo_lv_full_decimated`), а не видео-LV (`[6..23, 33..38]`). Для автономной записи по кнопке `REC` нужно перевести физический переключатель Photo/Movie в `KEY_STORE` и провести `StartLV` → `0x1013bfcd(op=1)` (`movie_prepare_state 0xc18c0609 = 1`).
2. **4K `IDR_PCM` > 8 МБ в одном GOP:** одиночный несжатый 4K `IDR_PCM` кадр занимает `12.5 МБ`, что превышает размер одного 8-МБ потокового слота `MOVFS_R` (`kind=4 = 11 × 8 МБ`). Поэтому 1080p `IDR_PCM` (`3.15 МБ < 8 МБ`) пишется целиком без сжатия, а 4K и Open Gate 3216×2160 пишутся в режиме `Z50_H264_COMPACT=1` (`IDR_DC`, ~27–32 КБ/кадр). При желании получить 4K-кадры с цветным рисунком внутри `< 8 МБ` достаточно добавить в `nikon-z50-h264.h` реальное DC-кодирование (`Intra16x16` DC-коэффициенты из средних яркостей 16×16 блоков входного YUV) — это займёт ~60 КБ/кадр вместо 12.5 МБ!
3. **Подробный журнал фактов и опровергнутых гипотез:** [`Z:\proshivka\open+lut\05-EMULATOR-DEEP-KNOWLEDGE-LOG-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/docs/dec2026/05-EMULATOR-DEEP-KNOWLEDGE-LOG-RU.md).
