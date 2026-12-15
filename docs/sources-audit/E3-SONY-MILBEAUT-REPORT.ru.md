# E3. Sony и семейство Milbeaut: как эмулируют, что взять для тракта Z50 «сенсор → ISP → кодер → MOV»

[English version](E3-SONY-MILBEAUT-REPORT.md)

> Архивный документ. Первоисточник: C:\tmp\z50-r3\work\e3-sony-milbeaut\, 2026-12-04.

Дата: 2026-12-04. Под-исследование E3. Метод: `git ls-files` по индексам, точечное чтение файлов, копии малых
папок в `<tmp>\z50-r3\work\e3-sony-milbeaut\`. Ничего из репозиториев не запускалось.

Классы доказательств: [CODE] — прочитан файл/код внешнего репозитория (путь указан), [DOC] — написано
в описании/документации репозитория, [DOC+CODE] — и в описании, и в коде, [CODE/DOC] — код и документация.

Наш контекст: Z50 = Socionext Milbeaut M-10V (EXPEED 6), Cortex-A7; IMP `0x20380000`
(только регистры, пикселей нет), кодер H.264 `0x24070000` (заглушка), дисплей `0x20140000`/`0x20144000`.

---

## 1. Sony ZV-E10 — самый близкий «Sony с похожим процессором»

### 1.1 cokeenet_zve10-qemu — [CODE], главный источник по эмуляции Sony

- Путь: `<workspace>\mv10\sources\cokeenet_zve10-qemu\` (1206 файлов, HEAD f54e8b9, 2026-11-13).
- Тип: **реверс + QEMU-эмуляция Sony ZV-E10 (CXD90045 «ASTRA», ARMv7 soft-float, Cortex-A9 MPCore)**.
  Цель проекта — порт нового меню (A7C2/Gen5) на ZV-E10; QEMU — инструмент итерации.
- Состояние эмуляции [DOC+CODE]: стоковая прошивка грузится в QEMU до userspace
  (bootin → im.elf → libObj.so), 33 платформенных модуля, RTOS `liro` (MUSASHI ISP-фирмварь,
  ~280 потоков ядра) стартует; **видеотракт не эмулирован**: дисплейная цепь
  app → `/dev/dmpgles2` → `grm_gles.ko` → GPU упирается в отсутствие модели GPU
  (потоковое прерывание IRQ 76, статус `bar+0x34`); ввод (кнопки/тач) — модули грузятся, к UI не подключены.
  Сведение в `docs/QEMU_FRAME_VERDICT_2026-11-13.md`: «рисующие функции реально вызывались,
  но ни одного пикселя» — им.elf застревает в цикле ожидания очереди сообщений `0x61003c` без получателя.

Что внутри (по папкам):

| Папка | Содержание | Польза для Z50 |
|---|---|---|
| `patches/qemu/bionz.patch` | правки поверх чужой машины `hw/arm/bionz.c` (машины CXD4108/CXD90014/CXD90045): ATAGS-трамплин (MACH_TYPE 3497), загрузка WBI-сегментов из nflasha5 (7 сегментов, адреса 0x20021000…0x23E00000), PL310 @0xf8002000, DMA330 RAM @0xf0030000, eMMC info-таблица @0x20000000 (CID/CSD), SUGI GPU clk/rst-стабы @0xf3400080 и др. | **методика**: как реанимировать загрузку своей машины, const-reg-стабы под ожидания конкретных драйверов. Адреса — Sony, с Z50 не совпадают |
| `patches/qemu-cxd90045-vip-display.patch` | тот же bionz.patch + подключение **чужих моделей `bionz_cpyfb` (копия фреймбуфера) @0x79700000/0x79780000 и `bionz_vip` (видеовывод) @0x79800000/0x79800800** к CXD90045 + правка `hw/display/bionz_vip.c`: по записи `num_repeat` (офсет 0x2c) вызывать `vip_update_display(s)` | VIP/CPYFB — готовые DMA-модели дисплея, но **самих файлов `bionz.c`/`bionz_vip.c` в репозитории НЕТ** — они в недокачанном форке QEMU ma1co (см. §A) |
| `emulator/menu/` | host-заглушки: `menu_host.c`, `dmm_shim/fake_gles2.c`, `make_image.py`, `init-ui-adapted.sh` — host-сайд эмуляция UI вместо гостя | подход «гостевые сервисы заменяем хостом» |
| `display/libgrm.c` | LD_PRELOAD-стаб GRM_* (графический API libObj): лог вызовов + фейковый GLES2 + dump `/tmp/fb.raw` 640×480 | пример «перехват API вместо моделирования железа» |
| `display/fake-gles/fake_gles.c` | реализация EGL/GLES2 заглушек (SMAPH-S/DMP) | — |
| `rescue/`, `zve10-uart-boot/` | BootROM serial-boot: протокол кадров `len/type/value/payload/crc32`, SET_UNLOCK=0x0000, MEM_WRITE=0x0001, END=0x0123, SET_ENTRY=0xFFFF; payload в eSRAM 0xFE020000 (linker.ld); RP2040 PIO-инжектор; спасение кирпича через правку `ld.so.preload` | протокол BootROM Sony (общий для ILCE-7M4 — источник DavidBuchanan). С Z50 несовместимо (у Nikon свой boot). Для тракта не нужно |
| `fastboot/` | двухступенчатый bare-metal payload, raw eMMC r/w | — |
| [`docs/`](../) (430 файлов) | FIRMWARE_REPORT (распаковка UFU/AES-CBC, карта разделов eMMC `data/partition_map.tsv`), RETAIL_BOOT_CHAIN (список 43 модулей ядра: `devno dmac ldec emmc … stream stream2 usbg_sen … codec_drv liro hdmi cec`), GEN1_SYSTEM_STRUCTURE, QEMU_M2_PROGRESS (1500+ «глав» лога загрузки), анализ очередей osal, GPU-анализ (GRM/GPE) | лучшая документированная попытка запустить Sony-прошивку в QEMU; набор «граблей» |
| `artifacts/cxd90045-vip-static-frame.png` | статичный кадр через VIP-модель [DOC] | подтверждает, что VIP-модель дисплея умеет показывать память гостя |

- Совместимость с Z50: **адресная не совпадает** (периферия Sony в 0xf0xxxxxx–0xfe000000, у Milbeaut — 0x2xxxxxxx);
  совпадает уровень подходов (константные регистры-стабы, приём «загрузить сегменты как сделал бы бутлоадер»).
  USB-блок: `CXD900X0_USB_DRD_BASE 0xf0200000` (DWC3) — совпадение IP-блока с Z50 подтверждено в доке 40 (документ не входит в репозиторий),
  в эмуляции ZV-E10 USB не центральная часть.
- Кодек/запись: **не тронуто**. `codec_drv`, `ldec`, `stream`, `sen.elf` — загружены, но не анализировались;
  запись видео в эмуляторе не достигнута (до неё не дошло — нет даже дисплея).

### 1.2 bionz-x-research (ivica00, 2157 файлов) — [CODE], самый глубокий Sony-QEMU с моделями захвата

- Путь: `<workspace>\mv10\sources\bionz-x-research\`. Тип: реверс + **QEMU-машина `sony-a6400`**
  (CXD90045, out-of-tree overlay QEMU v11.1.3) + Unicorn + моддинг. Папка `qemu-a6400\qemu-overlay\`.
- **Модели устройств (файлы, все прочитаны по заголовкам/структуре)**:
  - `hw/misc/cxd90045_cam.c` (921 строка) — **захват/живой вид**: Sgc1+Iif sync-gen @`0xF3120000`
    (IRQ 35; Event A `+0x48/+0x50`, Event B `+0x4C/+0x54`, 36 МГц генератор `+0x210/+0x220/+0x224`,
    line latch `+0x214/+0x218`); CamPig front-end @`0xF3000000` (IRQ 36) и @`0xF3100000` (IRQ 37):
    завершение кадра Sgc1, **PQD_Ydet статистика 8×5 (40 слов) @`+0x15700..+0x1579C`**,
    окно AE @`+0x15848`; **AIF DMA группы (IRQ 40..50): RC0 @`0xF3881000`** — ch3 = писатель в DRAM,
    ch0 = читатель IIB; тест-источник (bars/ramp/PGM-файл) **пишет Y8 в память гостя по
    гостевым же DMA-дескрипторам** (адрес+stride из регистров). Производные от
    Oein/a5000-emulator (Park SungHyun, GPL-2.0) — этого форка в наших sources НЕТ.
  - `hw/misc/cxd90045_camcore.c` (445) — CamCore-окна @`0xF3010000/0xF3000000/0xF3120000` (64 КиБ):
    generic-модель per-register правил RF (read = last write) / Z0 (read = 0), выведенных из логов
    загрузки («no value is invented»); блок `0xF3C00000`, `0xF2910000`; осознанно НЕ смоделирован
    `0xF2400000`. CamCore MMIO av-cam = `0xFC000000` (см. ISP-каталог).
  - `hw/misc/cxd90014_vph.c` (443) — **видеовывод**: VPH @`0xF3440000..0xF3446FFF`
    (+0x028 клок-ena, +0x144 слои YUV/OSD, +0x404 формат OSD), **AIF DMA ch51..58 @`0xF3441200+0x80*k`**
    (+0x20 адрес, +0x24 байт/линию, +0x2C строк-1, +0x48 pitch; ch51 = панельный YUV (luma),
    ch53 = OSD, ch52/54 = HDMI); SYSV таймер @`0xF3402000` (+0x98 V-counter, +0x3C период 64800),
    IRQ 98 (master), IRQ 101/102 vsync → сборка кадра (YUV+OSD) в QEMU-консоль; HDMI на консоль 1.
  - `hw/display/dmp_smaph.c` (1435) + `dmp_shader.c` (384) — **GPU DMP SMAPH-S30 «SUGILITE»** @`0xF1000000`
    IRQ 76: PSC0 fill `+0x10..+0x1C`, PPF display-transfer `+0xC00..+0xC28` (PICA200 8×8 Morton, addr>>2 — гипотеза),
    P3D command list `+0x1804/+0x1800` (8-байт записи [header][value]) — **программная растеризация**
    vertex/fragment (alpha/stencil/depth/blend, текстуры nearest/bilinear+LOD).
  - Прочее: `cxd90014_adc/evsel/gpio/p2s/regfile/sa/sio`, `cxd4115_timer`, `cxd90045_dwc3` @`0xF020C000`,
    PL330 @`0xF0030000`, ldec, XDMAC, work-DMA, ловушка lowmem-abort (PA `0x000F8000` → AXI DECERR),
    catch-all `cxd90045.unmodelled` 0xF0000000..0x100000000.
  - Машинный файл `hw/arm/sony_a6400.c` (~2600 строк): A9MPCore, PL011 UART0/UART3 @`0xF2003000` (IRQ 120),
    таймеры, liveview-pipeline (`sony_a6400_create_liveview_pipeline`: Sgc1→split IRQ→CamPig×2→AIF×2→regfile).
- Состояние: прошивка грузится до av-cam; **застревает на «step 26» av-cam** (камконтроль = 240);
  дисплей: LCD начинает показывать, когда прошивка публикует первый кадр; живой вид — синтетический Y8
  через настоящий DMA-путь; **запись (encoder/MP4) не замкнута**.
- `docs/ISP_TRANSFORM_CATALOG.md` — каталог ISP-преобразований a6400 (таблицы гамм S-Log3: 96 слов
  10-бит кодов + 9 экспонент; CC-матрицы Q10 по Color Mode, таблица `0x6444a044`; LUT 0x654 байт;
  PSF-таблицы `/usr/sabin/dcv_psf_table_movie*.bin`; **фильтры MUSASHI `spica_musashi_mov_4k_*`:
  y_tap 48000 Б, c_tap 40000 Б, 15-бит extra**). Это **данные коэффициентов Sony-ISP**, не Milbeaut;
  с IMP Z50 не совместимы по регистрам, но полезны как пример организации ISP-параметров (PQD-объекты,
  окна CamCore `+0x15300`, `+0x15480`, fence `+0x15d40`).
- Совместимость с Z50: адреса Sony (0xF0..0xFC), Milbeaut (0x20..0x24) — **не совпадают**;
  совпадает подход (синтетический сенсор → реальный DMA-контракт → статистика AE → VPH-композиция).

---

## 2. Milbeaut M-10V / SC2000A — тот же кремний-семейство, что Z50

### 2.1 Идентификация кремния [CODE]

- `linux-mainline-milbeaut\milbeaut-m10v.dtsi`: `compatible = "socionext,sc2000a"`, клоки
  `socionext,milbeaut-m10v-ccu @0x1d021000`, таймер `socionext,milbeaut-timer @0x1e000050`,
  4× Cortex-A7, GIC @0x1d001000 — **в mainline M-10V = SC2000A**.
- `hypoxic_gopro-HERO7\device-tree\h7\fdt_h7`: строка `milbeaut,sc2000a`,
  «Socionext SC2000A EVB w/ RTOS VBD», `socionext,mlb01-clk-regs` и пр. — **HERO7 Black = SC2000A EVB-плата**.
- `m10v_mono\linux-bsp\linux-4.4.15\arch\arm\boot\dts\mlb01-evb.dtsi`: «Socionext SC2000A EVB»,
  bootargs `console=ttyUSI0`, initrd 0x4A000000-0x4BF00000, память 0x40000000+0x0BF00000.
- Вывод: SC2000A = кремний GoPro GP-семейства (HERO6/7, GP2=HERO10 с 4.19) и Pentax K-3 III Mono.
  Z50 (M-10V) — **та же вендорская SDK-семья Milbeaut (jds*/im_* блоки, µITRON-RTOS на выделенном ядре),
  но с другим базовым адресным планом** (см. §B): периферия Z50 в 0x20xxxxxx-0x24xxxxxx и EXS у Z50 в
  0x04280000, а у SC2000A EVB — 0x1B110000/0x1D021000 (сдвиг не аффинный, блоки те же).

### 2.2 m10v_mono (1802 файлов) — [CODE], лучшее регистровое описание тракта M-10V-семейства

Папки: `linux-bsp/linux-4.4.15` (GPL Linux Pentax K-3 III Mono, 899 файлов — в основном USB, но есть
dts SC2000/MLB01/MB86S27, drivers: dma milbeaut-xdmac/mb8ac0300-hdmac, video/fbdev/socionext
`disp8m-fb.c|disp8m-dpi.c|f_hdmi_tx14.c|fdb.c`, sniipcu, mailbox f_ipcu/snrtos_ipcu, clk-m8m, pinctrl,
usio-uart), `ca7_rtos/target` (777 файлов — RTOS BSP), `app/m10v_multimedia_server` (59), `app/m10v_HDMI_UI`, `app/vue-app`.

**RTOS-заголовки (главное для нашего тракта)** — `ca7_rtos/target/cpu_tkernel/basefw/`:
- `MILB_API/include/im_pro.h` (13 263 строки!) — PRO-macro: **SEN** (сенсорный интерфейс SLVS/LVDS/
  MIPI-D-PHY/MIPI-C-PHY, 7 прерываний, макс 11840×8960), **SRO** ×2 (Sensor ReadOut, препроцесс
  байера, 6 IRQ, 2496/2900×8960), **B2B** ×2, **STAT** (статистика байера), **PAS** (PDAF-пиксели,
  3 IRQ). IRQ-категории SEN/SRO/B2B/STAT/PAS/Common.
- `MILB_API/MILB_Header/include/Image/PRO/__jdspro_*.h` (60 файлов) — **регистровые структуры**:
  `_jdspro.h` задаёт карту: SEN @`0x2800_8000..0x2800_FFFF`, SRO @`0x2800_8000+0x8000`, B2B @`0x2841_0000`,
  IMG_PIPE[3] @`0x2840_0000..0x286F_FFFF` (шаг 0x200000), STAT @`0x2886_0000`, PAS @`0x2886_8000`
  (структуры `io_sen_top_apb`, `io_sro_top_apb`, `io_b2b_top_apb`, `io_stat_top_apb`, `io_pas_top_apb`);
  отдельные блоки: aeawb, af_global/main/win/hs/vs, hist, dpc, lnr, lvds, mpic, elf, buz (дефог, ЛУТы).
- `MILB_API/MILB_Header/include/Image/`: `__jdsiip4b_*` (IIP: ram/lut/histgram/pixfmttbl/uinftbl),
  `__jdsdisp_dcore/lch/grch/dsi/hdmi` (дисплей jdsdisp3a), `__jdsltm1a_*` (LTM: ltm/map/rbk/sram),
  `__fb2r6a.h`/`__fr2y6a.h` (B2R/R2Y), `__jdsrdma_core_reg.h/__jdsrdma_top_reg.h` (RDMA),
  `__jdsshdr_tbl.h`, `__jdsmxic_tbl.h`; плюс `jdsjp7.h` (JPEG), `jdsme.h` (motion est).
- `MILB_API/include/im_*.h` — API-обёртки: im_iip(+param), im_b2r, im_bmh, im_cnr, im_disp, im_jpeg,
  im_ltm, im_me, im_mipi, im_mxic, im_r2y, im_raw, im_rdma, im_shdr, im_xch, im_hdmi, im_pro.
- `basefw/fj/movie/h264/` — **кодек H.264 «RIBERY»** (Fujitsu IP): `h264_ribery.c` (3732 строки) —
  драйвер уровня FIFO: VRAW empty FIFO (канал encode, Y-векторы, PTS/DTS), VCPB empty FIFO (decode),
  мультиканальность `RB_MULTI_ENC_CH_NUM`, watchdog; `h264_if_record.c/h264_if_play_api.c` — API записи/плея.
  Прямых MMIO-адресов нет — доступ через FIFO-мейлбоксы и библиотеку.
- `basefw/fj/movie/h265/` — **кодек H.265 «WAVE»** (Chips&Media VPU API: vpuapi.h/vdi.h,
  `CO_PMU_ON`, скачка firmware кодека: `code.addr_ch0 = 0x7c000000`, ch1 `0xdee00000`,
  `vdi_allocate_dma_memory` с phys-адресами 0x7c700000/0xdf500000) + «SIRIUS» (h265_sirius.c).
- `basefw/fj/imgproc/still/` — still-конвейер (still_iip.c: планы Y_G/Cb_B/Cr_R @0x20000000/0x21000000/
  0x22000000 — это адреса ПАМЯТИ-планов, не регистров), `jpgepc/` (JPEG-кодер EPC).
- `target/cpu_tkernel/media_meta/mp4/` — MP4 demux/mux (mp4_common.c) — контейнер MOV пишется на RTOS-стороне.
- `basefw/include/fj_*.h` — верхний API RTOS-камеры: fj_still, fj_media, fj_playback, fj_disp,
  fj_iip_resource(+common), fj_iq, fj_param, fj_formatter, fj_decoder/fj_encoder (аудио), fj_ae/af/awb.

**Linux-side Multimedia Server** (`app/m10v_multimedia_server`, = `killsmm_m10v_multimedia_server`):
[CODE] архитектура «RTOS делает сенсор→ISP→кодер, Linux получает потоки через IPCU»:
- `include/ipcu_stream.h` — контракт конфигурации тракта: IPCU_STREAM_SENDID 6 / ACKID 7; перечислены
  параметры: MOV_EN, MOV_H264_0/1_*, MOV_H265_* (TIMELAPSE/SLOWMOTION), H264_0/1_SIZE/FPS/BITRATE/MAX_TIME,
  H265_*, SENSOR_NUM, YUV_LAYOUT, VIEW_FPS, FACEDETECTION/PERSONDETECTION, DOL_EN, RAW_SELECT, ZOOM_*,
  MIRROR_FLIP, ROTATE, LDC_MODE, OP_3DNR_MODE, OP_EIS_MODE, OP_IPU_MODE — **полный список ручек
  тракта сенсор→ISP→кодер на M10V-семействе**.
- `ipcu555_framed_source.cpp` — кадр = SEI-префикс + NALU (`memmove(frame_buffer, sei, sei_size); memmove(…+sei_size, addr, size)`).
- `media_recorder.cpp` — FFmpeg `start_record(AVCodecID…, "default.mp4")` — **MOV/MP4 муксинг на Linux-стороне через FFmpeg**.
- `live555_server/rtsp_streamer/jpeg_capture/raw_img_capture` — выдача RTSP/JPEG/RAW/YUV.
- `killsmm_m10v_qt_host_controller` — Qt-хост управления камерой по HTTP (тонкий клиент к этому серверу).

Совместимость с Z50: **регистровые имена/структуры jds* — прямые кандидаты для сравнения с IMP-моделью
Z50** (наша IMP-модель: юниты 0x20380000+n*0x40000, тайлы, +0x48 W<<16|H и пр. — см. §B).

### 2.3 Прочие M-10V-репозитории (кратко, по файлам)

- `linux-mainline-milbeaut\` (10 файлов, без .git) — mainline-драйверы: clk-milbeaut.c (M10V CCU
  @0x1d021000), milbeaut-xdmac/hdmac, milbeaut_usio (UART/SPI), sdhci-milbeaut, timer, platsmp,
  milbeaut-m10v.dtsi/-evb.dts, uniphier-sd.c. Регистров мало, но это **upstream-качество описаний
  клоков/таймеров/UART/SD M-10V** — готовые модели для QEMU-машины M-10V-семейства.
- `zhaoo_m10v\` (2433) — веб-верстак прошивок Ricoh GR III/IIIx/IV (M-10V!): Python-парсер
  контейнеров обновлений (`m10v_core/codec/container.py` — поля контейнера, аддитивная контрольная
  сумма sum32, footer 6×u32; `frames.py` — декодер literal/back-reference кадров). Тракт не трогает.
- `killsmm_m10v_multimedia_server\` / `killsmm_m10v_qt_host_controller\` — те же, что app/ в m10v_mono
  (см. §2.2) и Qt-хост (HTTP-управление).
- `GITHUB-M10V-ARMV7-2026-11-22-RU.md` (документ не входит в репозиторий) — прежний триаж (dw3-sn glue USB 0x1B110280, EXS/reset
  0x1B110000, RAM_PD-биты) — согласуется с прочитанным кодом; в доке же отмечено, что у Z50 EXS
  смещён (0x04280000) — подтверждает «та же SDK, другой base map».
- `m10v_ca7_rtos\` (без .git) — то же семейство, что ca7_rtos в m10v_mono, но полнее: есть
  `target/cpu_tkernel/media_meta/mp4` (MP4 demux/mux — mp4_common.c), `basefw/fj/movie/h264|/h265`
  (RIBERY/WAVE — см. §2.2), `ip/fj_ip` (IQBin, ImageTuning, PDAF, gpu, panorama), `ip/3rd_ip`
  (EIS, FaceDetection, PersonDetection, StillHDR, ahip), `basefw/fj/imgproc/still|jpgepc`,
  `if_tkernel/tk_usercustom` (T-Kernel-клей: TKernel_id.h, interrupt_set.h).
  **Прямых MMIO-адресов кодека в этих файлах нет** — H.264 через FIFO-структуры, H.265 через
  C&M vpuapi; регистровый слой закрыт библиотекой.

---

## 3. GoPro (GP1 = SC2000A; GP2 = другое, 64-бит)

- `hypoxic_gopro-HERO7\` (39 файлов) — [CODE/DOC] дампы живой камеры:
  - `rtos_tasks` — **список RTOS-задач ISP-тракта SC2000A**: SEN_INT/SEN_VD/SEN_HD/SEN_IF0..IF3,
    SRO1/SRO2_VD/HD, B2B1/B2B2_VD/HD/INT, STAT_INT, PAS_VD/PAS_HD/PAS_INT, B2R_INT, LTM_RBK/MAP/LTM,
    R2Y_INT, CNR_OTF, H265SRCN, CAP_CTRL, SYNCCTRL, CACHE0-2, PMU0-2 — **полное совпадение имён юнитов
    с jdspro-заголовками из m10v_mono** (SEN/SRO/B2B/STAT/PAS, im_b2r, im_ltm, im_r2y, im_cnr).
    Это подтверждает: RTOS-тракт GoPro = тот же PRO-конвейер, что описан в SDK-заголовках.
  - `device-tree/h7/fdt_h7` — DTB живой HERO7: «Socionext SC2000A EVB w/ RTOS VBD», узлы
    ipcu/vblk-rtos/shared-commem/disp-addr; `memmap working` — адреса RAM-регионов RTOS (0xA7-0x50…).
  - `dmesg`, `cmdline`, `emmc_partitions`, `mcu gpio defines` — 周边.
- `hypoxic_GP2-linux-4.19.124\` (60 895) — ядро HERO10 (GP2 «Kongs», armv8). Содержит mainline-набор
  milbeaut-драйверов 4.19 (clk/timer/xdmac/hdmac/i2c/sdhci/pinctrl/pci/reset/mfd/noc/platform:
  milbeaut_exsint, milbeaut_misctop, cclogic) + DTS `milbeaut-m10v-bsp_evb.dts`. **Видео/ISP/кодек-драйверов
  в Linux НЕТ** — тракт на RTOS-ядре. Для Z50 полезны только as-is mainline драйверы.
- `GoPro-Research\` — HERO10 dmesg + 12 DTS-файлов плат «Kongs»/«Boilers» (armv8, banzai_dt) — GP2, не Milbeaut.
- `23202_goprofw\` — формат контейнера прошивки GP (docs/01-container-format.md, partitions.csv, settings).
- `ADCDS_gopro-root\`, `KonradIT_gopro-firmware-archive\`, `hypoxic_m16c-interface\` — root/firmware-архив/
  M16C МК-интерфейс — к тракту отношения не имеют.
- Вывод по GoPro: **эмулятора нет; главное — живое подтверждение SC2000A-тракта (rtos_tasks + fdt)
  и то, что «Linux не видит ISP»** — ровно как на Z50.

---

## 4. Прочие на Milbeaut/T-Kernel/прочие камеры (кратко)

- `flatpanda_om-emu\` (522) — [CODE] **лучший в выборке полный эмулятор камеры-UI**: Olympus OM-1 (MN10300/AM33)
  в JavaScript: эмуляция CPU + контроллер прерываний, таймеры, OSD-движок, VSC-композитор, SCPU-интерфейс;
  запускает **собственный µITRON-кернел, GUI и камерное приложение прошивки**; сенсор/автофокус/запись
  НЕ смоделированы — именованные stand-in'ы (S-SCENE — синтетическая сцена на live view, S-CARD);
  18 тел работают (старт, S1/S2, меню, плейбек, карточная ФС — прошивка сама пишет файлы через свой
  REC_FILE); patch-оверлеи (`--patch`), headless-сессии (`session.mjs`), debug API. **Не полный
  системный эмулятор: прошивка не грузится с ресета, харнесс-задача разгоняет старт**.
  Для Z50: архитектурный образец «stand-in + harness task + patch overlay», и подтверждение, что даже
  у такого эмулятора тракт сенсор→ISP→кодер остаётся stand-in'ом.
- `Meghnus_oly-truepic-harness\` (73) — тест-харнесс вокруг того же ом-эмулятора (проверка модов
  с негативными контролами до камеры).
- `xulfr_om-firmware-atlas\` (785) — каталог/атлас олимпус-исследований, без кода эмуляции.
- `charlatanshost_fp-codec-lab\` (22) — [CODE] **карта видеодрайвера Sigma fp** (один Cortex-A7):
  окно кодека `0xC0700000..0xC0730000` (офсеты 0x300Cxxx), 12 режимов (таблица `C070D858`:
  UHD = режим 5, FHD 29.97/119.88 = 5, остальные FHD = 0), команды мейлбокса 0x2001 (encode)/
  0x4001 (decode), HEVC-режимы 8-11 = зеркала AVC 0/1/5/6 (+флаг `300C03F8.bit0`), дескриптор сессии
  0x104 байта, банк-таблицы энкодера; «HEVC без муксера в прошивке»; regmap-файл W/R по функциям.
  Для Z50 — образец того, как выглядит драйверный слой кодека (SDK → mode → OPEN/SETUP → статус),
  IP не идентифицирован как Milbeaut.
- `lachgil_sigma-fp-lab\` (138), `wjhrdy_fpl-modkit\` (55), `gueipul_--_sigma-fp-l-opengate-cinemod\` (13) —
  RAM-моды SIGMA fp/fp L (fpSup-экосистема), запуск своего кода с SD; эмуляции нет.
- `fujihack_fujihack\` (109) — Fujifilm (не Milbeaut): автозапуск скриптов, прошивка-инъекция.
- `trolldbois_theta\` (10) — Jupyter-ноутбуки: криптоатака на ключи Theta (bitgen), тракт не трогают.
- `tron-forum_mtk3_bsp`, `mtk3_bsp2`, `tkernel_2/3`, `t2ex`, `mtkernel_3`, `Ninals-GitHub_TRON`,
  `jr4qpv_rtk_kernel`, `tkernel` — µT-Kernel 3.0 / T-Kernel 2/3 BSP для STM32/Renesas RZ/Raspberry Pi и пр.:
  **упоминаний Milbeaut/MB86/SC2000/Socionext — 0 файлов** (проверено по ls-files всех девяти).
  Полезны только как справочник контрактов T-Kernel (tk_usercustom), который в Milbeaut-мире
  реализован в `m10v_ca7_rtos/target/if_tkernel/tk_usercustom`.
- `iampaulc_open-camera-firmware\` (13) — распаковщики UPD/.DAT/.bin (Lumix/Leica/Fujifilm/Nikon XOR+nkpack).
- `waiw18_video-to-camera-mov\` (71) — конвертер «ПК-видео → проигрываемый камерой MOV», проверен на
  Nikon Z5II: 1080p59.94, H.265, PCM24 — **готовый набор требований Nikon к MOV** (формат кадра, тайминги,
  аудио) для нашего MOV-врайтера.
- `overscanindustries_koma\` (484) — Olympus-мод-инструмент (Koma), эмуляции нет.
- `FreexFox_project-arcoiris\` (48) — custom firmware Nikon D300s (не наш тракт).
- `knowXD_--_nex7-firmware-research\` (287) — NEX-7 (CXD4132, 3×ARM11): патчи JPEG-qscale, лимит
  записи; «битрейт видео не пробился (4 набора патчей, ноль эффекта)» — эмуляции нет.
- `PrintStructor_--_sony-cxd90014-swd-recovery\` (91) — SWD-восстановление a5000/a7rii (железо).
- `Lost-week-1025_CXD90057-CST\` (38) — «CRC-Shell-Check» BIONZ XR: механизм проверки обновлений
  (R0-R4 лестница, WBI-снапшот-хедер) — формат/защита прошивок, к тракту не относится.
- `DavidBuchanan314_--_ILCE-7M4-RE\` (83) — BootROM-дампы CXD90057 Mira / CXD90058 Cetus / CXD90201
  Argos, serial-boot + fastboot payload, AES-XTS ключи eMMC; карта памяти A7M4 (main AP 64-бит:
  System RAM 0x400000000, UART @0xf1000000+, SPACC @0xf7fc0000, eSRAM 0xfe000000, BootROM 0xffff0000).
- `DavidBuchanan314_--_Sony-ILCE-7M4-Linux\` — GPL-ядро A7M4 (AArch64): `drivers/udif/mach-cxd900xx`
  (platform.c 605 строк; рег-хедеры regs-clk/ddrc/gpio/octrl/scu/smc/srst/wdt), elpspacc (SPACC-крипто).
  **Видео/ISP/кодек драйверов нет** (как у всех Sony GPL-релизов).
- `arcanelantern_*` (9 папок open-gate тестов, 20-371 файл) — [CODE] моды+хелперы; эмуляция —
  **точечные Unicorn-скрипты** для проверки функций прошивки против модели «образ + RAM-дампы»
  (пример `arcanelantern_a6700-open-gate-test\contrib\real57-og57n32\emu.py`: Unicorn ARM64,
  cpapp-b.bin + постраничные дампы камеры, загрузка PT_LOAD, вызов функции записи). Это
  «function-level эмуляция для теста патчей», не эмулятор камеры.
- `soralis0912_--_sony-a7cii-open-gate-test\` (105) — RAM-исследования сенсорных таблиц a7cii
  (SENSOR_TABLE/geometry/output-sizes JSON + скрипты locate_*.py) — данные о readout-режимах.
- `RebornTGW_--_Sony-Open-Gate-Lab\` (105) — PTP/SDIO-тулкит, RAM-only open gate; таблицы
  сенсор+энкодер 3840×2560 статически размечены; эмуляции нет.
- `Jimmy6Smiles_--_Sony-Alpha-Research\` (12), `1219864497a-tech_A7R3A-Expanded-Menu-P5\` (94),
  `Itinerary200_a7m4-lut\`, `Hearts-Ace_--_sony-a7r5-custom-firmware\`,
  `leogenot_--_sony-a7m4-custom-firmware-open-gate\`, `Erlla_--_sony-a7m4-custom-firmware\`,
  `matheusbgodoi_--_sony-a6700-open-suite\`, `Kagander_a6000-Mods\`, `RafalB82_sony-a6000-re\` (61),
  `3376135811-prog_A7R3-BionzX-cRAW-Research\` (10) — реверс/моды без эмуляции. Отдельные данные о тракте:
  - `RafalB82_sony-a6000-re\docs\en\06-av-dsp-scenario.md`: **кодек H.264 на a6000 — это прошивка
    SA-DSP** (sabin-контейнер `aa 0a 13 91`): `sa_avce_performance_zma.bin` = SA_ZM_AVCEP,
    `sa_avce_quality_zma` = AVCEQ, `AVCEPP`, декодеры AVCDP/AVCDC; SPICA = главный ISP-блок;
    LFNR = шумодав; FRC2 = frame-rate converter. Итог: у Sony H.264 — программируемый DSP-конвейер.
  - `3376135811...\docs\04-06`: **регистровый слой захвата BIONZ X**: SGC0 `0xfc0a1220..`,
    SLVS0 `0xfc0a130c/1320`, AIF0 `0xfc0a1404/1420/143c` (активное окно W×H), BIN `0xfc0a1800/1834`,
    SYNC0 `0xfc0ad604/1620`, TG `0xfc0a7014..7064` (тип данных ADC 12/14 бит), CamRdc-базa
    `0xfc098000/0xfc02b000/0xfc0a9000/0xfc0ac000` + `0x200+(ch<<7)`, lcut/rcut +0x20/+0x24
    (кратно 8 px), 5-сегментная кривая сжатия +0x28..+0x44; 32-байтовый дескриптор порта
    `u16[16] {total_w, x0, y0, port_w, port_h, flags…}`, 3D-DMA с автозаворотом кольца (outer_repeat 0xffff).
  - `19h_ida-uniphier-ipp\` (82) — дизассемблер/IDA-модуль архитектуры «ipp» (Instruction Parallel
    Processor, e_machine 0x1040, Panasonic UniPhier) — Socionext-родня, но к Milbeaut-IMP отношения
    не имеет; инструмент, не данные.
- `soralis0912_MB8AC031-CFW\` (137) — **поправка к исходным данным**: это не Sony a6000, а самодельная
  прошивка USB-ТВ-тюнеров на Fujitsu/Socionext **MB8AC031** (FR30-ядро + aux + ARM): есть Python-
  **эмулятор FR-ядра** (tests/test_frq1.py) и модель окружения; к камерам отношения не имеет,
  но демонстрирует эмуляцию Milbeaut-семейства на Python.
- `t2r05_fx30-senser-map\` (158) — FX30 (живая камера): сервис-режим USB, скрытые режимы, open gate
  6.00/6.01 (25p/50p AVC, HEVC Main10 50p 45/150 Мбит/с, сенсор 5952×3968 → 3840×2560 = 1.55×
  суперсэмплинг); эмуляции нет, данные кодека — профиль выходных MP4.
- `Lincan19540_--_fx30-firmware-research\` (478) — **A7C II в QEMU (архив chocotan/a7c2-qemu)**:
  `qemu\code\source\qemu-sony-native.patch` (30 КБ, 11 файлов): машина `virt` (ARM64) + алиасы
  GIC→0xf13a1000/0xf13a2000, UART→0xf1000000, 4×`sony-hwtimer` @0xf1042000+i*0x1000 (IRQ 200+i),
  `sony-spacc-stub` @0xF7FC0000, catch-all `sony-cxd-bus-stub` @0xF0000000, ввод `sony-ui-input.c`
  (host-клавиши → chardev → очередь гостя); `qemu-sony-usb.patch` — sysbus-xHCI.
  Метод: **WBI warm-resume** — прошивка стартует из «тёплого» снапшота (страницы/таблицы со stage
  реальной камеры). Статус (qemu/README.md, 2026-10-28): **загрузка и картинка 640×480 родным
  рендером, меню работает**; первый setup падает в «системную ошибку» на экране даты.
  Доки `docs/tech/10-media-frontier.md` и `11-imaging-frontier.md` — **точное описание упора
  видеотракта**: «страница съёмки рисуется, область видоискателя чёрная»; JPEG-кодирование
  (`sdf_encode_jpeg`: дескриптор +0x20 PA, +0x28 len, +0x30/+0x32 W/H; DMM SID 0x0061003c),
  still-кодирование (`mc_still_enc_encode_frame`, очередь 0x8057060a, cmd 2003:010e, ответ +0x10
  status/+0x18 8Б), **movie**: `Codec::EncOpen` → очередь 0x8055001f (InfraAvbbcIf, не исполнитель),
  «EncOpen success ≠ закодировано»; софт-муксер MP4 в прошивке найден; **ни одного валидного
  JPG/MP4 от оригинальной прошивки не получено**; LIRO-пейринг кадров: очереди 0x8280074d/
  0x9088076b/0x8280084d (дескриптор 0x1003, 36 Б)/0x8280084e, завершение 0x8288076c (0x6003/0x6005),
  контейнер HOSDAP02 = 128Б хедер + 24930 Б метаданных + 614400 Б (640×480 RGBA4444).
  Контракт SD-бэкенда `rm-file-device.c`: подпись `55 aa`, 512Б секторы, BPB == длина/512.

---

## A. Как эмулируют Sony — сводка

1. **Полнофункционального «включил и работает» эмулятора Sony-камеры в источниках нет.** Ближайшие
   два уровня:
   - **ZV-E10 / a6400 (CXD90045, ARMv7): QEMU-машины с настоящими моделями устройств**
     (cokeenet_zve10-qemu поверх чужого `hw/arm/bionz.c`; ivica00 `bionz-x-research\qemu-a6400\qemu-overlay\`
     — самодостаточный overlay с моделями захвата/дисплея/GPU). Прошивка грузится до приложения;
     оба проекта останавливаются на av-cam (step 26 / очередь без получателя). Дисплей у a6400
     доведён до композиции YUV+OSD в QEMU-консоль; захват — синтетический Y8 через настоящий DMA-контракт.
   - **A7C II (ARM64): `virt`-машина + алиасы + WBI warm-resume** (Lincan19540 fx30 / chocotan a7c2-qemu):
     прошивка «просыпается» из снапшота, рисует родное меню 640×480; до записи не дошло —
     `11-imaging-frontier.md` документирует, что валидных JPG/MP4 нет ни у кого.
2. **Общий рецепт всех трёх**: (а) не эмулировать весь SoC, а закрыть **конкретные ожидания драйверов**
   (const-reg стабы, RF/Z0-правила по логам, «не выдумывать значения»); (б) **ввод через хост**
   (chardev → guest-очередь; ADC-лестницы кнопок через эмулируемый ЦАП); (в) **дисплей через DMA-модель
   в QEMU-консоль** (VPH/AIF ch51-58; VIP/CPYFB; ramfb); (г) тракты сенсор→ISP→кодер заменять
   **stand-in'ами**, а не моделированием — и именно на этом все останавливаются.
3. **Unicorn-эмуляция** (arcanelantern): вызов отдельных функций прошивки против образа+дампов —
   для проверки патчей, не для камеры.
4. **Olympus om-emu** — единственный «UI-полный» эмулятор (18 тел, µITRON+GUI нативно, карточная ФС),
   тоже со stand-in-сенсором и харнесс-стартом вместо ресета.
5. **Вывод для Z50**: у нас (QEMU-машина Z50 с boot-цепочкой и моделями) уже пройдена стадия,
   на которой застряли Sony-проекты (у них нет даже стабильного дисплея/ввода). Никто из них
   кодер/запись не эмулировал — прямого кода «как закодировать и записать MOV» в источниках нет.

## B. Данные о железе Milbeaut, которых нам не хватает (блок → источник → что известно → совпадение с Z50)

| Блок Z50 | Источник данных | Что известно [CODE] | Совпадение с Z50 |
|---|---|---|---|
| **Захват сенсора (SLVS/LVDS/MIPI, TG)** | `m10v_mono\...\MILB_Header\include\Image\PRO\__jdspro_*.h` (60 файлов, структуры `io_sen_top_apb` и пр.); `im_pro.h` (SEN: SLVS/LVDS/MIPI-D-PHY/MIPI-C-PHY, 7 IRQ, 11840×8960); GoPro `rtos_tasks` (SEN_IF0-3/SEN_VD/SEN_HD) | полные регистровые структуры SEN-блока SC2000 @0x28008000+; LVDS/MPIC/ELF/BUZ/DPC-макросы | имена юнитов совпадают с RTOS-трактом семейства; база у Z50 другая (проверять по firmware-декомпиляции services/capture) |
| **ISP-труба (SRO/B2B/STAT/PAS)** | там же (`__jdspro_sro/b2b/stat/pas_top_apb.h`, aeawb, af_*, hist); `m10v_ca7_rtos\ip\fj_ip\IQBin|ImageTuning|PDAF` | карта: SRO @0x28008000+, B2B @0x28410000, IMG_PIPE[3] @0x28400000 шаг 0x200000, STAT @0x28860000, PAS @0x28868000 | наш IMP (0x20380000, юниты +0x40000, тайлы) — другой слой той же трубы; сопоставление offset-в-offset не сделано ни в одном источнике |
| **B2R / R2Y / LTM / CNR (цвет→YUV, тонмап, шумодав)** | `__fb2r6a.h`, `__fr2y6a.h`, `__jdsltm1a_*`, `im_cnr.h`, `im_b2r.h`, `im_r2y.h`, `im_ltm.h`; GoPro `B2R_INT/LTM_*/R2Y_INT/CNR_OTF` | регистровые шапки + SRAM-таблицы; RTOS-задачи на каждую стадию | названия = задачи Z50-семейства; регистров Z50 нет нигде |
| **Кодер H.264 (наш 0x24070000)** | `m10v_ca7_rtos\...\movie\h264\` (RIBERY): h264_ribery.c 3732 строки — FIFO-контракт VRAW/VCPB, мультиканал, WDT; h264_if_record.c | API записи/плея, FIFO-структуры, PTS/DTS, Y-векторы; MMIO закрыт библиотекой | в декомпиляции Z50 (INDEX.csv) символов ribery/h264 НЕТ (0 вхождений; `codec` — 1: services/storage/family1_status_codec) — родство IP не доказано; FIFO-модель можно сопоставить с нашим `Z50_LAB_UNMODELED read 0x240704f0` |
| **Кодер H.265** | `m10v_ca7_rtos\...\movie\h265\` (WAVE, C&M vpuapi/vdi; firmware @0x7c000000/0xdee00000; SR «Sirius») | API + карты DMA-банков YC | Z50 не пишет H.265 (Z5II — да); для справки |
| **MP4/MOV муксер RTOS** | `m10v_ca7_rtos\...\media_meta\mp4\` (mp4_common.c, demux/mux/include) | каркас муксера на RTOS-стороне | у Z50 муксер тоже на стороне прошивки — наш энкмодель может сверить бокс-порядок |
| **Дисплей (наш 0x20140000/0x20144000)** | `m10v_mono\...\drivers\video\fbdev\socionext\disp8m-fb.c|disp8m-dpi.c|f_hdmi_tx14.c|fdb.c`; `mb86s27.dtsi`: CRTC «jdsdisp2b» APB @0x200f0000 + AHB @0x24000000, IRQ 76/77; DPI @0x20000000; HDMI @0x2c018000 | полный Linux-драйвер disp8m: регистры APB_OSD_GRIPO/OUT_FODATA/OUT_BLANKDT, ioremap 0x18000000, fdb-шина | **прямо в нашем диапазоне** (0x200xxxxx/0x24000000) — ближайший источник по регистрам дисплея Z50 |
| **IPCU (Linux↔RTOS, наша «SAPP»-связка)** | `drivers\sniipcu\` + `drivers\mailbox\f_ipcu.c|snrtos_ipcu.c` + `include\soc\mlb\ipcu.h` + uapi; `m10v_multimedia_server` (IPCU555, SENDID 6/ACKID 7, кадр = SEI+NALU) | полный контракт канала + **список ручек тракта** (ipcu_stream.h: RES/FPS/BITRATE/GOP/3DNR/EIS/LDC/ZOOM…) | Z50 использует ту же схему «RTOS кодирует → Linux пишет»; канал Z50 свой, но набор параметров применим |
| **EXS/клоки/ресеты** | `drivers\reset\reset-exstop.c`, `drivers\clk\clk-m8m.c`, `pm_domains.c` (EXS 0x1B110000, RAM_PD биты, CLKSTOP «2=run») | рецепты включения периферии | у Z50 EXS смещён (0x04280000), логика та же — уже частично в нашем эмуляторе |
| **DMA** | `drivers\dma\milbeaut-xdmac.c`, `mb8ac0300-hdmac.c`, `mb86s7x_hdmac.c`; `MILB_API dd_xdmac.h/dd_hdmac*.h` | регистры каналов, IDREQ | совместимо на уровне семейства; проверять по Z50 |
| **USB (известный блок)** | `drivers\usb\dwc3\dwc3-sn.c` (glue 0x1B110280, RAM_PD 0x1B110040 bit7) | glue-регистры, порядок включения | подтверждено ранее (док 40 — документ не входит в репозиторий; тот же блок) |

**Чего нет нигде** (искал: `git ls-files` + grep по всем перечисленным репо): MMIO-регистры кодера
H.264 Milbeaut (RIBERY/WAVE закрыты библиотеками); регистры IMP/SRO конкретно Nikon-варианта
(0x2038xxxx); дескрипторы кадров/каналов Z50-драйверов; эмулятор кодека; FDT/дампы реального Z50;
полная версия ma1co-форка QEMU (bionz.c/bionz_vip.c) — только патчи поверх него.

---

## C. Что взять в наш эмулятор Z50 (ранжировано, с оценкой работы)

1. **jds*/im_* регистровые заголовки SC2000** (`m10v_mono\ca7_rtos\...\MILB_Header\include\`) —
   скелет регистровых моделей захвата/ISP: SEN/SRO/B2B/STAT/PAS + LUT/SRAM-таблицы.
   Работа: сопоставить offset-карты с записями драйверов Z50 (firewere services/capture, INDEX.csv;
   модули `services/capture` — 4388 функций, `services/movie` — 1448, `drivers/tg` — 635).
   Оценка: дни; высокий эффект для IMP-модели (сейчас «регистры без пикселей»).
2. **Паттерн модели захвата a6400** (`bionz-x-research\qemu-a6400\qemu-overlay\hw\misc\cxd90045_cam.c`,
   921 строка, GPL-2.0) — sync-генератор + прерывания кадра + DMA-писатель Y8 в гостевую память
   по гостевым дескрипторам (адрес+stride из регистров) + AE-статистика 8×5. Перенести на
   Z50-блок захвата (адреса/IRQ из firmware). Оценка: 1-2 дня на адаптацию.
3. **Контракт Linux↔RTOS** (`m10v_multimedia_server\include\ipcu_stream.h` +
   `ipcu555_framed_source.cpp`) — список ручек тракта (RES/FPS/BITRATE/GOP/3DNR/EIS/LDC/ZOOM)
   и формат кадра «SEI+NALU». Сверить с ручками Z50; наш эмулятор должен отвечать в этом формате.
   Оценка: день на сверку + часы на правку.
4. **FIFO-архитектура кодека RIBERY** (`m10v_ca7_rtos\...\h264\h264_ribery.c`) — если кодер Z50
   того же семейства, модель строить как FIFO-мейлбокс (VRAW на вход, VCPB на выход, PTS/DTS,
   мультиканальность), а не регистровую. Проверка родства: в firewere INDEX найти функции,
   читающие 0x2407xxxx. Оценка: 0.5-1 день на проверку; сама модель кодера — недели (самое крупное).
5. **MOV-требования Nikon** (`waiw18_video-to-camera-mov\`): точные параметры проигрываемого
   камерой MOV (1080p59.94, H.265, PCM24; программный кодер) — валидатор нашего MOV.
   Оценка: часы.
6. **VPH-дисплеевый паттерн a6400** (`hw\misc\cxd90014_vph.c`) — каналы DMA (адрес/байт-линия/
   строки/pitch) + vsync-таймер + композиция в QEMU-консоль; у нас дисплей есть — использовать
   для сверки геометрии. Оценка: часы.
7. **Инструментальные приёмы**: const-reg стабы и WBI-загрузка (cokeenet bionz.patch), RF/Z0-правила
   по логам (cxd90045_camcore.c), lowmem-abort (sony_a6400.c), headless-сессии/patch-оверлеи
   (om-emu session.mjs), принцип «не выдумывать значения» (bionz-x evidence-доки).
8. **Не брать**: Sony-адреса 0xF0-0xFC (другое семейство), ISP-коэффициенты Sony
   (spica_musashi taps, S-Log таблицы), ipp-дизассемблер (другой ISA), Sigma fp 0xC07xxxxx
   (неродственное окно).

**Итог по главному вопросу**: готовой модели «сенсор→ISP→кодер→MOV» нет ни у Sony (ZV-E10, a6400,
A7C II — все остановились до записи), ни у GoPro/Milbeaut-семейства (эмуляции тракта нет вовсе),
ни у Olympus (stand-in сенсора). Но для нашего тракта реально брать: (1) регистровый каркас
Milbeaut-ISP (jds* заголовки SC2000), (2) рабочий паттерн DMA-моделей с гостевыми дескрипторами
(a6400 overlay), (3) контракт RTOS→Linux «SEI+NALU + ручки» (multimedia_server), (4) FIFO-модель
кодека RIBERY + RTOS-муксер MP4 (m10v_ca7_rtos), (5) требования Nikon к MOV (waiw18).
Главная дыра — регистры кодера H.264 именно Z50 (0x2407xxxx): их нет ни в одном источнике,
только наша декомпиляция.

## Первоисточники

- `<workspace>` — рабочее пространство исследований [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.ru.md) (в репозиторий не входит); `<tmp>` — временный каталог рабочей станции `C:\tmp`.
