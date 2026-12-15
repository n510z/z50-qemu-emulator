# Upstream-репозитории: что существует и как получить

[English version](upstream-repos.md)

← [Оглавление](../README.ru.md)

QEMU-дерево в репозиторий не входит — его собирают из upstream. Перечень
проверен по локальному зеркалу upstream (корни зеркала — в
«Первоисточниках» в конце) и аудиту E1–E4 от 2026-12-04.

## Уже скачано (в локальном зеркале)

| Каталог | Что это | Роль для Z50 |
|---|---|---|
| `emulator/upstream/wonder-lantern-z30` | WonderLantern Z30 (EXPEED 6) | база: из неё генерируется Z50-модель |
| `emulator/upstream/z30-qemu` | Z30, тот же движок | импульсы TG, рукопожатие 4 каналов, MCU SPI; `nikon-z30-isp*.h` — транзакция «дескриптор → NV12 → IRQ» |
| `emulator/upstream/z6-qemu` | Z6 (EXPEED 6), непрерывный LV | образец для честного старта live view (`--photo-liveview`, SDES/RAW/ISP/LCD) |
| `emulator/upstream/z7-qemu` | Z7 | сравнение моделей |
| `emulator/upstream/z5mod` | Z5-модификация | сравнение |
| `emulator/upstream/nikon-fw-key-tool` | инструмент ключей прошивки | получение декодированного EG |
| `mv10/sources/abaeyens_qemu-expeed` | abaeyens, Z6II (EXPEED 6) | **`qemu/expeed6_h264.c` — регистровый протокол кодера, совпадает с драйвером Z50** (коммит b0d6d4a проверен) |

## Существует, но не скачано

| Репозиторий | Что даёт | Нужен ли |
|---|---|---|
| [WonderLantern/z5-qemu](https://github.com/WonderLantern/z5-qemu), `z30-qemu`, `z63-qemu`, `zr-qemu` (организация WonderLantern; также z6/z7/z8/z9/zf) | EXPEED 6/7 модели; **только EXPEED 7 (zr/z9/z8) реально записывает фильм**: `nikon-z9-wave5.h` + `nikon-wave5-codec.h`, 2×30 с (4K HEVC Main10) | zr/z9/z8 — да, для архитектуры записи; остальные — по желанию |
| [OpenIPC/qemu-bench](https://github.com/OpenIPC/qemu-bench) | настоящий энкодер в дереве: `hantro-h264.c` (53 КБ), `hantro-h264-inter.c.inc` (89 КБ), `hevc-enc.c` (74 КБ), каркас `hisi-vedu.c`; разбирает SPS/PPS гостевого драйвера и кодирует сам | только для шага 3 плана (настоящий энкодер вместо копии кадра); скачан? нет — решение ещё не принято |
| [abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed) | см. выше (уже скачан в [`mv10/sources`](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.ru.md)) | да — протокол кодера |
| Sony: `bionz-x-research/qemu-a6400`, chocotan/a7c2-qemu (fx30), `cokeenet/zve10-qemu`, ma1co/qemu + OpenMemories | приёмы, не код: «константные регистры под ожидания драйвера», «неизвестное → стоп и печать PC», шаблон `bionz_jpeg.c` | нет (зеркально полезен, но кодер не дошли) |
| Milbeaut: `m10v_mono` (GPL-ядро K-3 III Mono), `hypoxic_gopro-HERO7`, `m10v_multimedia_server` | регистровые заголовки PRO-конвейера (`im_pro.h` 13 263 строки), список задач тракта, ручки тракта | для будущей ISP-модели «с пикселями»; базовые адреса у Z50 другие |

## Как получать

1. `git clone` из GitHub (список URL выше) — в отдельную папку `sources\`
   рабочего пространства, не внутрь [`emulator/`](../workspace-2026-12-16/).
2. QEMU 10.2.4 — архив по ссылке qemu.org, контроль SHA-256 из
   [NOTICE.md](../NOTICE.ru.md) ([setup.ru.md](setup.ru.md), §1).
3. Проверять лицензии: модели WonderLantern и abaeyens — GPL-2.0-or-later
   (совместимо с QEMU); у WonderLantern в README: «original ISP/DSP/codec
   algorithms remain unimplemented».

## Семейное сходство (что где совпадает)

- EXPEED 6 = Z50/Z30/Z5/Z6/Z6II/Z7/Z7II/D780 — одна архитектура, разные
  профили устройств; модель генерируется из z30-профилей (`prepare_z50.py`).
- Кодер Z50 = тот же протокол, что у abaeyens Z6II (окно `0x24070000`).
- Запись (EXPEED 7): «кадр из ОЗУ → кодек на хосте → битстрим в ОЗУ → IRQ →
  файл пишет сама прошивка» — переносится на регистры `0x2407xxxx`.

## Первоисточники

- workspace: `Z:\proshivka\emulator\upstream\` — локальное зеркало upstream-моделей WonderLantern (таблица «Уже скачано»).
- workspace: [Указатель исходников (`sources`)](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.ru.md) — локальное зеркало прочих внешних источников (в т.ч. `abaeyens_qemu-expeed`).
