# Бэкап проекта: модификация прошивки Nikon Z50 (C 2.60) и эмулятор

Состояние на 31.10.2026, вечер. Полный рабочий архив без мусора: документация,
исследования, инструменты, эмулятор, отчёты с камеры, описания всех сборок.

## С чего начать

1. **[`AGENTS.md`](../../../AGENTS.md)** — правила проекта и хронология всех сборок S1…S48 с адресами,
   SHA-256 и результатами на камере (самый плотный источник).
2. **`README-RU.md`** — обзор, итоги по битрейту/качеству, воспроизведение.
3. **[`research/Z50-FIRMWARE-MANUAL-RU.md`](Z50-FIRMWARE-MANUAL-RU.md)** — подробное руководство по прошивке.
4. **[`research/OPEN-GATE-RU.md`](OPEN-GATE-RU.md)** (шаги 1–38) и **[`research/DIAG-S28-RU.md`](DIAG-S28-RU.md)**
   (S28–S48) — журнал исследования open gate.
5. **[`research/EMULATOR-TZ-v6-RU.md`](EMULATOR-TZ-v6-RU.md)** — ТЗ эмулятора: что работает, чего нет.
6. **[`research/NIKON-DEV-NOTES-RU.md`](NIKON-DEV-NOTES-RU.md)** — Fenestra, WonderLantern, NikonFirmwarePatch,
   Z6, идеи (загрузчик модулей с карты, трассировка ядра, патчи на C).

## Структура

| Папка | Что внутри |
|---|---|
| [`tools/`](../../../tools/) | всё для работы с прошивкой: распаковка ([`inspect_firmware.py`](../../tools/inspect_firmware.py), [`extract_z6.py`](../../tools/extract_z6.py), [`extract_z7.py`](../../tools/extract_z7.py)), сборщики (`build_z50.py`, `build_open_gate_s*.py`, `build_diag_s*.py`), декодеры логов камеры (`read_diag_s*.py`), анализ роликов ([`analyze_movie_frames.py`](../../tools/analyze_movie_frames.py)), Ghidra-экспорт, упаковщики (`pack_*.py`) |
| [`emulator/`](../../) | QEMU-машина Z50: генератор `prepare_z50.py`, сгенерированный `qemu/nikon-z50-*.c`, `build-windows.sh`, зонды (`boot_z50.py`, `lv_assist_probe.py`, `diag_task_probe.py`, `photo_safety_probe.py`, `s37_hook_probe.py`…), лаборатории Unicorn (`recording_lab.py`, `pipeline_consistency_lab.py`), тесты (`run_tests.py`), `README-RU.md` |
| `research/` | документация и журналы исследования |
| [`reports/`](../../../reports/) | расшифрованные логи камеры и эмулятора (JSON), кадры (JPG), сырые логи с карты (WD*/WSN*.BIN) — без роликов |
| `output/<сборка>/` | для каждой сборки: `INSTALL-RU.md` (что изменено, как ставить и тестировать) и `.json` (манифест: SHA-256, изменённые байты) |
| `upstream/` | исходники сторонних проектов, от которых зависит работа (z30-qemu — основа эмулятора, z6/z7/z9/zr-qemu, nikon-fw-key-tool, wonder-lantern-z30) |

## Прошивки в архиве (EG-модули)

| Файл | Что это |
|---|---|
| `output/install-safe/EG1630SD.BIN` | **S13** — стабильная прошивка на каждый день: меню качества High/Normal/Low, 4K NORMAL 134 Мбит/с, 4K HIGH 167 Мбит/с (проверено на камере) |
| `output/open-gate-s24/EG1630SS.BIN` | S24 — основа диагностических сборок; 1080p с кадрами open gate, но ≈5 к/с |
| `output/open-gate-s45/EG1630TI.BIN` | **S45** — последний шаг open gate 4K: весь тракт обработки на полную высоту, внизу розовая полоса (матрица ещё отдаёт 16:9) |
| `output/diag-s48/EG1630TL.BIN` | S48-diag — текущий тест: полный журнал команд матрице |

Остальные сборки пересобираются: `tools/build_*.py` (каждый сборщик проверяет
SHA-256 входа и не перезаписывает файлы). Установка EG на камеру и порядок
тестов — в `output/<сборка>/INSTALL-RU.md` (общая процедура —
`output/install-safe/INSTALL-RU.md`). Перед выдачей любой сборки:
[`emulator/photo_safety_probe.py`](../../emulator/photo_safety_probe.py).

## Как редактировать прошивку (кратко)

1. Скачать официальный `Z_50_0260.bin` (Nikon, SHA-256 в `README-RU.md`) и для
   маски `Z_30_0120.bin`; `tools/inspect_firmware.py` расшифровывает контейнер и
   извлекает EG (`firmware/extracted/z50-eg-stock.bin`, 31 404 090 байт).
2. Найти место: Ghidra-экспорт (`tools/decompile_z50.ps1`), дизассемблер
   capstone, карта видеотракта `reports/video-map.json`, журналы `research/`.
3. Сборщик = точные правки байтов `build_z50.apply_patch` (проверка исходных
   байтов, CRC модуля, запрет посторонних изменений) или перехват
   (`ldr.w pc,[pc]` + трамплин в добавленном блоке, пример — `build_open_gate_s37.py`).
   Образ EG только для чтения; память для данных — `0xd0386e00…` (пул 0x1f).
4. Проверка в эмуляторе: `photo_safety_probe.py`, `recording_lab.py`,
   `pipeline_consistency_lab.py`, для перехватов — эквивалентность (`s37_hook_probe.py`).
5. Камера: результат фиксировать роликами (`tools/analyze_movie_frames.py`) и
   логами диагностических сборок (`tools/read_diag_s*.py`).

## Окружение

Python 3.12+ с `capstone 5.0.9`, `unicorn 2.1.4`, `keystone 0.9.2`, `numpy`
(в проекте были в `python-libs/`, в архив не входят — ставятся `pip`). PyAV —
для анализа роликов. QEMU 10.2.4 собирается [`emulator/build-windows.sh`](../../emulator/build-windows.sh)
(MSYS2 MinGW64) после [`emulator/prepare_z50.py`](../../emulator/prepare_z50.py).

## Не входит в архив

Прошивки Nikon (официальные контейнеры и расшифрованные образы — скачиваются;
SHA-256: Z50 C2.60 `README-RU.md`, Z6 C3.80 `ff978ffd…`, Z7 C3.80 `07cf1951…`),
тулчейны, исходники/сборка QEMU, образы SD, ролики MOV, кэши, старые архивы.

## Где сейчас open gate

Матрица (режим 21, 3728 строк), окно RAW (перехват S37), ресайзер ISP (таблицы
S40 + полифазный фильтр 3/2 из Z6, S45) работают на полную высоту — на камере
4K пишется, но ниже строки ≈3174 розовое: **сама матрица по-прежнему отдаёт
полосу 16:9**. Её окно задают команды по последовательному каналу 8; S47 записал
их (обрезанно), S48-diag запишет полностью — по нему ищутся регистры окна.
