# INVENTORY-RU — сплошной учёт 247 папок `<workspace>\mv10\sources\` (под-исследование E1, 2026-12-04)

[English version](E1-INVENTORY.md)

> Архивный документ. Первоисточник: C:\tmp\z50-r3\work\e1-inventory\, 2026-12-04.

Вопрос: есть ли в скачанных репозиториях эмулятор или данные, чтобы у эмулятора Nikon Z50 заработал тракт
**сенсор → ISP → кодер → MOV**. Ответ — по файлам, не по названиям. Классы доказательств: [CODE] — прочитан
файл/код (путь указан), [DOC] — только README, [UNI] — исполнено автором эмулятора, [CAM] — снято с камеры,
[DOC+UNI] — заявлено в README и исполнено автором эмулятора, [DOC+CODE] — заявлено в описании и прочитано
в коде, [CODE-MODS] — код модов прошивки, [DATA] — данные/фрагменты, [DOC/CODE] — описание и код.

## 1. Метод

1. Список верхнего уровня: 247 записей, из них 4 — файлы `.md` (не папки), 243 папки.
2. `.git` есть у 232 папок → для каждой `git -C <папка> ls-files` (только индекс) → локальные списки
   `<tmp>\z50-r3\work\e1-inventory\lists\<имя>.txt` (всего 218 993 строки). Рекурсивные обходы Z: не выполнялись.
3. 11 папок без `.git` — `ls` по уровням (1–2 уровня), списки там же.
4. Анализ только локальных списков: Python (`-I -B -X utf8`), скрипты `analyze.py`, `gen_csv.py` — 30 ключевых
   слов по именам файлов (qemu, unicorn, emu, ghidra, h264, h265, enc, vpu, codec, dec, isp, iip, imp, capture,
   sensor, csi, mipi, slvs, dma, scaler, mov, mp4, mux, exfat, fat, sdhci, lcd, disp, mcu, btn, dts, kbuild…),
   камера/SoC — по README (первые ~120 строк, 58 папок, `readmes.txt`) и по именам файлов.
5. Осмотр папок с эмуляторами: `ls` конкретных каталогов `qemu/` с размерами файлов (`model-dirs.txt`) —
   имена и размеры моделей устройств [CODE]. Разбор самих C-файлов — задача E2a/E2b/E3, здесь только инвентарь.
6. Состояние чекаута: nfiles=0 в индексе → «только дерево»; сэмпл 3 файлов на диск → tree-only/partial
   (`checkout-state.txt`).

## 2. Сводка по типам

| Тип | Штук | Примечание |
|---|---|---|
| Эмуляторы (QEMU/Unicorn/собств. ядро эмуляции) | 36 | в т.ч. 30 чистых эмуляторов, 6 «эмулятор+реверс/мод» |
| Моды прошивки (камера-side) | ~75 | WonderLantern Z30/Z50/Z5, Fenestra-семейство, Ricoh GR, Sony open-gate и др. |
| Реверс-анализ (Ghidra/заметки/дампы) | ~45 | Z5II-контейнеры, K10D, Hasselblad, Leica, Coolpix и др. |
| BSP/ядра (Linux GPL, RTOS T-Kernel) | 17 | Sony A7M4, GoPro GP2, GR III/IV, Milbeaut mainline/mono, T-Kernel |
| Инструменты/данные/документы | ~70 | распаковщики, конвертеры, дампы, протоколы |
| Пусто / только дерево | 7 | 1 пустой git + 6 tree-only |
| Файлы `.md` (не папки) | 4 | результаты прежних поисков |

Состояние: полный чекаут 225; только дерево 6; пустой git 1; не-git (ls-осмотр) 11; файлы 4.
Tree-only: `PacoZhou1_--_Open-Hasselblad`, `gopro_OpenGoPro`, `i-am-shodan_PHDK`, `keowu_--_sjcam`,
`scanfsec_--_cim-diffs-public`, `scanfsec_--_hasselblad-x-unleashed`. Пустой: `Thresher1861_NikonAIControl`.

## 3. Таблица эмуляторов (оценка — пригодность для тракта Z50)

| Папка | Камера/SoC | Что моделирует (главные файлы, размеры) [CODE] | Оценка |
|---|---|---|---|
| `abaeyens_qemu-expeed` | Z6II, EXPEED 6 | регистровые модели `qemu/expeed6_h264.c` 17.6K (H.264), `iip_model.c` 30K (ISP), `mipu_model.c` 19.5K (MIPU видеокодек), `jpeg_model.c`, `sensor_model.c`, `z6ii_sensor.c`, `fe_model.c`, `expeed6_disp.c`, NOR/SD/NVMe | **5** |
| `new-Beginner_z62-qemu` | Z6II C1.70 | CaptureWork-бэкенд с реальным DMA (13 DMA/13 ACK), ISP-статистика, софт-видео H.264/MP4 640×424, объект-карта FAT; r110+Fenestra r19 | **5** |
| `WonderLantern_zr-qemu` | ZR C1.11, EXPEED 7 | `nikon-z9-lab.c` 1.14M, `nikon-z9-wave5.h` 39K (кодер), `nikon-he-forward.inc`+`he-runtime.cpp` (HE/HE★ RAW), sensor-fifo/capture-pool, NV16, NVMe/exFAT; **проверена запись 2×30 s 4K HEVC Main10 и 6K R3D** [DOC+UNI] | **5** |
| `WonderLantern_z9-qemu` | Z9 C5.32 | тот же board-набор + `nikon-z9-video-raw.h` 36K, pcie/NVMe; полный Bayer→NV16→Wave5→файл | **5** |
| `WonderLantern_z8-qemu` | Z8 C3.11 | `nikon-z8-lab.c` 1.14M, `nikon-z8-wave5.h` 58K, `z8-video-raw.h` 31.6K, lossless/HE, STM32-MCU 125K; bounded Movie-запись и воспроизведение | **5** |
| `Fly-beep-256_z62_qemu` | Z6II dual EXPEED 6 + STM32F412 | `hw/arm/nikon-z6ii.c` 127K, `nikon-z6ii-devices.h` 216K, `nikon-ex1850-reset.c` 190K, `nikon-z6ii-bayer-qemu.h` 25K, `functional-isp.h`, `ipu2402.c`, HDMI ~120K, slave-pipeline | **4** |
| `WonderLantern_z63-qemu` | Z6III (3×A53 RTOS + Linux) | 61 патч: MCU 1.19M, capture-модели из zr (патч 0049, 733K), TENC/TDEC (0013), JPEG на карту (0039), синт. линза (0057); запись фильма не завершена | **4** |
| `s3lemming_z9-qemu` | Z9 (P315) | `nikon-z9-lab.c` 1.07M, `wave5` 33.7K, `z9-cxx-isp/packet/ring` (транспорт Bayer, NR, owners), аудио-такты | **4** |
| `YCX81_z8-qemu` | Z8 + Fenestra V71.7 | `nikon-z9-lab.c` 841K, Wave5 H264/HEVC + Live-audio оверлеи в `experiments/`, exFAT-карта, MOV Live-клипы | **4** |
| `ephowe_nikon-z8-halfpress-raw-precapture` | Z8 | `nikon-z8-lab.c` 861K, capture-nv16, owned-raw; полублок → 27 NEF с аудитом | **3** |
| `new-Beginner_nikon-z62-qemu` | Z6II/Z7II | `nikon-z72.c` 135K, `z62-lcd.c`, `z62-sensor-config.c`, полный контроллер-комплект; меню+вирт. SD работают, тракта нет | **3** |
| `xiaoqingfeng0526_z62-qemu-lab` | Z6II/Z7II | патч 525K: pflash NOR `0x10000000`/MAIN `0x10020000`, LCD 1024×682 YYUV422A, GPU FIFO `0x20180000`, CVP (без ответа) | **3** |
| `z5-qemu` | Z5 C1.50 | `reference/z5-qemu/qemu/nikon-z5.c` 196K, `functional-isp.h`, `gpu.h`, `isp-pixels.h`; GUI работает, `firmware_pipeline=0` | **3** |
| `WonderLantern_z30-qemu` | Z30 C1.20 | `nikon-z30-display.c` 181K, `z30-gpu.h` 28K, `z30-isp.h`+pixels; EXPEED 6 | **3** |
| `cokeenet_zve10-qemu` | Sony ZV-E10 CXD90045 | QEMU boot, eMMC-карта разделов, fastboot-rescue; display-pipeline не завершён | **3** |
| `bionz-x-research` | Sony a6400 (+13 тел) | QEMU 11.1.3 machine (4×A5, 40 .ko, av-cam LIRO, im.elf) + Unicorn L2/L3; opt-in luma→LCD; нет кодера | **3** |
| `Lincan19540_--_fx30-firmware-research` | Sony FX30/A7C II | `qemu-sony-native.patch`+`usb.patch`, 85 скриптов; A7C2 boot до меню; сервис-USB 054C:0336 | **3** |
| `cskx097986_nikon-d5300-firmware-patch` | D5300 EXPEED 4 | `qemu/d5300.c` 84K + `d5300-capture.c.inc` 31.6K + `d5300-jpeg.c.inc` 16K; RAW-патч проверен на камере [CAM] | **2** |
| `nightglasses_z7ii-qemu` | Z7II | CaptureWork-исследования (capture 61, disp 16) — источник идей для new-Beginner | **2** |
| `tylermcm_WonderLanternZ7` (+`tylermcm_nikon-z7-extensions`) | Z7 C3.80 | `z7-qemu/qemu/nikon-z7-lab.c` 169K, `z7-isp.h`, `z7-gpu.h`; + реальные LCD-моды | **2** |
| `WonderLantern_z7-qemu` = `FenchylFeng_z7-qemu` = `n3therlands_z7-qemu` | Z7 | `nikon-z7-lab.c` 169K, isp/gpu (замороженная ветка-прародитель) | **2** |
| `Pinksert_D300-emulator-analysis` | D300 (Fujitsu FR, RealOS) | свой FR30-эмулятор Python (`emu/fr_emu.py`, `fr_itron.py`, `frbox/bexpeed.py`), дамп `A3000111.bin` | **2** |
| `flatpanda_om-emu` | Olympus OM (TruePic A53) | HLE-эмулятор, `analysis/olyom-isp-bench`, `docs/hle-gaps/*`, патчи .dis | **2** |
| `LuoStickmin_D750/D850/D780-QEMU` | EXPEED 4/5/6 | boot-лаборатории: D850 base `0x10020000`, MIDR-gate, T-Kernel locate; D780 периферия `0x04266000` | **1** |
| `xtd1145_z6ii-fw-lab` | Z6II | QEMU 11.1.2 hw/arm + HookPack (17 хуков) + PTP-чтение `0xC5EFF000`; machine-файлы в индексе не найдены на диске при осмотре | **2** |
| `Anasshlaibi_nikon-zr-opengate-lab` | ZR | не моделирует, но даёт формат R3D/TICO-RAW (срезы 0xFF20, FxCaptureProfile 144B) | **2** |
| `Penth4x_k10d-firmware-c` | K10D (FR60Lite) | вся прошивка в C + QEMU-машина `k10d` (отдельный qemu-frn); метод codiff | **2** |
| `FreexFox_project-arcoiris` | D300S | Java-эмулятор + дампы .dtx, патчи live-histogram | **1** |
| `z6-qemu-ref` | Z6 | один файл `nikon-z6.c` (референс) | **1** |
| `arcanelantern_*-open-gate-test` (9 папок) | Sony/Fuji | RAM-патчи open-gate, параметры кодеков/MP4 | **1–2** |

## 4. Честный ответ: есть ли где-то полный тракт сенсор → ISP → кодер → MOV?

**Целостного нативного тракта нет ни в одной из 247 папок.** Но цепочка существует в трёх непересекающихся видах:

1. **Функциональный тракт (хост-кодирование, доказан)** — `WonderLantern_zr-qemu` [DOC+UNI]: синтетический Bayer
   (NZ9RAW1 RGGB/u16) → sensor-fifo/capture-pool → NV16/ISP-функционал → Wave5-модель (хост x264/x265) → файл на
   виртуальной CFexpress/exFAT. Проверены 2×30 с 4K HEVC Main10 **и** 6K R3D (кадры и контейнеры декодированы
   независимо). Z8-вариант — bounded Movie с воспроизведением. Это «как провести байты до файла», но не регистры.
2. **Регистровые модели EXPEED 6 (наш класс SoC, но без доказанного потока)** — `abaeyens_qemu-expeed`
   `expeed6_h264.c`/`iip_model.c`/`mipu_model.c`/`sensor_model.c` [CODE]; README [DOC]: видеозапись «partially,
   file has empty frames» — т.е. регистровая оболочка есть, данные не доходят. Совпадение адресов с Z50 не сверено
   (задача E2a).
3. **Регистровый Z6II-комплект с реальным DMA, но софт-кодером** — `new-Beginner_z62-qemu` [DOC+UNI]: CaptureWork
   DMA-бэкенд (13 DMA/13 ACK), ISP-статистика, софт-H.264/MP4; **нативное кодирование и запись на карту — уровень D
   («не выполнено»)** — прямо задокументировано.

Т.е. «сенсор→ISP→кодер→MOV» в одном экземпляре прошивки нигде не запущен: либо поток есть, а кодер хостовый
(WonderLantern ZR/Z8/Z9), либо регистры есть, а потока нет (abaeyens, xiaoqingfeng), либо всё софтверное
(new-Beginner). **Для Z50 (EXPEED 6) самый близкий набор — abaeyens_qemu-expeed + Fly-beep-256_z62_qemu +
WonderLantern_z30-qemu (тот же класс EXPEED 6).**

## 5. Списки по звеньям

### (а) Репозитории с моделями кодера видео (H.264/H.265/VPU)
- `abaeyens_qemu-expeed` — `expeed6_h264.c` 17.6K [CODE], `mipu_model.c` 19.5K (EXPEED 6!) 
- `WonderLantern_zr-qemu` / `z9-qemu` — `nikon-z9-wave5.h` 39K + `nikon-he-forward.inc` 16.5K + `he-runtime.cpp` [CODE]
- `WonderLantern_z8-qemu` — `nikon-z8-wave5.h` 58K, `z8-video-raw.h` 31.6K [CODE]
- `s3lemming_z9-qemu` — `nikon-z9-wave5.h` 33.7K [CODE]
- `YCX81_z8-qemu` — Wave5 H264/HEVC + Live-audio оверлеи `experiments/` [CODE]
- `new-Beginner_z62-qemu` — софт-кодер H.264/MP4 (хост) [DOC+UNI]
- `PIPA12344_Fenestra-Z8-C311-source` + `XinmiaoZhao_NikonFirmwarePatch` + `RdWing_z63patch` — H.265/ProRes-моды EXPEED 7 [CODE-MODS]
- `cqkking_ricoh-gr4-4k-mod` — включение 4K/H.265 на Milbeaut GR4 [CODE-MODS]
- `knowXD_--_nex7-firmware-research` — h264-фрагменты NEX-7 [DATA]

### (б) Репозитории с моделями ISP/захвата
- `abaeyens_qemu-expeed` — `iip_model.c` 30K + `iip_regs.h`, `fe_model.c` (front-end), `sensor_model.c`, `z6ii_sensor.c` [CODE]
- `Fly-beep-256_z62_qemu` — `nikon-z6ii-functional-isp.h`, `nikon-z6ii-bayer-qemu.h` 25K, `ipu2402.c`, `image-*-map.h` [CODE]
- `WonderLantern_zr/z9/z8-qemu`, `s3lemming_z9-qemu` — `nikon-expeed-sensor-fifo.h`, `capture-pool`, `z*-capture-nv16.h`, `z9-cxx-isp.h`, `temporal-bayer.h` [CODE]
- `WonderLantern_z30-qemu` — `nikon-z30-isp.h` + `isp-pixels.h` (EXPEED 6) [CODE]
- `z5-qemu`, `z7-qemu`-семейство — `functional-isp.h`, `nikon-z7-isp.h`, `isp-pixels.h` [CODE]
- `cskx097986_nikon-d5300-firmware-patch` — `d5300-capture.c.inc` [CODE]
- `nightglasses_z7ii-qemu` — CaptureWork (capture 61 файл) [DOC]
- `new-Beginner_nikon-z62-qemu` — `z62-sensor-config.c` [CODE]

### (в) GPL-драйверы BSP семейства Milbeaut (M10V и родня)
- `ricoh-imaging_oss` — **официальные GPL-ядра**: GR IV `linux-5.15.182`, GR III `linux-kernel-1.21.2` (полные деревья на диске) — главный источник драйверов Milbeaut-камеры [CODE]
- `linux-mainline-milbeaut` — `sdhci-milbeaut.c`, `milbeaut-hdmac/xdmac/usio.c`, `clk-milbeaut.c`, `m10v.dtsi`/`evb.dts`, `platsmp.c` [CODE]
- `m10v_mono` — 1802 файла, drivers 832, arch 110 (дерево M10V) [CODE]
- `m10v_ca7_rtos` — T-Kernel 2.0-платформа для M10V Cortex-A7 (config/lib/target/mptk) [CODE]
- `tron-forum_mtk3_bsp`, `mtk3_bsp2`, `mtk3_ext_sec`, `mtk3bsp2_samples`, `mtkernel_3`, `t2ex`, `tkernel_2` — T-Kernel BSP Milbeaut [CODE]
- `tkernel` — спецификации T-Kernel 2/SMP (PDF) + исходники; RTOS внутри EXPEED 4/5 (подтверждено D850-QEMU) [DOC+CODE]
- `hypoxic_GP2-linux-4.19.124` — ядро GoPro GP2 (Socionext-класс, m10v/socionext упоминаний 89/91) [CODE]
- `zhaoo_m10v`, `radium-wang_ricoh-gr4-…`, `gr3x-fw-hack` — практические патчеры Milbeaut-прошивок GR [CODE]
- `i-am-shodan_PHDK` — Pentax K30 на **MB91696AM (Milbeaut FR80)** — только дерево [DOC]

### (г) Кодек/муксер/файловая запись
- `waiw18_video-to-camera-mov` — конвертер видео в камерный MOV: доки «MOV与MP4结构差异», «尼康ISO-BMFF子集-参考», «相机GOP结构-实测», «码流字段对齐-实测», `tools/box-mutant.py`/`box-tree.py` [CODE] — **готовая практическая спецификация Nikon MOV-контейнера**
- `abaeyens_qemu-expeed` — SD/NOR/NVMe модели [CODE]; `new-Beginner_z62-qemu` — объект-карта FAT/MP4 [DOC]
- `WonderLantern_zr/z9/z8-qemu` — NVMe CFexpress + exFAT-карта, MOV Live-клипы (YCX81) [CODE]
- `jeromykovatana_opengate-studio` — нативные 3:2 MP4-заголовки Sony + `rtmd` gyro-трек [CODE]
- `scanfsec_--_hasselblad-x-unleashed` — видеозапись MP4 in-camera (enc 120, dec 244 в индексе) — только дерево
- `Anasshlaibi_nikon-zr-opengate-lab` — R3D/IntoPIX TICO-RAW контейнер [CODE]
- `lukaj99_ticoraw` — TICO-RAW декод [CODE]
- `hypoxic_GP2-linux-4.19.124` — V4L2-кодеки/ceu/jpu в ядре [CODE]

### (д) «Полезно, но не эмулятор» (данные, даташиты, трассы)
- `wonder-lantern-z50-firmware` — единственный мод непосредственно **Z50** C2.60 (`eg1630_026000_patch.bin`, контейнер EG) [CODE]
- `Origami-Forever_nikon-z50-3x3-grid`, `Aristyo2006_z50-HighBitrate` — моды Z50 (сетка, битрейт) [DOC/CODE]
- `WonderLantern_wonder-lantern-z30` — Gyroflow-телеметрия (NCTG) в видеофайле Nikon [CODE]
- `He0xD4C0_Nikon_Z5_2-firmware-research` — контейнеры/ключи всех поколений Nikon, строки CEVA-XM6 DSP (44k строк) [CODE]
- `DavidBuchanan314_--_ILCE-7M4-RE` — карта памяти CXD900xx (/proc/iomem, BootROM) [CODE]
- `DavidBuchanan314_--_Sony-ILCE-7M4-Linux`, `sony-zve10-gpl-2.02`, `PacoZhou1_--_Open-Hasselblad` — GPL-ядра камер [CODE]
- `zynqmp-regs-trm-md-usb3-fragments`, `dwc3-reference-fragments` — регистровые таблицы TRM [DOC]
- `Narrowcat_FReLIT-CMOS`, `t2r05_fx30-senser-map` — карты сенсоров [DOC]
- `gh-search-2026-11-20`, `GITHUB-*.md` — прежние поиски [DOC]

## 6. Итоговые файлы
- [E1-inventory.csv](E1-inventory.csv) — 247 строк × 10 колонок (тип, камера/SoC, технология, модели, звенья, состояние, оценка, полезно/не полезно).
- [E1-INVENTORY.ru.md](E1-INVENTORY.ru.md) — этот файл.
- Сырьё: `lists/*.txt` (249 списков), `table.tsv`, `analysis.json`, `readmes.txt`, `model-dirs.txt`, `checkout-state.txt`.

## Первоисточники

- `<workspace>` — рабочее пространство исследований [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.ru.md) (в репозиторий не входит); `<tmp>` — временный каталог рабочей станции `C:\tmp`.
