
## Актуально, 05.11.2026

- [`EXPERIMENTS-S1-S108-RU.md`](EXPERIMENTS-S1-S108-RU.md): сводка опытов S1–S108.
- [`TZ-S109-RU.md`](TZ-S109-RU.md): задачи по прошивке и эмулятору.
# Документация Nikon Z50: указатель (обновлено 03.11.2026)

Порядок чтения для нового участника: этот файл → «Состояние» ниже →
[`FIRMWARE-AND-EMULATOR-RU.md`](FIRMWARE-AND-EMULATOR-RU.md) → [`OPEN-GATE-ROADMAP-RU.md`](OPEN-GATE-ROADMAP-RU.md) → журнал опытов.
Правила работы и полная хронология сборок S1…S79 — [`../AGENTS.md`](../AGENTS.md).

## Состояние на 03.11.2026

| Область | Что подтверждено | Что не подтверждено |
|---|---|---|
| Лучший рабочий open gate | S57: 4K 5600×3633 → 3840×2160, pasp 56:65, ~98 % высоты, проверено на камере | Квадратный пиксель 3:2 и 100 % высоты |
| Ширина 3446 (S71–S79) | Ресайзер проходит кадр при b=738 (S73–S79); IMP0 настраивается 3446×2268 | Двойной IMP: оба IMP дают status 0x2000 после первой колонки плиток (S78), IMP0 выставляет ошибку 0x100, запись зависает |
| USB-отладчик | FEE0/FEE1/FEE2 чтение в видео, FEE3 — одно слово в RAM-область подмены, идентификация сборки по ROM | Чтение FEE0 зависало на S76; при сбое записи USB может пропасть (S79) |
| Эмулятор | 261 тест, 0 пропусков — и в папке эмулятора, и в проекте после переноса (`reports/v11-port-tests.json`, QEMU `fff22050…`); RAW-DMA, ресайзер 3446×2268 с b=738, нативные ISR/callback IMP | Естественный StartLV, обработка пикселей IMP, H.264, MOV |

## Прошивка и видеотракт

- [`FIRMWARE-AND-EMULATOR-RU.md`](FIRMWARE-AND-EMULATOR-RU.md) — схема тракта: матрица (ch8 SPI) → TG/RAW →
  ресайзер T1/T2 → IMP0/IMP1 → финальный ISP → H.264 → MOV; что смоделировано.
- [`../research/Z50-FIRMWARE-MANUAL-RU.md`](research/Z50-FIRMWARE-MANUAL-RU.md) — общий справочник по прошивке.
- [`../research/OPEN-GATE-RU.md`](research/OPEN-GATE-RU.md) — подробный журнал open gate до S50.
- [`../emulator/OPEN-GATE-REAL-RESOLUTION-RU.md`](../emulator/OPEN-GATE-REAL-RESOLUTION-RU.md) — места размера 3840×2160.
- [`../research/EG-ATLAS-RU.md`](research/EG-ATLAS-RU.md), [`firmware-atlas/INDEX.md`](firmware-atlas/INDEX.md) — индекс EG (SQLite).
- [`../research/TKERNEL-S27-RU.md`](research/TKERNEL-S27-RU.md), [`tkernel-library/INDEX.md`](tkernel-library/INDEX.md) — T-Kernel ABI.

## Open gate

- [`OPEN-GATE-ROADMAP-RU.md`](OPEN-GATE-ROADMAP-RU.md) — пропускная способность, ограничения, этапы.
- [`IMP-2000-INVESTIGATION-RU.md`](IMP-2000-INVESTIGATION-RU.md) — разбор статуса 0x2000 после S78.
- [`V11-CAMERA-AND-S78-RU.md`](V11-CAMERA-AND-S78-RU.md) — опыты 03.11 (1080p60 контроль, S77, S78).
- [`S79-CAMERA-RU.md`](S79-CAMERA-RU.md) — опыты S79: снимок до активации IMP, +0x218…+0x224 = 0.
- `../output/open-gate-s87/INSTALL-RU.md` — **S87: ширина блока 0x2020 (таблица 0x11304ec8) по USB; проверка найденного расхождения**.
- `../output/open-gate-s86/INSTALL-RU.md` — S86: S85 + чтение по USB регистров блоков видеотракта (поиск потребителя ширины 4000).
- `../output/open-gate-s85/INSTALL-RU.md` — S85: S84 + число плиток IMP по USB (проверка «колонок на IMP»).
- `../output/open-gate-s84/INSTALL-RU.md` — **S84: универсальная сборка, параметры 4K-тракта по USB без перепрошивки** (клиент `tools/z50_usb/z50_params.py`).
- [`USB-LIVE-PARAMS-PLAN-RU.md`](USB-LIVE-PARAMS-PLAN-RU.md) — проект универсальной сборки.
- `../output/open-gate-s83/INSTALL-RU.md` — S83: ширина 3440 (кратна 16), проверка гипотезы о кратности.
- `../output/open-gate-s82/INSTALL-RU.md` — S82 (3446) и S82c (4000, контроль): журнал всех событий IMP с регистрами состояния.
- `../output/open-gate-s81/INSTALL-RU.md` — S81: 3446 в одиночном IMP — 0x2000 в конце кадра и там, двойной режим не причина.
- `../output/open-gate-s80/INSTALL-RU.md` — контрольная S80 (ширина 4000 + тот же снимок): записала 4K; нули +0x218 в S79 оказались следствием сбоя (первый кадр получил верные адреса).

## Эмулятор

- [`../emulator/README-RU.md`](../README-RU.md) — основной README эмулятора (запуск, флаги).
- [`EMULATOR-V11-README-RU.md`](EMULATOR-V11-README-RU.md) — README обновлённого эмулятора
  (`%USERPROFILE%\Desktop\emulator`), перенесённого 03.11.2026.
- [`V10-INTEGRATION-REVIEW-RU.md`](V10-INTEGRATION-REVIEW-RU.md), [`VERIFICATION-LOCAL-V10-RU.md`](VERIFICATION-LOCAL-V10-RU.md) —
  что объединено из v10 и как проверено.
- [`../emulator/AUDIT-V8-RU.md`](../emulator/AUDIT-V8-RU.md), [`../research/EMULATOR-TZ-v10-RU.md`](research/EMULATOR-TZ-v10-RU.md) — ТЗ и аудит.

## USB-отладка

- [`../tools/z50_usb/INSTRUCTION-RU.md`](../tools/z50_usb/INSTRUCTION-RU.md), [`../research/PTP-DEBUGGER-RU.md`](research/PTP-DEBUGGER-RU.md).
- `../output/usb-debug-s70r/INSTALL-RU.md` — S70R, база для отката.
- Скрипты: `z50_firmware_identity.py` (какая сборка стоит — всегда первым),
  `z50_sequence_capture.py` (снимки до/во время/после записи),
  `z50_post_hang_read.py` (только чтение после обрыва), `read_s77_irq.py`.

## Внешние материалы

- [`DOCX-REVIEW-RU.md`](DOCX-REVIEW-RU.md), `source-extracts/` — разбор двух Word-документов
  (данные Z6 и других камер в них не переносятся на Z50 без проверки).
- `external/` — пользовательский документ по эмуляции (общая аналогия M10V).

## Правила доказательности (кратко)

Ответ протокола `S70R` — не идентичность сборки: проверять ROM.
Успешный ответ Stop не доказывает остановку записи. Прохождение кадра
ресайзером, загрузка QEMU или правильный размер не доказывают запись MOV.
Послесбойный RAM не подставляется в эмулятор как нормальный старт.
Отказ, неизвестный исход и ошибка эмуляции отчитываются раздельно.
