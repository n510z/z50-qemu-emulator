# E2b. Семейство Nikon-QEMU: что моделируют и что перенести в эмулятор Z50

[English version](E2B-NIKON-QEMU-REPORT.md)

> Архивный документ. Первоисточник: C:\tmp\z50-r3\work\e2b-nikon-qemu\, 2026-12-04.

Дата: 2026-12-04. Под-исследование E2b. Метод: `git ls-files`, локальные копии, чтение кода. Репо не запускались.
Классы: [CODE] — прочитан код (файл:строки), [DOC] — только README, [HYP] — гипотеза, [CODE ls] — состав
папки по списку файлов (без чтения содержимого), [DOC+CODE] — README плюс проверка по коду; уточнение
после двоеточия — что именно проверено.

## 0. Резюме по семейству

Два отдельных «дерева» эмуляторов:

1. **WonderLantern EXPEED 6 (Z30/Z50-семейство, Cortex-A15)** — `WonderLantern_z30-qemu`,
   `WonderLantern_z7-qemu`, `FenchylFeng_z7-qemu`, `n3therlands_z7-qemu`, `z5-qemu`, `tylermcm_WonderLanternZ7`,
   `WonderLantern_wonder-lantern-z30`/`wonder-lantern-z30`, `wonder-lantern-z5`. Машины «lab/boot/display»,
   assisted-эмуляция: хост подставляет завершения устройств, ISP делает настоящую пиксельную обработку
   RGGB→NV12 на хосте, запись фильма НЕ сделана (явно вне scope у z30).
2. **EXPEED 7 (Z9/ZR/Z6III, Cortex-A53×4)** — `WonderLantern_zr-qemu`, `WonderLantern_z9-qemu`,
   `WonderLantern_z8-qemu`, `WonderLantern_z63-qemu`, `s3lemming_z9-qemu`. Здесь ЕСТЬ полная запись фильма:
   Wave5 VDI-модель на `0x16010000` + хост-кодек x265/x264, битстрим DMA-ится обратно в ОЗУ гостя,
   а сам гость (родная ARM-прошивка) пишет MOV/R3D на виртуальную карту (NVMe/exFAT). Адресное
   пространство 64-бит (0xa00000000+) — с Z50 (32-бит 0x0c/0x24…) не пересекается.

## 1. WonderLantern_z30-qemu — Z30 C1.20 (EXPEED 6, ближе всего к Z50)

Файлов: 43. База: QEMU 10.2.4 (свежий upstream, собирается `tools/build.py` с оверлеем исходников;
форком QEMU не является — патчи-оверлей прикладываются при сборке).

### 1.1 Как грузится прошивка
- Извлечённый MAIN-модуль C1.20, 33 939 514 байт, SHA256-pin в `qemu/nikon-z30.c:17-19`; кладётся ROM-ом
  на `0x10020000` (`nikon-z30.c:293`, `display.c:3591`), PC задаёт generic loader. Это совпадает с нашим
  стоком (`z50-eg-stock.bin`, база 0x10020000).
- CPU: `cortex-a15`, 2 ядра, GICv2 (`TYPE_A15MPCORE_PRIV`) на `0x2c000000`/`0x2c090000`
  (`display.c:3506-3520`, `nikon-z30.c:232-241`); вариант с GICv1 («boot_v1»).
- ОЗУ: пулы RAM с точными границами пула прошивки — карта `qemu/z30-display-map.h:5-25`:
  0x04008000(4K), 0x04294000(16K), 0x24010000(4K), 0x40000000(4M), 0x80000000(64K),
  0x80100000, 0x80180000, 0x80300000, 0x80400000(3.25M), 0x80800000(29.8M), 0x82600000(97M),
  0x88800000(29.8M), 0x8a600000(830M), 0xbfb00000(4.8M), 0xc0000000(234M), 0xcea00000(99M),
  0xd4e00000(264M), 0xe5600000(415M). В `nikon-z30.c:257-263` — сплошные RAM 0xc1800000 (0x6200000) и
  0xc7a00000 (0xb00000). [CODE]

### 1.2 Что моделируется (по коду)
- **Регистровые банки**: `0x04000000` (4M), `0x20000000` (16M), `0x24074000` (2K) — таблица
  регистров с честным «неизвестное → стоп VM и печать PC» (`nikon-z30.c:268-277`, `display.c:3530-3532`).
- **ISP (настоящие пиксели)**: `qemu/nikon-z30-isp-pixels.h:56-97` — RGGB u16 → sRGB tone (4096-таблица)
  → BT.601 → NV12; кэш по SHA256 входа. `nikon-z30-isp.h:51-143` — транзакция: читает RAW DMA-буферы
  гостя (дескриптор: +0x48 w<<16|h, +0x30c stride, +0x310+frame*4 адреса), пишет NV12 в 3 канала
  (командные списки, `r[0]==0x09000201`), ставит IRQ 99 и IRQ 102 (статус 0x1002, маска 1402).
  Вход сцены: файл `Z30_RAW_INGRESS_TEST`/`Z30_RAW_NATIVE0_TEST` или генератор (gradient/inverse).
- **Захват/TG**: периодические тест-пульсы TG, период 33.3/16.6 ms (`display.c:3416-3464`),
  синхронизация с EX MCU (IRQ 65), drain-рукопожатие 4 каналов (`nikon-z30-isp.h:35-49`).
- **Дисплей**: LCD scanout из YUV-плоскостей гостя (`display.c:2497-2617`, формат YYUV422A оверлей),
  GPU-команды рендерят меню (`nikon-z30-gpu.h`), «graphics_profile».
- **EX MCU**: SPI-протокол с пакетами 256 байт, маршрут/trailer/checksum, no-lens-ответы,
  GPIO IRQ (`display.c:667-805`) — модель контроллера, не его прошивки.
- **SDHCI ×2 — стандартные QEMU** `TYPE_SYSBUS_SDHCI` на `0x2a100000` и `0x2a200000`, IRQ 230 (0xe6)
  и 233 (0xe9), vendor revision=1 (ADMA2), карта через `-drive if=sd` (`display.c:3536-3562`).
- **MVD (movie video decoder?)**: только «контрольный эксперимент» — регистры 0x2c/0x1a0/0x4,
  IRQ 116, синтетическое завершение, `data_produced=0 fabricated=1` (`display.c:154-158, 1632-1643,
  1827-1844`). НЕ модель декодера.
- **UART-отладка**: 16-байтовый канал `0x2c090000` (перекрытие с GIC, приоритет 10), TX в хост-чар (`nikon-z30.c:184-220`).

### 1.3 Звенья тракта
- захват сцены: ДА (файл/генератор Bayer 1884×1330 LE-u16 pitch 3776; raw12 ingress 1398×932) [CODE]
- ресайзер: внутри ISP (преобразование геометрий RAW→NV12) [CODE]
- ISP пиксельная обработка: ДА (полный RGGB→YUV на хосте) [CODE]
- кодировщик видео: НЕТ. 0x24074000 используется только как «platform_saved» фикстура [CODE]
- декодер: НЕТ (MVD — заглушка-эксперимент) [CODE]
- запись файла: НЕТ (README: «photo/movie recording are outside the supported scope») [DOC+CODE: кода записи нет]
- дисплей: ДА, MCU (EX MCU SPI): частично (no-lens), кнопки: через tests GUI хоста, линза: синтетика no-lens [CODE]

### 1.4 Заявления README vs код
- «renders a 720×480 menu» — подтверждено GPU/LCD-кодом (`display.c:2497+`, gpu.h) [CODE]
- «RAW browser … ISP into original LCD scanout» — подтверждено (`nikon-z30-isp.h:51-143`) [CODE]
- «photo/movie recording … outside the supported scope» — кода записи нет [CODE]
- «natural camera boot is not demonstrated» — assisted-режим явный [CODE]

### 1.5 Что перенести в Z50
- `nikon-z30-isp-pixels.h` (конвертер RGGB→NV12, 105 строк) и `nikon-z30-isp.h` (транзакция с IRQ):
  адреса 0x20xxxxxx совпадают с нашим IMP/записью дескрипторов; в нашем эмуляторе уже есть
  `nikon-z50-isp.h/isp-pixels.h` — сверить, у нас ресайзер моделируется, а вот транзакция «дескриптор
  гостя → NV12 в его буферы → IRQ 99/102» может быть богаче. Требует сверки номеров IRQ с нашей машиной.
- SDHCI: стандартные `TYPE_SYSBUS_SDHCI` на 0x2a100000/0x2a200000, IRQ 230/233, revision-байт для ADMA2
  (`display.c:3539-3562`) — готовый шаблон для нашей SDHCI, если у нас её ещё нет/заглушка.
- Карта пулов RAM `z30-display-map.h` — сверка с нашей таблицей адресов (у Z50 семейство то же).
- EX MCU SPI-пир — образец для нашего MCU-обмена, если у нас протокол совпадает (Z30/Z50 — одно семейство).

## 2. WonderLantern_zr-qemu — ZR C1.11 (EXPEED 7, Cortex-A53×4) — ЗАПИСЬ ФИЛЬМА ЕСТЬ
(см. раздел A ниже; кратко здесь)
- Файлов: 289. QEMU 10.2.4 + большая машина `nikon-z9-lab.c` (1.1 МБ, ~24 тыс. строк).
- CPU `cortex-a53`, 4 ядра (`nikon-z9-lab.c:23537-23541`), GIC на 0x0d000000/0x0d080000 (стр. 22762-22763).
- Память 64-бит: банки 0xa00000000 ( aperture 0x40000000..0x60000000 → +0xa00000000), 0x800000000/0xc00000000 (стр. 6360, 8996, 9810).
- **Wave5-кодер**: `qemu/nikon-z9-wave5.h` (38 954 б) — регистровая модель Chipiters Wave5 на
  `0x16010000`, 0x2000 байт ([CODE] `WL_W5_BASE` стр. 12): VDI-команды INIT(1)/SLEEP(2)/WAKE(4)/CREATE(8)/
  SET_PARAM(0x200)/SET_FB(0x80)/ENCODE(0x100)/QUERY(0x4000)/CLOSE(0x10)/DESTROY(0x20), FIO-мост
  (0x20/0x24 + 18 офсетов SRAM, стр. 69-73), IRQ: pending 0x30/W1C 0x34, маска 0x48, reason-биты
  (1<<8 кадр, 1<<9 seq, 1<<3 create, 1<<6/15), итог в `board->video_processing_global[3]` bit0 (стр. 149-160).
  Продукт/производитель: `0x574c3556 "WL5V"`, `0x5210` (стр. 497-499).
- **Хост-кодек**: `qemu/nikon-wave5-codec.h` — x265/x264 API, Annex B, AUD, crop через SPS,
  keyint из INTRA_PARAM (стр. 426), заголовки VPS/SPS/PPS по маске 0x3c (стр. 132-169).
  Рабочий поток `wave5_encode_worker` (стр. 200-211) + завершение в `wave5_tick` (стр. 213-244):
  битстрим пишется в ОЗУ гостя `address_space_write(job->output)`, отчёт 16 байт в work-буфер
  (стр. 185-198), результат через QUERY layout (0x114..0x1fc).
- **Захват кадра**: `wave5_snapshot` (стр. 246-331) читает YUV из ОЗУ гостя (SRC_FORMAT 0x158,
  stride 0x154, адреса 0x148/0x14c, 10/8 бит, packing 0/1/2, endian 0/12/15, NV12/NV16/interleaved),
  либо из «video_main» поверхностей (`video_main_resolve/read`, `nikon-expeed-main-output.h`, 30 КБ).
- **RAW (R3D)**: `nikon-z9-video-raw.h` (36 КБ) + `nikon-he-forward.inc` (16.5 КБ, authored forward
  coder) + LibRaw-инверс; транспорт в пакетную память.
- **JPEG**: `nikon-z9-jpeg.h` — host libjpeg. **DSP**: `nikon-expeed-dsp-boot.h` (47 КБ) —
  функциональная загрузка/почтовые ящики CEVA-DSP, без исполнения ISA.
- README/`docs/shared221.md:48-67`: гость сам делает mux и файловую систему («mux and filesystem
  instructions are original user-supplied firmware»), файлы на виртуальной карте exFAT/NVMe
  (стр. 71-82 диаграмма). Записанные клипы: 4K HEVC Main10 909 кадров, 6K R3D 1803+1806 кадров [DOC,
  но кодовая цепочка подтверждена: wave5.h + codec.h + lab.c].
- **Совместимость с Z50**: адрес 0x16010000 у EXPEED7; наш кодер — 0x24070000 с другим протоколом
  (+0xE00/E04 размер, +0xC80 макроблоки, +0xE30/E34 профиль). Регистры Wave5 напрямую НЕ переносятся.
  Переносится АРХИТЕКТУРА: «регистровая модель + снапшот YUV из ОЗУ + worker-поток с x264/x265 +
  запись битстрима в ОЗУ гостя + IRQ + отчёт-структура».

## 3. WonderLantern_z9-qemu — Z9 C5.32 (EXPEED 7) и WonderLantern_z8-qemu — Z8 C3.11

- Файлов: z9 — 190, z8 — 278. База: QEMU 10.2.4 (z9/zr), QEMU **11.1.1** (z8). z8 — адаптация z9 @deb3a75.
- CPU: cortex-a53 ×4 (z9-lab.c:23537-23541). GIC 0x0d000000. ОЗУ: банки 0xa00000000+, 0x800000000,
  0xc00000000 (nikon-z9-lab.c:6360, 8996, 9810) — 64-битное адресное пространство EXPEED 7.
- z9: фото-тракт до конца: Bayer→ISP→LCD, NEF (lossless14, `nikon-expeed-lossless.h`) на виртуальную
  NVMe/exFAT карту, JPEG (host libjpeg, `nikon-z9-jpeg.h`), HE/HE★ (authored forward, `nikon-he-forward.inc`
  + `nikon-he-runtime.cpp`). Wave5-модель кодера в дереве ЕСТЬ (`nikon-z9-wave5.h`, `nikon-wave5-codec.h`),
  но «Z9 VIDEO not qualified» [DOC README + CODE: модель Wave5 присутствует, запись фильма включается
  опциями]. 1/1000 bursts в shared441 [DOC].
- z8 ([README.md](../../README.md) «Movie mode»): «bounded native recording and saved-Movie video/audio playback now work
  through explicit functional models» [DOC]; в коде: `nikon-z8-liveview-jpeg.h`, `nikon-wave5-decode.h`
  (декодер!), `nikon-z8-audio-tx.h`, `nikon-z8-mcu-adc.h`, framebuffer-bank switching (README → lab.c:4679,
  15411). NEF lossless: `nikon-z8-lossless.h`. Проверить точно при необходимости — файлы присутствуют [CODE
  по списку файлов].
- Общий вывод: EXPEED 7-ветка — единственная, где запись фильма работает, и только через Wave5-модель
  + хост-кодек. Совместимость с Z50 — только архитектурная (см. раздел B).

## 4. WonderLantern_z7-qemu (Z7 C3.80) и его клоны

- Файлов: 53. FenchylFeng_z7-qemu — точный клон (diff: только .git); n3therlands_z7-qemu — отличается
  только README [CODE: diff -rq].
- Прародитель z30-qemu (z30 ISP-файлы помечены «Ported from WonderLantern Z7 C3.80», nikon-z30-isp.h:1-2).
- EXPEED 6 (у Z7 — EG1460?), Cortex-A15 ×2, тот же стиль: Bayer→ISP→LCD, «MVD, AF/PDAF, mechanical
  timing outside scope» [DOC README таблица «Outside the verified scope»].
- `nikon-z7-shoulder.h` — модель верхнего плеча (shoulder LCD/подсветка?) — уникальный модуль.
- Для Z50 интереса мало сверх z30-qemu (z30 — более свежая порция того же кода).

## 5. wonder-lantern-z30 / WonderLantern_wonder-lantern-z30 / wonder-lantern-z5 / WonderLantern_WonderLantern-z6 / wonder-lantern-z50-firmware / WonderLantern_nikon-fw-key-tool

- Это НЕ эмуляторы: проекты патчей прошивки (Magic Lantern-подобные).
  - wonder-lantern-z30 (424 файл., дубликат clone) — загрузчик + WL.PATCH с карты, шрифты GB2312,
    звук затвора [DOC README].
  - wonder-lantern-z5 (82 файл.) — аналогичный patch-проект для Z5 (patch.py, patch_data, card) [CODE ls].
  - WonderLantern_WonderLantern-z6 (17 файл.) — EG162080.BIN + SHUTTER/*.WAV: патчи звука затвора Z6.
    = wonder-lantern-z50-firmware (4 файла, EG162080.BIN, prepare_wav.py) [CODE: списки]. EG162080 — модуль Z6/Z50?
    Имя файла EG1620xx — семейство EG1630/Z50: патчи звука могут быть интересны для нашего MCU-звука, но к
    видеотракту отношения не имеют.
  - WonderLantern_nikon-fw-key-tool (8 файл.) — инструменты расшифровки/ключей прошивки.
- Папки `wonder-lantern-z6`, `z6-qemu-ref` в sources: z6-qemu-ref — один файл nikon-z6.c (3607 строк) —
  ранний снимок Z6-машины (A15, периферия 0x2c0xxxxx, профили nikon-z6-profile.h) — фактически
  состояние «донорского» исследования до z5/z7-ветки [CODE: чтение файла].

## 6. z5-qemu (Z5 C1.50, EXPEED 6) — 66 файлов

- Машина `reference/z5-qemu/qemu/nikon-z5.c` (3887 строк): Cortex-A15, периферия 0x2c0xxxxx
  (DMA-каналы 0x2c010000/0x2c011000..., каналы 0x2c0a0000+0x100, UART 0x2c090000) [CODE: 652-1132].
- PROGRESS.md (кит.): DISP/i-панель работают через родные коммиты (`0x101ED678`, свитч-группа 2 маска
  0x100000 действие 0x29; полунажатие группа 0 маска 0x80000000); busy-поле `0xC1828D48` —
  стрельба требует standin; датчик-калибровка (зона 0x4A) — M1 не завершён; события 0x44 ждут,
  `0x1012adec` читает `0x20060044`; scatter RAM `0x82B00000` (nikon-z5.c:1460) [CODE].
- Live view — хостовая подложка, НЕ RAW→ISP; SD-карты НЕТ (только хост-файлы); записи нет [DOC PROGRESS].
- Полезно нам: адреса/протокол коммита переключателей (кнопки), DMA-блок 0x2c01/0x2c0a, kалибровка
  сенсора — но у Z50/Z30 эта периферия на других базах (0x04266008 клок, 0x04287004/10 команда — z30).

## 7. nightglasses_z7ii-qemu — Z7II C1.70 (855 файлов)

- pinned upstream QEMU + hw/nikon/ дерев; машины: `z7ii-mas-diagnostic` (MAS, **Cortex-A7** SMP),
  `nikonsla` (SLA, A7), `nikonex` (EX, Cortex-M4), `nikonvr` (VR, **Renesas RX62N**) [DOC README таблица].
- Числовая RAW-обработка, статус-GUI 1024x682, первый родной NVMe сектор; файл-сохранение не решено;
  живой вид не стабилен; кодера нет [DOC README + поиск по спискам: codec/wave5 в hw/nikon не найдено].
- Ценность: многопроцессорная схема MAS+SLA+EX+VR — полная картина семьи EXPEED 6 (двухдвижковые
  Z6II/Z7II), контракты устройств (capture banks, sensor packet 26 кейсов, CComp GPIO). Для Z50
  (однодвижковой) — второстепенно, но экземпляры «capture configuration group» (144 слова) полезны
  как справочник периферии захвата [DOC].

## 8. new-Beginner_nikon-z62-qemu — Z62 C1.70 (422 файла) и xiaoqingfeng0526_z62-qemu-lab (26 файлов)

- Оба от xiaoqingfeng0526. nikon-z62-qemu: QEMU 10.2.4 (пин), машина `nikon-z62-dual-lab`:
  eg1850_mas_01700.BIN (38.75M) + eg1850_sla_01700.BIN (8.8M) + ex1850 controller (524K) [CODE README
  таблица]. Модели: `qemu/nikon-z62-lcd.c` (1024×682 Y/UV + YYUV422A), `nikon-z62-sensor-config.c`,
  полный набор controller-* (ADC, battery, DMA, expander, GPIO, I2C, RTC, RNG, SPI, supply, timer) [CODE ls].
- Статус: меню/OSD работают; виртуальная SD 4GiB FAT32 монтируется родной прошивкой (485 кадров
  остатка); «Real live view, photography, and video recording do not» [DOC README].
- z62-qemu-lab: патчи для upstream QEMU **11.1.2**: NOR 64MiB на 0x10000000, MAIN с 0x10020000;
  GPU FIFO 0x20180000; LCD 1024×682; периферия 0x20060000/0x20068000, 0x04282018, 0x0426f008;
  GIC 0x2C010000/0x2C0A0000 [CODE: grep патчей 0001]. RAM: 0x80000000, 0x90000000, 0xc2d00000,
  0xC6000000, 0x40100000, 0x06F00000 [CODE].
- Ценность для Z50: карта периферии EXPEED 6 двухдвижковой семьи, FAT32 SD через родной драйвер,
  разделение MAS/SLA. Записи нет. Кодера нет [CODE: нет файлов codec/wave5 в списках].

## 9. YCX81_z8-qemu — Z8 C3.11 + Fenestra V71.7-r17 (402 файла)

- Форк z9-qemu (QEMU 10.2.4), машина `nikon-z8-bringup`. Меню, synthetic live view (~24 fps цветовые
  полосы), NEF 8280×5520 14-бит на виртуальную exFAT CFexpress, C32/C64 Picture Control, проверка
  Fenestra-прошивки целиком в госте [DOC README, файлы tools/z8_*.py].
- `experiments/20261111/wave5/source/` — оверлей с той же Wave5-моделью (WL_W5_BASE 0x16010000,
  nikon-z9-wave5.h:13) + Live audio + HSFC decode + HLG pipeline [CODE]. НЕ включён в сборку по умолчанию.
- Для Z50: как z8-qemu, ценность в «experiment-оверлейном» способе подключения кодека без правки
  основной машины — паттерн для нас.

## 10. Fly-beep-256_z62_qemu — Z62 C1.70 dual-EXPEED6 (12 647 файлов; списки+точечно)

- Полное дерево QEMU 10.2.4 (src/qemu) + harness. Машина `nikon-z6ii-native`: 2×EXPEED6 (EX1850)
  по 2 ядра + STM32F412 Cortex-M4 (5 CPU); Renesas RX651 обнаружен по фото платы, не смоделирован
  [DOC README §1].
- Nikon-файлы: `src/qemu/hw/arm/nikon-z6ii-*.c/h` (~50), в т.ч. `nikon-z6ii-ipu2402.c` (212 строк) —
  FIFO-почтовый протокол между движками (офсеты 0x00/0x04/0x08/0x0c/0x10/0x14/0x1c/0x20/0x80/0x84,
  окно 0x88..0x94) — НЕ ISP и НЕ кодер [CODE: git show].
- Статус: native exposure milestone («30" / F-- / ISO AUTO 51200» на LCD), RAW/ISP completion pending,
  записи нет; кодека нет (grep codec/wave5/encoder по nikon-файлам — пусто, только общие hda-codec QEMU)
  [CODE: списки].
- Прочее: HDMI-приёмник (какие-то hdmi-* модели), bayer-source, functional-isp (портирован из z6),
  coupled-link, slave-pipeline/storage, PCAL6524 I2C-расширитель.

## 11. LuoStickmin D780/D850/D750, Pinksert D300

- **D780-QEMU** (14 файл.): QEMU 11.1.0 overlay `nikon-d780`, EXPEED 6 (eg1510), payload 0x10020000,
  assisted до планировщика. Отображены кандидаты дисплея 0x24040000/0x20180000; **0x24074000: 501
  запись нуля = сброс движка, пикселей нет** [DOC README, таблица «Текущий разрыв»]. UART 0x2C090000,
  страница MCU-хендшейка 0x2004A000; MENU-событие неInjected. Кодера/записи нет.
  Важно для нас: 0x24074000..74800 у D780 (EXPEED 6!) — это блок сброса/платформы (то же окно, что
  platform_saved у Z30 и наш reserved в z50_v6_h264_access 1388), НЕ кодер.
- **D850-QEMU** (69 файл.): EXPEED 5 (b1330), QEMU 11.1.0; только boot-chain вопросы D0-D3, MMU,
  T-Kernel 0x40000000; «не моделирует CMOS/ISP/хранилище/UI» [DOC README].
- **D750-QEMU** (107 файл.): EXPEED 4 (D750_0115), минимальная плата + инструменты доказательств
  (M0-M3); база прошивки 0x90020000; таймеры 0x04266000 (совпадает с блоком клока Z30 0x04266008);
  io-stub прошёл 0xAE00060C [DOC README/CHANGELOG].
- **Pinksert_D300-emulator-analysis** (413 файл.): FR-ядро (Fujitsu FR), Python-эмулятор frbox
  (A-сегмент 512K + B-сегмент 7M) + драйверы для NikonEmulator (nikonhacker). Застревает «ожидание
  внешнего события» [DOC README/KNOWN_ISSUES]. К видеотракту Z50 отношения не имеет.

## 12. RdWing_z63patch / RdWing_Fenestra / WonderLantern_Fenestra / PIPA12344_*

- **RdWing_z63patch** (135 файл.): патчи прошивки Z6III C2.01 (на базе Fenestra-фреймворка): open gate
  3:2 N-RAW 6K/4K, ProRes grades, H.265 bitrate tiers (100/60/45/30/20%), N-RAW tiers, S-Log3/Log3G10,
  desqueeze. «Test recordings set Nikon's encoder to the chosen bitrate» — в эмуляторе [DOC README].
  Сам эмулятор в репо ОТСУТСТВУЕТ: только patcher, linker-скрипты (emulation/z9_core.ld, z63_probe.ld),
  docs. Разработано «in a full-system emulator that boots the unmodified Z6III firmware» — это
  WonderLantern_z63-qemu/др.
- **RdWing_Fenestra** (445 файл.) vs **WonderLantern_Fenestra** (355 файл.): почти одинаковые; RdWing
  добавил z63-c201-port (docs/z63-c201-port.md, emulation/z63_probe.ld, examples/z63_probe), ветки
  `wip/z63-video-modules-fork-20261110` и `codex/zf-c301-link81` [CODE: .git/refs]. **Кода VPU-модели
  в чекаутах НЕТ** — ни 0x16010000, ни x265/x264 в emulation/host (grep пуст). Заметка «у RdWing
  модель VPU на 0x16010000 забирает YUV из ОЗУ, кодирует x265/x264» соответствует коду WonderLantern
  zr/z9/z63-qemu (`nikon-z9-wave5.h`), который RdWing использует; его собственный вклад найден в
  **WonderLantern_z8-qemu**: `qemu/nikon-wave5-decode.h` («Copyright (C) 2026 RdWing», декодер HEVC/AVC
  на FFmpeg/libavcodec) [CODE: чтение заголовка]. В ветках wip/codex может быть ещё код, но правилами
  (только ls-files/log -1) извлечение запрещено — отмечаю как неизвестное.
- **PIPA12344_Fenestra-Z8-C311-source**: Fenestra Z8 C3.11 порт + SDK: examples/h265/module.c (7 строк:
  пункты меню битрейта), examples/prores, examples/framing, video_setting/module.inc — модули меняют
  НАСТРОЙКИ родного кодера, а не реализуют кодирование [CODE: git show examples/h265/module.c].
  docs/plugins/h265.md и др. — описания. host/build_z8_*.py — сборщики модулей.
- **PIPA12344_NikonFirmwarePatch-04.18**: docs (opengate-nraw, prores, pixelshift, raw-precapture,
  experimental-h265-log3g10) + validation JSON — патч-набор Z8/Z6III, без эмулятора [CODE ls].
- **PIPA12344_z8-card-wav**, **PIPA12344_z8-full-pool-shutter-sound**: звук затвора через карту
  (builder.py, adapter.c) — к видео не относится.

## A. Запись фильма в эмуляторе — как это сделано у них

Единственное семейство, где запись фильма работает: **EXPEED 7** (ZR/Z8; z63 — модели на месте,
запись не завершена). Полная цепочка по коду zr-qemu (Z9/ZR почти идентичны, Z8 = форк):

1. **Откуда кадр.** Датчик — статическая сцена RGGB u16 (файл/генератор), подаётся через «typed sensor
   ROI / packed14» (docs/shared221.md:71-82). Функциональный ISP строит NV12-поверхности в ОЗУ
   (`nikon-expeed-main-output.h`: 32 поверхности, аренда lease/release, таблицы регистрации 0x15649000/
   0x15649800/0x15661000, alias/physical пары). Для R3D RAW-пакеты идут отдельным трактом
   (`nikon-z9-video-raw.h`, 1803-3609 пакетов на клип).
2. **Как попадает в кодер.** Гость (родная прошивка) настраивает Wave5 через VDI-регистры:
   INIT(1) — DMA микрокода из ОЗУ (адрес в 0x110, размер 0x114; `wave5_command`, nikon-z9-wave5.h:347-375);
   CREATE(8) — инстанс + work/ring буферы (0x114/0x118/0x11c/0x120, ring-бит 0x124:9);
   SET_PARAM(0x200) — размеры/формат/кадровая частота/GOР из регистров 0x130..0x178 (стр. 398-433);
   SET_FB(0x80) — резервации; ENCODE(0x100) — адрес источника 0x144/0x148/0x14c, формат 0x158,
   stride 0x154, выход 0x118/0x11c. Модель `wave5_snapshot` (стр. 246-331) читает YUV из ОЗУ гостя
   (или из арендованной main-поверхности через `video_main_resolve/read`), распаковывает 8/10-бит
   NV12/NV16/interleaved в planes для кодека.
3. **Кто кодирует.** Хост-кодек: x265 (HEVC Main10) / x264 (AVC) в отдельном pthread
   (`wave5_encode_worker`, стр. 200-211; open/encode `nikon-wave5-codec.h:33-226`). Включается только
   опцией `wave5_host_codec_diagnostic` (ZR-профиль): без неё INIT ОТКЛОНЯЕТСЯ — «original VPU
   instruction core unavailable» (стр. 367-372), т.е. родной микрокод Wave5 не исполняется.
4. **Как гость получает битстрим и прерывание.** `wave5_tick` (стр. 213-244) пишет битстрим
   `address_space_write` в ring/выходной буфер гостя, 16-байтовый отчёт длин NAL — в work-буфер
   (work_physical+0x100, стр. 185-198), затем `wave5_complete(1<<8)` ставит pending-биты (0x108/0x10c/
   0x1fc/0x1e8/0x1e4 per-instance, стр. 162-176) и IRQ: `qemu_set_irq` на GIC (номер задаётся свойством
   `wave5-irq`, lab.c:22822-22826) + агрегатный bit0 в `video_processing_global[3]` (стр. 155-159).
   Гость опрашивает результат командой QUERY(0x4000, query=2): регистры 0x114/0x118 = output_bus/конец,
   0x14c = байты, 0x124 = intra-флаг, 0x128 = индекс кадра, тайминги 0x1b8..0x1d0 (стр. 502-554).
5. **Как появляется файл.** Мультиплексирование (MOV/R3D), метаданные и файловая система — КОД САМОЙ
   ПРОШИВКИ: «The camera's ARM menu, control, metadata, mux and filesystem instructions are original
   user-supplied firmware» (docs/shared221.md:48-51). Карта — виртуальная NVMe/exFAT (docs/shared221.md:77),
   у Z8 — CFexpress/NVMe + SD; итоговый DSC_xxxx.MOV читают ffprobe/ffmpeg. Т.е. хост НЕ пишет MOV.
6. **Декодер** (воспроизведение записанного, Z8): `nikon-wave5-decode.h` — FFmpeg/libavcodec,
   командная очередь глубины 4, выход в буферы плоскостей [CODE: заголовок, 1-20].
7. **Фото** аналогично: NEF — родной записывающий код прошивки; lossless14/HE кодирует хост
   (`nikon-expeed-lossless.h`, `nikon-he-forward.inc`); JPEG — host libjpeg.

**Где этого НЕТ:** все EXPEED 6 репо (z30/z7/z5/z62/z7ii/D780/D850/D750): нет ни кодировщика, ни записи
(явно вне scope); z63-
