# Эмулятор Nikon Z50: покрытие периферии, пробелы и план доработок

Дата: 2026-12-11. Только чтение исходников, статусов и замеров. Эмулятор не запускался, на камере ничего не выполнялось.
Состояние кода: QEMU 10.2.4, бинарь S170 (SHA b7ee2434…), машина `nikon-z50-display`, стоковая прошивка C2.60 (EG, SHA 57e834fa…).

Сокращения:
- [КОД] — видно в исходнике эмулятора.
- [ТЕСТ] — есть автотест.
- [HW] — подтверждено замером с камеры.
- [ГИП] — гипотеза, так помечено в самом коде.

---

## 1. Как устроен эмулятор

### 1.1 Сборка и машина

**Откуда взят код.** Плата портирована из WonderLantern/z30-qemu.
- [`emulator/prepare_z50.py`](../emulator/prepare_z50.py) берёт из upstream `nikon-z30-display.c`, `gpu.h`, `isp.h`, `isp-pixels.h`, `z30-display-map.h`.
- Скрипт переименовывает z30 → z50 и применяет около 1850 строк точечных замен.
- Затем копирует `emulator/models/*.h` в [`emulator/qemu/`](../emulator/qemu/).
- Итог: [`emulator/qemu/nikon-z50-display.c`](../emulator/qemu/nikon-z50-display.c) (около 5200 строк) плюс заголовки моделей.

**Сборка.** `rebuild_fast.py` или `build-windows.sh`, манифест `z50-build.json`.

**Машина** `-M nikon-z50-display` [КОД]:
- `-smp 2`, Cortex-A15. На камере стоят 2× Cortex-A7 без FPU/NEON.
- `-accel tcg,thread=single -icount shift=6,align=off,sleep=off`.
- Прошивка подаётся через `-bios` по адресу 0x10020000, loader стартует оба CPU. SHA образа проверяется: сток или `Z50_RESEARCH_SHA256`.
- GIC: A15MPCore-priv по CBAR 0x2c000000, 256 IRQ, помечен «provisional». На камере GIC-400 стоит на 0x04301000/0x04302000 [HW, linux3/docs/03]. В qemu-expeed (Z6II) PERIPHBASE = 0x04300000, ядро cortex-a7.
- Generic timer: cntfrq 48 МГц. Свободный счётчик 0x04266000 смоделирован.

### 1.2 Принцип строгости

Всё MMIO, которое не попало в RAM, идёт в один регион «z50-lab-unmodeled» на 4 ГиБ с приоритетом −100. Его обработчики `z50_read_attrs` / `z50_write_attrs` проходят по цепочке моделей.

Порядок диспетчера: input2016 → exmcu → nor → capture_control → capture_irq → sequence → capture_sync → capture_processing → capture_image_channel → display → graphics → peripheral_dma → serial → i2c → card_gpio → h264_trace → capture_trace → copy → channel → panel → serial_config → engine → recovery_config → driver_init → event → platform → setup (CRG) → uart → fill → ddr.

Если ни одна модель не ответила, эмулятор пишет `Z50_LAB_UNMODELED` и делает `vm_stop`. Ответы не выдумываются. Почти каждое поведение сверх «записал и прочитал» включается флагом `Z50_*` и печатает строку `hypothesis=1`.

### 1.3 Загрузка

Цепочка recovery → drivers16 → platform.
- NOR-калибровка: `Z50_NOR_FLASH`, `Z50_NOR_IMAGE`.
- Пир EXMCU: батарея, AC 9000 мВ, объектив, статус system.
- Ориентация: акселерометр в духе MMA8452Q на I2C2.
- Шина SD.

Прошивка доходит до питания 4 («съёмка»), OSD экрана видеосъёмки, меню APPMENU и навигации по нему (S168–S169).

### 1.4 Live camera

Запуск: `run-live-camera.ps1` → `live_camera.py` → `Session` (`session_z50.py`) → Tk-окно `lcd_window.tcl`.

Окружение собирается функцией `z50_input.shooting_env()`:
- `camera_status_env()`, в неё входят `ORIENTATION_*`, `EXMCU_TEST_DEVICE/SYSTEM/SYSTEM_PUSH/BOOT_FRAMES`;
- плюс `LENS_ACK`, `LCD_SCANOUT_TEST`, `TG_PERIODIC_TEST`, `TG_PAIRED_TEST`, `TFT_TILT_NORMAL`.

Опции: `--frame-video` (z50vid / mp4 / synthetic), `--h264-model`, `--lcd-live-bridge`, `--disp-lut-model`, `--copy-fill-model`, `--mipu-lut-model` / `--mipu-lut-file`.

**Экран (LCD).** Хост читает регистры JDSDISP и сам сканирует 720×480 GR0 (формат 0x30006) и LCH (NV12/NV16). Функция `z50_lcd_present_camera`.

**Видео в LV — это мост, а не ISP-тракт.** Флаг `Z50_LCD_LIVE_BRIDGE`. Мост срабатывает, когда выполнены три условия:
- прошивка включила LCH;
- Y-плоскость LCH пустая (≤ 0x12);
- OSD непрозрачен менее чем на 60 %.

Тогда хост делает следующее:
- демозаикует кадр `.z50vid` или сцену;
- обрезает до 3:2 или 16:9 по lw/lh;
- по желанию применяет MIPU-LUT (наблюдаемый) и LCH-гамму;
- смешивает с GR0 по альфе (формат 0x107: YYUV + альфа).

Кадр обновляется раз в 100 мс виртуального времени. VSync выдаётся через INTF +0x1214 бит 16 (IRQ 111–113). Прошивка этих пикселей не видит: её собственный конвейер FE → IIP → LCH не работает.

**Кнопки и диски.** Это не модель MCU. GDB пишет код клавиши в 0xc25565e8 и сообщение в 0xc18db06c, затем вызывается 0x101acc7b (family-2) на потоке 02.
- Есть: up/down/left/right/ok/menu/fn1/fn2/i/ael/iso/expcomp/delete/rec/half/shutter, диски main/sub.
- Нет: **PLAY** и лупы. По [`firewere/docs/KEYMAP-Z50-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/KEYMAP-Z50-RU.md) PLAY пришёл подтипом 0x13, а не кадром клавиш. DISP и лупа — значки на сенсорном экране.

**Сенсорный экран.** Событие пишется в 0xc1f94f04, затем вызывается 0x10214634.

**USB.** Транспорта нет. PTP/FEE эмулируется вызовом таблицы операций с перехватом SEND_RESP 0x1041998a (`ptp_virtual_session.py`).

### 1.5 Что реально работает (S168–S170, тесты S170 50/50 OK)

- Загрузка, AC-питание, OSD видеосъёмки (около 17 мин виртуального времени).
- APPMENU 0xc1833138 и навигация по нему (S169).
- Движущееся видео в LV через мост, View-LUT, MIPU Real-LUT HNCS (S170).
- Запись MOV 1080p / 4K / OG 3216×2160 самой прошивкой с моделью H.264. Запуск — прямым вызовом API MOVS_RM (`record_mov_demo.py`), не кнопкой.
- PTP/FEE-сессия без USB.

### 1.6 Где упирается (S171/S172, [`open+lut/06-FULL-STATE-AND-HANDOFF-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/docs/dec2026/06-FULL-STATE-AND-HANDOFF-RU.md))

- `lv_lock` 0xc182c8dc = 1. Событие LV_STARTED 0x04100009 → event_flags[1] 0xc20115b0 не приходит.
- Конвейер StartLV 0xc18dd8f8 стоит на шаге 0x12: EXMCU ch10, байты 0xa1/b1/a2/b0/a0/0x54, cmd 0x0b. На камере тот же конвейер стоит на шаге 0x13 с callback 0x100640b7.
- Нет покадровых статусов FE/PPC IRQ 94..98. Нужны банк 0 с 0x21/0x08/0x10/0x40 и разрешения как на камере: b0=0x10000079, b1=0x1111, b2=0x01f7ff2b, b3=0xa1, b4=0x00030180, b5=0x3cfff0bf, b6=0x1b, b7=0xff39.
- Поэтому задание svc15 0x1013f360 (событие 4) не ставится. Режим 0xc18c05fb = 2 (фото-LV) вместо 0x19 (видео-LV).
- Отсюда:
  - i-MENU открывается только при диагностическом сбросе 0xc182c8dc = 0;
  - REC уходит в фото-ветку;
  - **воспроизведение (PLAY) не достижимо вообще**: нет кнопки, декодера H.264, модели IIP и JPEG.

---

## 2. Таблица моделируемых блоков

Полнота: **Ф** — функциональная модель; **Ч** — частичная (регистры плюс часть семантики); **З** — заглушка (запись/чтение, константы, фиктивное завершение); **—** — нет (обращение остановит VM либо блок не нужен на текущем пути).

| Адрес | Модель / файл (emulator/qemu, если не указано иное) | Полнота | Чего не хватает | Где наработки |
|---|---|---|---|---|
| CPU | A15 ×2, TCG single, icount 6 | Ч | Cortex-A7 без FPU/NEON (у Z6II-эмулятора стоит A7). Нет патчей idle-wfi и spin-yield, поэтому эмуляция медленная | mv10/sources/abaeyens_qemu-expeed/qemu/idle-wfi.patch, spin-yield.patch, icount-*.patch |
| GIC | A15MPCore priv по CBAR 0x2c000000, 256 IRQ | Ч | Реальный адрес GIC-400 0x04301000/02000, IIDR 0x0100143b, LSPI 31 | linux3/docs/03; qemu-expeed expeed6.h (PERIPHBASE 0x04300000), gic-*.patch |
| 0x04000000 OCRAM, RAM-окна | z50-display-map.h | Ф | — | — |
| 0x04251000–0x042510c0 | copy-DMA (XDMAC FASP), 4 канала, IRQ 45–48, режимы 0x30f00 / fill 0x30f04 | Ч | Прочие режимы и цепочки дескрипторов | qemu-expeed expeed6_xdmac.c |
| 0x04264000/20 | ранний PLL | З | — | — |
| 0x04266000 | свободный счётчик | Ф | — | qemu-expeed expeed6_counter.c |
| 0x0426f000 | контроллер прерываний GPIO (EXTINT): EXMCU IRQ 65, карта idx 7 / IRQ 72 | Ч | Остальные входы | qemu-expeed expeed6_extint.c |
| 0x04280000 | CRG/SYSCTL, массив гейтов (setup_access, Z50_*): 0x30–0x44, 0x64–0x88 (включая 0x84 бит 28 = GEVG), 0x1000–0x114c, 0x1238–0x124c | З | Гейты и сбросы ни на что не влияют. Нет проверки «блок без такта → зависание». Чтение 0x04280000 = 0 [ГИП] | linux3/runs/PIF00.txt (фаза C: 0x84 11ffffc3 → 11f7ffc3, 0x64/68/7c/80, 0x103c/40/4c/58); diag-08; qemu-expeed expeed6_sysctl.c (гейты от 0x74), expeed6_crg.c (0x04281000, CLKSEL ×10) |
| 0x04281000–0x14, 0x1030–0x105c | CLKSEL и сбросы: только хранение | З | Делители H.264/SD/TG ни на что не влияют | linux3/runs/HC1300.BIN, hc14-stock-4k-report.txt (clk80) |
| 0x04282000–0x242c | GPIO: карта бит 14, EXMCU бит 6, TFTTILT, ориентация, bus-wait | Ч | Кнопка PLAY и аппаратные линии клавиш (сейчас клавиши подаются через GDB) | [firewere/docs/KEYMAP-Z50-RU.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/KEYMAP-Z50-RU.md); qemu-expeed expeed6_gpio.c (клавиши через GPIO) |
| 0x04287000 | PMU / event FIFO, транзакция 0xa1, IRQ 250 | Ч | Домены питания (PD1 = H.264 по linux) | linux3/docs/02; qemu-expeed expeed6_crg.c (EVFIFO) |
| 0x20010000–0x17000, 0x24074000 | MXIC: синтетическое состояние, ready | З | Профили TDM и приоритеты | linux3/kernel/z50_mxic_profiles.h, tools/extract_mxic_profiles.ps1 |
| 0x20020000–0x60000 | DDR/PLL: запись и обратное чтение | З | — | — |
| 0x20060000–0x24, 0x34–0x50 | захват: control и IRQ | Ч | — | qemu-expeed expeed6_sif.c |
| 0x20061000–0x14ff | SDES-конфиг, TG 0x1200–0x128c (хранится) | Ч | Тайминг TG ни на что не влияет | Z50_TG_MODEL; S131 audit |
| 0x20065000–0x550c | SDES-статус, IRQ 87/92 (Z50_SDES_MODEL, исправлен в S171) | Ч | — | open+lut/06 |
| 0x20068000–0x14 | ISP gate | З | — | — |
| **0x20068200–0x2f0** | банки IRQ ISP/PPC → IRQ 94..98. Выдаются только на stop/drain/boundary/VD-тестах | **З** | **Покадровые статусы: банк 0 = 0x21/0x08/0x10/0x40, разрешения как на камере. Главный блокер LV** | open+lut/06 (S172 разрешения); qemu-expeed expeed6_sif.c: PPC_STATUS(g) = 0x8210 + 0x20·g, SPI 62+ (= GIC 94+), фронты {g0: 0x69 через 15 мс, g7: 0x1} |
| 0x20068500+ | RAW-DMA (frame-device.h, Z50_FRAME_DEVICE): видео/сцена → 12-бит RAW, IRQ 94..98 по контракту | Ч | Не связан с IIP и LCH. Связь только через мост | emulator/models/frame-device.h; test_frame_device |
| 0x20069800–0x9bff | каналы обработки | З | — | — |
| 0x20069d00–0x9efc | ресайзер T1/T2 (v6-models T4, Z50_RESIZER_MODEL) | Ч | — | emulator/models |
| 0x2006a000–0xbe00 | анализ, фильтры, измерения, 10 каналов изображения (только адреса, dma_completed=0) | З | Реальные AE/AWB-статистики | qemu-expeed fe_model.c |
| 0x20070000 | заливка GUI (fill_access, IRQ 103) | Ч | Остальные режимы IDMAC | qemu-expeed expeed6_idmac.c (0x20070000, GIC 103/104) |
| **0x20100000–0x20107fff** | «ISP command engine» (z50_engine_access): engine IRQ 102, каналы, блоки busy=3, списки 0x2000–0x2924, выходы 0x4000. Функционально (isp.h) только при Z50_IMAGE_PROCESS_TEST | **З** | **Это и есть IIP** (в qemu-expeed: `IIP_BASE 0x20100000`, GIC 102). Не исполняются списки юнитов, окна выходов (+0x400, шаг 0x40), кольцо LV (+0x2200), статусы +0x18/+0x1c/+0x20 | qemu-expeed expeed6_iip.c, iip_model.c/h, iip_regs.h; linux3/docs/06 (задание 0xc1f67ac0, граф 0xc1f59208); linux3/nka/z50_iip_find.c, z50_iip_snap.c; runs/PIF00, PIS00; tools/iipfind_decode.py, iipsnap_decode.py; mv10/sources/IIP-SEARCH-*.md |
| 0x20140000–0x2014bfff | JDSDISP ×3: LCH/DCORE/GR0/GR1, IRQ 111–113, LUT 0x24040000–0x2405ffff | Ч | LRSZ 0x400–0x408 хранится, но не применяется. GR1 не накладывается. CSC 0x14f0 не применяется (хост работает по BT.601). Нет честного VSync 60 Гц. HDMI-экземпляр не выводится | linux3/tools/lch_probe.py, runs/testclip/lch_*.bin; qemu-expeed expeed6_disp.c |
| 0x2016c000 | HDMI (input2016, Z50_2016_MODEL): HPD 0x2016c010 = 0 | З | EDID 0x2017F800, INTID 132/133 — только если нужен HDMI | linux3/docs/03; qemu-expeed expeed6_hdmi.c |
| 0x20180000–0x201815ff | GEVG (gpu.h, порт Z7 C3.80): SMAPH-F/OpenVG, op 2/4/6, IRQ 129, 4× AA | Ф/Ч | Виды заданий 3 (PPF convert/copy, FUN_10526d74) и 4 (init, FUN_10526cfe). Прочие регистры. Гейт и сброс (0x04280084 бит 28, 0x04281038 & 0xb00) | linux3/nka/z50_gevg_trace.c, runs/gevg-stock (GVR00, GV02), gevg-lab, PMR02/03; kernel/z50_gevg_blit.c; tools/gevg_lab.py; qemu-expeed gevg_model.c (ack 0x1020/0xc18/0x1c, GO_C 0x1c, KICK 0x1214) |
| 0x20201000–0x202011a0 | MVD, IRQ 116: только конфигурация; Z50_MVD_COMPLETE_TEST выдаёт фиктивное завершение | З | — | qemu-expeed expeed6_mvd.c |
| 0x20202000 / 0x20203000 / 0x20204000 | DAFI / SFLT / RAWB | — | Нужны для фото и NEF | qemu-expeed expeed6_dafi.c, sflt.c, raw.c |
| 0x20380000 (+n·0x40000) | MIPU/IMP (v6 T8 прямоугольник, статус 0x2000) + mipu-lut.h (наблюдение CMAT/RGB2YCC/HSL/TONE/Y2Y) | Ч | LUT применяется только к кадру моста, а не к буферам прошивки. Настоящего проявления (develop) нет | emulator/models/mipu-lut.h, cube_to_expeed6_mipu.py, test_s170_mipu_lut.py; qemu-expeed mipu_model.c |
| 0x24000000–0x5fff | LUT блоков engine | З | — | — |
| 0x24010000 | SRAM H.264, 4 КиБ (RAM) | Ф | — | — |
| 0x24020080 | сопроцессор (IPU mailbox): чтение 0 = «процессора нет» | З | Почтовый ящик IPU, GIC 101 | qemu-expeed expeed6_ipu.c |
| 0x24040000–0x2405ffff | LUT дисплея (GTBL, кривые 0x5000/0x6000) | Ч | — | Z50_DISP_LUT_MODEL |
| 0x24061000 / 0x2c041000 | IPCU (связь с ARM926 / ядром B) | — | Почтовые ящики +0x100…+0x480, прерывания +0x80…+0xbc, занятость +0x900. ARM926 в QEMU не исполняется | [firewere/docs/ARM926-RU.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/ARM926-RU.md) §8; emulator/arm926_hidh_model.py (Unicorn), test_hidh926.py; qemu-expeed expeed6_dsp.c (пир ядра B, SPI 195) |
| **0x24070000–0x24070fff** | H.264 (h264.h, Z50_H264_MODEL, IRQ 110): **только кодер** (IDR_PCM / IDR_DC / all-intra); без флага — Z50_H264_TRACE | Ч (кодер) / — (декодер) | Декодер: входы 0x490/0x494, 0x498/0x49c, выход NV12 0x438/0x43c, 0xc00=0x80 drain, 0xfc0 бит 7, 0xc20 бит 4 (DMA 0x4b8), 0x4f0 reset, события BUFFER0/1_EMPTY | linux3/docs/02, kernel/z50_h264_irq_v4l2.c, nka/z50_h264_diff_trace.c, runs/HC1300, hc14-stock-4k-report.txt; qemu-expeed expeed6_h264.c |
| 0x24072000 / 0x24073000 | JPEG JP7 (SPI 73/74, FUN_1018dd9e…) | — | Кодирование и декодирование JPEG: превью, миниатюры MOV, просмотр фото | qemu-expeed expeed6_jpeg.c, jpeg_model.c (0x24072000, GIC 105) |
| 0x2a100000 / 0x2a200000 | SDHCI (QEMU sysbus-sdhci) + busy DAT0 и патч ACMD22; карта FAT32 SDHC 4 ГиБ | Ф | exFAT/SDXC не проверены. SDIO Wi-Fi BCM43455 без карты | create_sd.py; qemu-expeed expeed6_sd.c |
| 0x2aa00000 | USB DWC3 | — | Весь USB. Сейчас PTP идёт обходом | mv10/sources/dwc3-reference-fragments; emulator/ptp_virtual_session.py |
| 0x2b000000–0x14 | события / EXIU, IRQ 237; 0x2b000010 = Z50_STORAGE_INPUTS | Ч | EXIU бит 3 для USB | qemu-expeed expeed6_cd.c |
| 0x2c010000 / 0x2c011000 | канальные таймеры ×12 (ch10 — кадровый таймер кодера, IRQ 182) | Ф | — | qemu-expeed expeed6_timer.c |
| 0x2c018000–0x2c01bfff | I2C ×4, акселерометр на I2C2 / 0x1d (orientation.h) | Ч | Устройство 0x68 | qemu-expeed mma845x.c, expeed6_i2c.c |
| 0x2c020000 / 0x2c030000 / 0x2c080000 | XDMAC/HDMAC и прочие драйверы: только инициализация | З | Каналы HDMAC (GIC 142–157). Аудио-интерфейс 0x2c080000 | qemu-expeed expeed6_hdmac.c, expeed6_audio.c |
| 0x2c090000 | UART: только TX в chardev | Ч | RX. BT UART 0x2c090020 | qemu-expeed expeed6_uart.c |
| 0x2c0a0000–0x2c0a0aff | SPI (каналы 0, 1, 6, 8, 9; IRQ 193 + 2·ch): ch9 — LCD, ch8 — сенсор, ch0/1 — EXMCU | Ч | — | — |
| EXMCU (через SPI/SIO) | пир Z50_EXMCU_*: ch4 батарея, ch9, ch13 объектив (ack 1/2), ch10 частично (S171), статус family-1 | Ч | ch10 0xa0/0xb0/cmd 0x0b для StartLV. ch13 cmd 5. Клавиши кадрами MCU, включая PLAY 0x13 | open+lut/06; open+lut/s172-tools; qemu-expeed z6ii_exmcu.c (+0x39 standby inhibit); [firewere/docs/A2-LV-RUNBOOK.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/A2-LV-RUNBOOK.md) |
| Сенсор | ch8 SPI 0x2c0a0800 (окно из регистра 0x0000), блоб режимов; пиксели даёт frame-device / мост | Ч | Связь режим сенсора → FE-тайминг | qemu-expeed z6ii_sensor.c, sensor_model.c |
| Объектив | ch13 ack команд 1/2 | З | Диафрагма, фокус, VR (Z50_EXMCU_LV_VR_POLL частично) | open+lut/06 |
| Батарея / питание | ch4 тип 3, AC 9000 мВ, 4 деления; force_power_on — диагностический обход | Ч | — | z50_input.py (`boot_frames_env`, `camera_status_env`) |
| Кнопки | через GDB (0xc25565e8 / 0x101acc7b), тач 0xc1f94f04 | Ч | PLAY, лупа, DISP. Не через MCU | [firewere/docs/KEYMAP-Z50-RU.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/KEYMAP-Z50-RU.md) |
| Кэш | T7 (CP15 c7), не связан с DMA | З | — | v6-models |
| Аудио, CEVA, PCIe | — | — | Для Z50 не критично | qemu-expeed expeed6_audio.c |

---

## 3. Чего не хватает: проверка блоков из linux3

| Блок (linux3) | Состояние в эмуляторе | Что нужно для воспроизведения и LV | Где наработки |
|---|---|---|---|
| **GEVG** | Ф/Ч: GUI рисуется настоящими списками прошивки | Виды заданий 3 и 4 (PPF copy/convert: копирование кадра просмотра в GR), гейт и сброс | linux3/nka/z50_gevg_trace.c, runs/gevg-stock, PMR02/03, kernel/z50_gevg_blit.c; qemu-expeed gevg_model.c |
| **JDSDISP** | Ч: сканаут хостом, LUT, VSync по таймеру моста | Применять LRSZ M/N, GR1, CSC 0x14f0. Честный VSync 60 Гц. Показывать LCH-буфер прошивки, а не кадр моста | linux3/tools/lch_probe.py, runs/testclip; qemu-expeed expeed6_disp.c |
| **IIP** | З: шина 0x20100000 принимает записи, но не исполняет (кроме теста isp.h) | Модель юнитов, окон выходов и кольца LV. Задание просмотра 3840×2160 NV12 → 720×400, 7 буферов с шагом 0x151800 (0xf6d75c00), ответ 0x42183009, флаг 0x80 в 0xc1f59a68 | linux3/docs/06, nka/z50_iip_find.c / snap.c, runs/PIF00 / PIS00; **qemu-expeed iip_model.c (тот же адрес 0x20100000, GIC 102)** |
| **MIPU** | Ч: наблюдение LUT, применяется к мосту | Проявление (develop) буферов прошивки | mipu-lut.h; qemu-expeed mipu_model.c |
| **H.264 и воспроизведение** | Кодер есть, декодера нет | Декодер по протоколу linux3/02. Достаточно «честного» декодера только для своих потоков IDR_PCM/IDR_DC/all-intra либо через внешний libavcodec | linux3/docs/02, kernel/z50_h264_irq_v4l2.c, HC1300 |
| **CRG** | З | Семантика гейтов. Связь CLKSEL → частота кадров кодера и декодера | PIF00 фаза C, HC14 clk80; qemu-expeed expeed6_crg.c / sysctl.c |
| **IPCU / ARM926** | — | Хотя бы пир «ядро B живо» (как expeed6_dsp.c). ARM926 исполнять не обязательно | [firewere/docs/ARM926-RU.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/ARM926-RU.md); arm926_hidh_model.py |
| **GIC** | Ч (не тот адрес и тип) | Перенос на 0x04300000 (влияет только на точность) | linux3/docs/03 |
| **Таймеры** | Ф | — | — |
| **UART** | Ч (TX) | RX для консоли | — |
| **SD / exFAT** | Ф для FAT32 SDHC | Проверить SDXC/exFAT (64 ГиБ+) | create_sd.py |
| **USB** | — | Модель DWC3 нужна только для реального PTP/MTP. Сейчас обход | dwc3-reference-fragments |
| **Сенсор** | Ч | Режим сенсора → период FE-IRQ | qemu-expeed z6ii_sensor.c |
| **Объектив** | З | ch13 cmd5, состояние VR | open+lut/06 |
| **Батарея / питание** | Ч, достаточно | — | z50_input.py |
| **Кнопки** | Ч (GDB) | PLAY (подтип 0x13), лупа | [KEYMAP-Z50-RU.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/KEYMAP-Z50-RU.md) |

**Главный вывод по воспроизведению.** Цепочка на камере:

PLAY → чтение MOV с SD → H.264-декодер (NV12 4K) → IIP (масштабирование в 720×400, 7 буферов) → LCH JDSDISP и/или GEVG (PPF) → LCD.

В эмуляторе отсутствуют сразу четыре звена: кнопка, декодер, IIP и JPEG (миниатюры). SD и дисплей есть.

---

## 4. Приоритетный план доработок

| # | Доработка | Что разблокирует | Сложность | Данные с камеры |
|---|---|---|---|---|
| 1 | **Покадровые FE/PPC-прерывания** в 0x20068200–0x2f0: банк 0 = 0x21/0x08/0x10/0x40 каждые 1/fps, IRQ 94..98 с учётом разрешений. Плюс ответы EXMCU ch10 (0xa0/0xb0/cmd 0x0b) и ch13 cmd 5. Образец — qemu-expeed `ppc_frame_edges` ({g0: 0x69, 15 мс}, {g7: 0x1}) | StartLV проходит шаги 0x12 → 0x13, приходит LV_STARTED, lv_lock = 0. Становятся доступны i-MENU, REC в видео-ветке, режим 0x19 и svc15 | средняя | Есть: S172 разрешения и статусы. Нужна NKA: последовательность статусов банков 0..7 за 10 кадров LV (до и после W1C) и трасса EXMCU ch10/ch13 на шаге 0x12–0x13 |
| 2 | **Кнопка PLAY + декодер H.264** в 0x24070000: регистры linux3/02, события BUFFER0/1_EMPTY, PD1 0x04287000. Для начала декодировать собственный поток кодера-модели | Включается режим просмотра. Становится видна логика плеера и выбор файлов | средняя–высокая | HC1300, hc14-stock-4k-report.txt (адреса кадров, clk80). Нужна NKA: снимок 0x24070000–0x0fff в момент декодирования стокового ролика плюс путь PLAY (подтип 0x13) |
| 3 | **Модель IIP на 0x20100000**: заменить «engine» на исполнитель списков юнитов. Портировать iip_model.c (статусы +0x18/+0x1c/+0x20, окна +0x400, кольцо LV +0x2200, юниты +0x800 шаг 0x20) | Масштабирование просмотра 4K → 720×400. Честный LV без моста (FE → IIP → LCH) | высокая (ускоряется портом qemu-expeed) | PIF00 / PIS00 (граф 0xc1f59208, задание 0xc1f67ac0). Нужна NKA: дамп 0x20100000–0x20104fff при включённом такте во время просмотра (CRG 0x84 в фазе C) |
| 4 | **Честный JDSDISP**: применять LRSZ M/N, GR1, CSC; VSync 60 Гц; показывать LCH-буфер прошивки. Мост оставить как запасной режим | Правильная картинка просмотра и наложений. Без этого результаты пп. 2–3 не будут видны | низкая–средняя | runs/testclip/lch_*.bin, lch_probe.py, player_lch_live_nv16.bin |
| 5 | **GEVG: виды заданий 3 и 4 + гейт/сброс** | PPF-копирование кадра в GR (миниатюры, сетка просмотра). Не будет остановок на неизвестных регистрах | средняя | runs/gevg-stock (GVR00, GV02CMD), PMR02/03 (очередь 0xc1d36abc). Нужна NKA: GVR во время пролистывания сетки просмотра |

**Дальше по убыванию пользы:**

6. JPEG 0x24072000 — порт jpeg_model.c. Нужен для миниатюр MOV, просмотра фото и финализации записи.
7. CRG с эффектом: обращение к блоку без такта → STOP или зависание; CLKSEL → период таймеров.
8. IPCU-пир «ядро B живо» (по образцу expeed6_dsp.c).
9. Патчи idle-wfi и spin-yield, Cortex-A7, GIC на 0x04300000 — скорость и точность.
10. Клавиши кадрами EXMCU вместо GDB.
11. HDMI 0x2016c000 — EDID и HPD.
12. exFAT/SDXC.
13. DWC3 USB.

**Общий совет по данным.** Почти все модели можно сверять с уже снятыми файлами:
- linux3/runs: PIF00, PIS00, PMR02/03, GVR00, HC1300, diag-*;
- USB-снимки lv-state в reports/usb-captures.

Новые NKA стоит снимать только в трёх местах:
- статусы ISP-банков покадрово;
- регистры декодера при просмотре;
- окно IIP при включённом такте.

Порядок работ: 1 → 4 → 3 → 2 → 5. Без пп. 1 и 4 следующие доработки негде проверить.
