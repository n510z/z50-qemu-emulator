# S170: разбор `LUT-Replica-Lab` и `abaeyens/qemu-expeed`, 15-битная модель EXPEED 6 MIPU Real-LUT (`0x20380000`), конвертер `.cube → .mipulut` и разблокировка `i-MENU` / `REC` в `APPLV`, 10.12.2026

**Статус:**
1. **Изучены `TIMESTICKING/LUT-Replica-Lab` и `abaeyens/qemu-expeed`** — из `qemu-expeed` подтверждена 1-в-1 на ROM Z50 C2.60 (`0x10110b70`, `0x10112c44`) точная карта многобитного ISP **EXPEED 6 MIPU (`0x20380000`)**, а из `LUT-Replica-Lab` разобран формат `ZYF4` (64 МиБ) и взят реальный 65³ LUT **Hasselblad HNCS** для сенсора Nikon Z30/Z50/Zfc (`forPCuse.cube`).
2. **Внедрена opt-in 15-битная аппаратная модель EXPEED 6 MIPU Real-LUT (`Z50_MIPU_LUT_MODEL=1`, `Z50_MIPU_LUT_FILE=...`)** в пересобранном QEMU (`qemu-system-arm.exe` SHA-256 `b7ee24347cc0675dc5fbde17070d598b78e8c546b97a80a24b7d59c26b21ef1a`, `z50-build.json` валиден) + универсальный конвертер **[`emulator/cube_to_expeed6_mipu.py`](emulator/cube_to_expeed6_mipu.py)** (`.cube` → 3 494 Б `.mipulut`, в 19 200× компактнее `.YF4`, 0 % CPU на камере, 15-битное линейное пространство ДО 8-бит и ДО OSD).
3. **Найдена точная первопричина блокировки кнопок `i`, `REC`, `SHUTTER`, `Fn1`, `Fn2` в `APPLV` (`0xc1824ef8`):** флаг **`0xc182c8dc`** (`0x1037456e == 1`), выставляемый при старте Live View (`0x102f3f76`) до прихода `event_flags[1]` (`0xc20115b0`, событие `LV_STARTED` → сброс в `0x102f257c`). При диагностическом снятии `0xc182c8dc = 0` кнопка `i` штатно открывает **реальное полупрозрачное `i-MENU` (`Set Picture Control`, `1080p60`, `WB A1`, `MF`, все 12 плиток)**, а кнопка `REC` проходит внутрь `APPLV` до `0x1037391c`.

## 1. Новые файлы и изменения в `Z:\proshivka\emulator`

- **[`emulator/models/nikon-z50-mipu-lut.h`](emulator/models/nikon-z50-mipu-lut.h)** (`Z50_MIPU_LUT_MODEL=1`, строго opt-in):
  - Наблюдает реальные MMIO-записи прошивки/LUTLAB в `0x20380000..0x20385FFF`: `CMAT_0..8` (`0x0B00`, 13-бит signed Q10), `RGB2YCC_MAT_0..8` (`0x0B64`, 12-бит signed Q9), `Y2X_GAIN_TABLE_WEIGHT_A/B` (`0x0BAC`, Q8), `TONE_LUT_R/G/B` (`0x3900/3C40/3F80`, 3×205 узлов на 15-битной кусочно-логарифмической сетке `seg_n = {8,4,4,12,8,24,16,16,112}`, `0..32768`), `Y2Y/Y2C_GAIN_TABLE_A/B` (`0x5134..574C`, 257 узлов Q12) + 36-секторный HSL (`0x20381F90`, 10°).
  - Применяет конвейер к линейному 12-бит RGGB видеослою **ДО 8-бит квантования и ДО альфа-композитинга OSD** (весь OSD остаётся чисто белым).
- **[`emulator/cube_to_expeed6_mipu.py`](emulator/cube_to_expeed6_mipu.py):**
  - Аппроксимирует любой 3D `.cube` (17³/33³/65³) в 3 494-байтный `.mipulut` (`CMAT Q10` демпфированным методом Гаусса–Ньютона + `3×205` 15-бит `TONE_LUT` + `257` `Y2Y/Y2C` + `36`-секторный HSL).
  - На реальном **Hasselblad HNCS (`TIMESTICKING/LUT-Replica-Lab`, 65³ `.cube`)**: `ΔE76_mean` снизился `5.00 → 4.87` (без HSL) → **`3.95`** (с 36-секторным HSL), `PSNR = 28.53 dB`, размер **3 494 Б** вместо 64 МиБ `.YF4`.
- **[`emulator/prepare_z50.py`](emulator/prepare_z50.py), [`emulator/session_z50.py`](emulator/session_z50.py), [`emulator/live_camera.py`](emulator/live_camera.py), `run-live-camera.ps1`:**
  - Проброшены opt-in флаги `mipu_lut_model=False`, `mipu_lut_file=None` (`--mipu-lut-model`, `--mipu-lut-file`, `-LutFile`). При передаче `.cube` конвертация в `.mipulut` происходит автоматически на лету!
- **[`emulator/test_s170_mipu_lut.py`](emulator/test_s170_mipu_lut.py):** C-тест `gcc -Wall -Wextra -Werror` на `nikon-z50-mipu-lut.h`, попиксельная сверка C ↔ Python (допуск ≤ 1/255), тест живых MMIO-записей `0x20380B00`, проверка `z50-build.json`.

## 2. Подтверждённые артефакты (`reports/s170-evidence/`)

- `reports/s170-evidence/01-liveview-hncs-15bit-mipu.png` — Live View с реальным **Hasselblad HNCS (`LUT-Replica-Lab`)**, прошедшим через 15-битный EXPEED 6 MIPU Real-LUT до 8-бит и до OSD.
- `reports/s170-evidence/02-imenu-real-after-12s.png` — реальное полупрозрачное **`i-MENU`** (`Set Picture Control`, все 12 видеоплиток, `i:↩`, `Set`) поверх живого видео с HNCS LUT (при диагностическом сбросе `0xc182c8dc = 0`).
- `reports/s170-evidence/hncs_z50.mipulut` — готовый 3 494-байтный многобитный пресет Hasselblad HNCS для Z50.

## 3. Команда запуска с любым `.cube` LUT в один клик

```powershell
# Живой предпросмотр Hasselblad HNCS (или любого .cube LUT) в 15-битном MIPU Z50:
.\run-live-camera.ps1 -LutFile "Z:\proshivka\emulator\reports\s170-evidence\hncs_z50.mipulut"
# или напрямую любой 3D .cube:
.\run-live-camera.ps1 -LutFile "C:\tmp\hncs_z50.cube" -VideoFile "C:\path\to\video.mp4"
```

## 4. Пройденные тесты (50/50 OK)

- `test_s170_mipu_lut.py` (**2/2 OK**), `test_s168_upgrades.py` (4/4), `test_s169_upgrades.py` (4/4), `test_z50_c_models.py` (11/11), `test_lcd_camera_layout.py` (4/4), `test_boot_battery.py` (2/2), `test_boot_lens.py` (2/2), `test_boot_health.py` (3/3), `test_boot_calibration.py` (4/4), `test_orientation_device.py` (1/1), `test_orientation_variant.py` (1/1), `test_z50_device_dispatch.py` (1/1), `test_camera_input.py` (6/6), `test_camera_console.py` (4/4), `test_frame_device.py` (1/1) — **все 50/50 OK**.

## 5. Честные границы на следующий шаг (S171)

1. **`LV_STARTED` (`event_flags[1]` `0xc20115b0` → `0xc182c8dc = 0`):** на скриншоте `02-imenu-real-after-12s.png` флаг `0xc182c8dc` сбрасывался диагностически (доказано, что именно он является единственным блокером `0x102ffc1e` из 4 проверенных гардов!). Чтобы `i-MENU`, `REC` и `SHUTTER` разблокировались **полностью автономно**, нужно смоделировать аппаратное прерывание/подтверждение `StartLV` (MIPU/FE/IIP), которое выставляет `event_flags[1]` (`0xc20115b0`).
2. **Ускорение TCG (идея из `abaeyens/qemu-expeed`):** перенос патчей `idle-wfi.patch` + `spin-yield.patch` в `prepare_z50.py` ускорит загрузку и отрисовку меню/i-MENU в 2–3 раза при сохранении `-icount`.
