# E4 — Поиск в сети: модели Milbeaut/кодеров/ISP в QEMU и чужой опыт «эмулятор пишет видео» (2026-12-04)

[English version](E4-WEB-REPORT.md)

> Архивный документ. Первоисточник: [`Z:\proshivka\mv10\sources\`](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.ru.md), 2026-12-04.

Под-исследование E4 (WebSearch/WebFetch). Каждая ссылка в этом отчёте
была открыта через WebFetch/WebSearch; если открыть не удалось — помечено «не открыта».
Метки: [CODE] — прочитан файл по ссылке (raw/API), [DOC] — только описание на странице (кодом не
подтверждено), [HYP] — гипотеза, [CODE+DOC] — и файл, и описание, [CODE-DOC] — прочитан документ/README
по ссылке, [CODE-LISTING] — получен листинг каталога через API, [CODE, LOCAL] — проверено по локальной
копии, [DOC; серия от …] — документальное подтверждение из серии исследований указанной даты. Дата
проверки каждой ссылки указана как «откр. 2026-12-04»; «не открывал» = взято из поисковой выдачи без
перехода.

Существующее (уже в `<workspace>\mv10\sources\`, не рекомендуется к повторному скачиванию, если не сказано иное):
`abaeyens_qemu-expeed`, `WonderLantern_{z7,z7ii,z30,z63,z8,z9,zr,z5}-qemu` и др., `new-Beginner_nikon-z62-qemu`,
`nightglasses_z7ii-qemu`, `Fly-beep-256_z62_qemu`, `LuoStickmin_{D750,D780,D850}-QEMU`, `cokeenet_zve10-qemu`,
`DavidBuchanan314_--_{ILCE-7M4-RE,Sony-ILCE-7M4-Linux}`, `ma1co_OpenMemories-Docs`, `ma1co_Sony-PMCA-RE`,
`fujihack_fujihack`, `ricoh-imaging_oss` (GR IV 1.21 + GR III 2.21 ядра), `m10v_mono`, `m10v_ca7_rtos`,
`linux-mainline-milbeaut`, `hypoxic_{GP2-linux-4.19.124,gopro-HERO7}`, `sony-zve10-gpl-2.02`, `flatpanda_om-emu`,
`soralis0912_MB8AC031-CFW`, `tron-forum_*` (T-Kernel).

---

## 1. Официальные/промышленные модели Milbeaut в QEMU или других симуляторах

### 1.1. Upstream QEMU: машины Milbeaut НЕ существует (негатив, проверено по первоисточнику)

Предположение «в upstream QEMU была машина Milbeaut M10V от Socionext» — **это не так**:

- Листинг `hw/arm` в зеркале qemu/qemu через GitHub API
  (https://api.github.com/repos/qemu/qemu/contents/hw/arm, откр. 2026-12-04): 122 файла,
  ни одного с именами milbeaut/m10v/socionext/uniphier. Есть allwinner, aspeed, bcm283x, fsl-imx*,
  tegra, npcm, stm32, zynq/versal — Milbeaut отсутствует. [CODE]
- `hw/arm/milbeaut.c`: raw-файлы на https://raw.githubusercontent.com/qemu/qemu/master/hw/arm/milbeaut.c
  и https://gitlab.com/qemu-project/qemu/-/raw/master/hw/arm/milbeaut.c — оба 404 (откр. 2026-12-04). [CODE]
- История коммитов пути: https://api.github.com/repos/qemu/qemu/commits?path=hw/arm/milbeaut.c —
  пустой массив (путь никогда не существовал; откр. 2026-12-04). [CODE]
- `hw/char` — файлов milbeaut/m10v/socionext нет
  (https://api.github.com/repos/qemu/qemu/contents/hw/char, откр. 2026-12-04). [CODE]
- Страница документации https://www.qemu.org/docs/master/system/arm/milbeaut.html — 404
  (откр. 2026-12-04). [DOC]
- В qemu-devel патчей по «milbeaut» не публиковалось: поиск (WebSearch, 2026-12-04) находит только
  серии ядра Linux 2019 г. «Add basic support for Socionext Milbeaut M10V SoC»
  (https://lkml.iu.edu/1902.2/02222.html — v2, не открыта мной; цитируется поиском) и
  https://lkml.rescloud.iu.edu/hypermail/linux/kernel/1903.0/01378.html — v4, не открыта мной.
  Страница lore.kernel.org/qemu-devel/?q=milbeaut у WebFetch вернула 404 (откр. 2026-12-04),
  patchwork.ozlabs.org — таймаут. Итог считаю достоверным по совокупности: как машины, так и
  попыток патча нет. [DOC]

Уточнение по ядро-поддержке: mainline-поддержка M10V (клоки, таймеры, UART, pinctrl, DT
`milbeaut-m10v-evb.dts`) влита в Linux ~5.1–5.4 от Socionext (Sugaya Taichi) — она у нас уже есть
(папка `linux-mainline-milbeaut` в sources), это не QEMU.

Практический вывод для Z50: официальной модели M-10V не существует ни в QEMU, ни где-либо ещё;
наш самодельный эмулятор — единственный в своём роде, опираться на «чужую официальную модель
Milbeaut» нельзя.

### 1.2. Фирменный «Milbeaut simulator / emulation environment» Socionext

Поиски (WebSearch 2026-12-04: «Socionext Milbeaut SDK simulator emulation environment tool»,
«github milbeaut emulator OR qemu machine SC2000»): открытых материалов нет. Socionext продаёт
ISP-платформу с инструментами тюнинга, но публичных страниц/архивов симулятора не нашлось —
только маркетинг (socionext.com/en/products) и сторонние проекты (stubby, hackaday GR III).
Отметка: референс-страница https://www.socionext.com/en/products (откр. через поиск, не fetch —
содержимое не проверял детально). SC2000A eval-материалы сверх уже скачанного брифа SC2000
(a6-docs) поиском не найдены. [DOC]

### 1.3. UniPhier-модели

- UniPhier в QEMU отсутствует (см. API-листинг hw/arm выше — файлов uniphier нет). [CODE]
- UniPhier живёт в TF-A/U-Boot/Linux: документация Trusted Firmware-A
  «Socionext UniPhier platform» https://trustedfirmware-a.readthedocs.io/en/v2.2/plat/socionext-uniphier.html
  (поисковая выдача, сам не открывал — детально не проверено); DT `uniphier-ld20-ref.dts` в ядре.
  Платформа UniPhier в TF-A объявлена к деprecation (нет code owner):
  https://lists.trustedfirmware.org/archives/list/tf-a@lists.trustedfirmware.org/thread/BEZNZQLCVACANXPZTDVBWAVZXYY4G5YP
  (поисковая выдача, не открывал). [DOC]
- Вывод: emulator-сцены UniPhier тоже нет — только BSP-исходники. Для Z50 это мимо
  (UniPhier = ТВ/авто SoC Panasonic/Socionext, другое поколение IP).

## 2. Sony: эмуляция камер (BIONZ X/XR, MB8AC031)

### 2.1. ma1co/OpenMemories-CI + форк ma1co/qemu — «QEMU for Sony BIONZ image processors» (главная сетевая находка по Sony)

- Репо: https://github.com/ma1co/openmemories-ci (откр. 2026-12-04): «This repository emulates several Sony
  cameras in qemu. The tests run automatically on GitHub Actions»; скриншоты — рабочие меню/просмотр на
  **CXD4108** (DSC-T100, DSC-G3). 51 коммит, 30★. [DOC]
- Форк https://github.com/ma1co/qemu — описание «QEMU for Sony BIONZ image processors», GPL-2.0, 26★,
  база QEMU ~5.x (79 тыс. коммитов upstream; VERSION не показан). [DOC]
- `hw/arm/bionz.c` (47 КБ, https://raw.githubusercontent.com/ma1co/qemu/master/hw/arm/bionz.c, откр.
  2026-12-04): **пять машин Sony**: cxd4108 (2×ARM926, UART 0x74200000, DMA 0x70500000, SDHCI 0x50000000,
  JPEG 0x78c00000, rate-контроллеры 0x79200000, cpyfb 0x79700000, VIP 0x79800000, cam_sync 0x78100000,
  sysv 0x76700000, аудио 0x79900000), cxd4115/cxd4132 (arm11mpcore), **cxd90014 и cxd90045 (Cortex-A5,
  «main+boss»), SDHCI 0xf0304000**; загрузка firmware тремя путями: `-kernel` (трамплин в boot ROM
  `0xe51ff004`), `-bios` в boot ROM, **парсер NAND-образа с сигнатурой "EXBL"** (поля offset/size/base
  бут-блока 0x40/0x44/0x50). [CODE]
- Модели устройств по файлам: `hw/dma/bionz_{cpyfb,dma,jpeg}.c`, `hw/misc/bionz_{boss,cam_sync,ldec,meno}.c`,
  `hw/timer/bionz_{hwtimer,sysv}.c` (листинги GitHub API, откр. 2026-12-04). [CODE]
- **`hw/dma/bionz_jpeg.c` (откр. 2026-12-04) — идеальный образец шаблона «регистры + гость-RAM + хост-кодек
  + IRQ»**: 3 канала дескрипторов (ctrl/data/addr/num_cpy/num_skip/num_repeat, шаг 0x80), таблицы
  квантования гость пишет в регистры 0x6c–0xEB, по команде модель собирает JPEG-заголовок 0xa9 байт
  (QEMU_BUILD_BUG_ON на размер) из гостевых q-таблиц, читает энтропийные данные из памяти гостя
  (`cpu_physical_memory_read`), **декодирует на хосте libjpeg** (jpeg_mem_src, raw_data_out 4:2:2/4:2:0),
  пишет пиксели в память гостя по stride из дескриптора и поднимает IRQ
  (`s->reg_intsts |= 1 << (i*4)`). Скалирование — степени двойки через `reg_scale_ctrl`. Это
  зеркальный аналог того, что нам нужно для H.264-кодера Z50 (у них JPEG-decode, нам H.264-encode),
  единственный найденный в сети публичный пример такого шаблона на уровне целого устройства. [CODE]
- Чего нет: framebuffer/сканаута нет вообще (в hw/arm/bionz.c нет дисплейного устройства); видеотракта
  (H.264/кодер) нет — «rc»-блоки это rate-контроллер JPEG; запись видео (MJPEG-фильмы T100) не эмулируется.
  Платформа CXD4108 = Sony «Prius» 2007 г., **не Milbeaut** (локально:
  `sources\ma1co_OpenMemories-Docs\hardware.rst:17-19` — CXD4108 Prius ≠ MB8AC102 Gaia). [CODE]
- Применимость к Z50: архитектурный образец (шаблон bionz_jpeg.c), не код. Семейство cxd90045
  (a6400/ZV-E10) в форке заводится на Cortex-A5 — то же поколение «Linux-камера», но чип Sony.

### 2.2. chocotan/a7c2-qemu — A7C II (BIONZ XR CXD90057) в QEMU ARM64, запись H.264 заявлена, но НЕ доведена

- Репо: https://github.com/chocotan/a7c2-qemu (откр. 2026-12-04): «Reproducible ILCE-7CM2 firmware boot
  experiment», MIT, 12★, 69 коммитов, документация по-китайски, активность по файлам progress — октябрь–
  ноябрь 2026. Реальная машина двухчиповая: «AP (ARM64 Linux) + CP (协处理器与 ISP / 编码 / 显示 ASIC)» —
  в эмуляторе AP живой, **CP смоделирован на хосте**. [DOC]
- Состав (листинги GitHub API, откр. 2026-12-04): `source/qemu-sony-native.patch` (30 КБ) — патч QEMU
  на машине `virt`: таймеры sony-hwtimer 0xf1042000 (по образцу ma1co/bionz_hwtimer), заглушка крипты
  SPAcc 0xF7FC0000 (поллинговые биты для re-keying eMMC), catch-all-стаб 0xF0000000–0xFFFFFFFF,
  алиасы GIC/UART; **кодера/ISP в патче нет**. `source/cp-boot/` — нативные модели периферии CP:
  GPIO, SCU, TPU, eDMA, PL080-route, p1-spi-monitor/ssi, **notify-IPC + native-peer-ram-qemu.c
  (разделяемая RAM AP↔CP)**, драйверы-тесты (run-native-cp.py 54 КБ). [CODE]
- **Про запись видео — два противоречащих источника из одного репо:** README [DOC] заявляет «640×480
  H.264 recording» и «видеокодек — софт-модель, запись на карту — штатными интерфейсами прошивки»;
  но свежайший `docs/tech/10-media-frontier.md`
  (https://raw.githubusercontent.com/chocotan/a7c2-qemu/main/docs/tech/10-media-frontier.md, откр.
  2026-12-04) пишет обратное: «Movie 另缺实际初始 extent/source/ring、自然 Stop/Close、Combine 最终 MP4»,
  «最新原生没有媒体作业或产物», **«capture_verified=false», ни одного оригинального JPG/MP4 не получено**.
  Достоверно работает другое: **штатный стек хранения прошивки (RM/Fsys) против виртуальной карты
  FAT16** — контракт бэкенда `rm-file-device.c` (сигнатура «55 aa», 512-байтные секторы, BPB = длина/512),
  оригинальный Open/Read/Close-чекер. Для нас это прямой референс на наш критерий «прошивка сама пишет
  файл на карту». [DOC]
- Вывод: репо активно (ноябрь 2026), но «эмулятор камеры, который пишет видео» из него **не сделать
  выводом** — тракт у них не закрыт так же, как у нас. Ценность: паттерн «AP в QEMU + CP нативно на хосте
  через peer-RAM», контракт rm-file-device, дисциплина progress-доков.

### 2.3. chocotan/zve10-qemu — ZV-E10 2.03 в QEMU 11.1.2

- https://github.com/chocotan/zve10-qemu (откр. 2026-12-04): запуск настоящего стока ZV-E10 2.03:
  командная строка системы, **оригинальные меню 640×480, рисуемые оригинальным AP-софтом**, навигация
  через оригинальный EventManager/UI-поток; явно «没有实时取景、拍照或录像» — **нет live view, съёмки
  и записи**; сенсор/объектив/ISP-процессор не эмулируются. MIT, 3★, 14 коммитов, QEMU 11.1.2 +
  Bootlin ARMv7 тулчейн, прошивка не в git ([docs/setup.md](../setup.md)). [DOC]
- Ценность для нас: свежая машина на **CXD90045 = ближайшее поколение Sony к нашему ARMv7-миру**, чужой
  способ «кадры пишет оригинальный AP, хост только экспортирует 640×480» (у нас так же — gui-latest.ppm);
  [docs/setup.md](../setup.md) = рецепт распаковки прошивки ZV-E10. Наличие одновременно у cokeenet (локально) и
  chocotan (в сети) двух независимых ZV-E10-эмуляторов — полезно сравнить.

### 2.4. nolan2628/ZVE10-Astra-Public — перенос touch-меню ZV-1M2 → ZV-E10 + своя QEMU-машина zve10

- https://github.com/nolan2628/ZVE10-Astra-Public (откр. 2026-12-04): GPLv3, 198★, 9 коммитов; машина
  `-M zve10` с **софт-растеризатором «640×480 Morton Z-order RGBA4444»** (нестандартный порядок тайлов
  кадра — полезно знать про формат framebuffer Sony), браузерный пульт (astra_web_qemu.py), кростулчейн
  Bootlin ARMv7, **Zig-сборка shim-библиотек** (SONAME-переписывание, переименование 557 конфликтных
  символов, appFw.so на отдельном стеке 16 МБ). Ссылается на chocotan/zve10-qemu и chocotan/a7c2-qemu
  как upstream-исследования. [DOC]
- ISP/кодера нет. Для Z50: приём «shim-библиотеки + Zig» и браузерный пульт — методы; Morton Z-order
  RGBA4444 — подсказка по форматам кадров ASTRA (на Milbeaut другие).

### 2.5. Остальное по Sony (кратко, проверено по локальным копиям)

- `ivica00/bionz-x-research` — уже у нас (`sources\bionz-x-research`): в сети он же подаётся как
  «QEMU + Unicorn, boot реальной прошивки a6400» (Reddit/HN/DigitalCameraWorld через поиск
  2026-12-04; HN: https://news.ycombinator.com/item?id=50667212 — не открывал). У них внутри уже есть
  `qemu-a6400` и доки `EMULATOR_ENHANCEMENT_GUIDE.md`, `QEMU_UNICORN_BLOCKER_PLAN.md` — это к под-исследованию
  E3 (локальный разбор), из сети дополнять нечего. [DOC]
- `DavidBuchanan314/Sony-ILCE-7M4-Linux` и `ILCE-7M4-RE` — уже у нас. Локальная проверка
  (2026-12-04): первый = GPL-дерево ядра (linux-kernel + elpspacc), второй = bootrom/emmc_boot/
  payloads/tools (fastboot-эксплойт). **Модели железа/эмулятора у Buchanan нет вообще** — он грузит
  настоящий Linux на камере. Вопрос «как поднималось» — ответ: не эмуляцией, а
  BootROM-эксплойтом и нативной загрузкой. [CODE, LOCAL]
- `cokeenet/zve10-qemu` — уже у нас; в сети описывается как карта структуры CXD90045/ASTRA + полная
  распаковка/перепаковка官方 прошивки (GEN1_SYSTEM_STRUCTURE.md и т.п.). [DOC]
- MB8AC031-эмуляции: поиск (китайский, 2026-12-04) ничего сверх нашего `soralis0912_MB8AC031-CFW`
  (у нас) не дал; эмулятора a6000 (MB8AC031 — трактовка исходного вопроса; фактически a6000 = BIONZ X CXD90045-класса
 前身 CXD90044?) отдельного нет: по запросам «a6000 qemu firmware emulation» нашлись только RafalB82
  (у нас) и те же проекты.

## 3. Другие камеры с эмуляторами: как у них сделан тракт до видеофайла

### 3.1. Canon / Magic Lantern (qemu-eos) — самый зрелый эмулятор камер, кодека НЕТ

- Основной источник: ветка `qemu` на https://foss.heptapod.net/magic-lantern/magic-lantern/-/tree/branch/qemu/contrib/qemu
  (Mercurial, HeptaPod). README.rst открыт raw-файлом
  https://foss.heptapod.net/magic-lantern/magic-lantern/-/raw/branch/qemu/contrib/qemu/README.rst
  (откр. 2026-12-04). [CODE-DOC, README прочитан]
- Что моделируется (по README): загрузчик + AUTOEXEC.BIN/DISKBOOT.BIN (DIGIC 2–7); **DryOS/VxWorks
  heartbeat-таймер и переключение задач** на всех поддерживаемых моделях; UART/DrySh (DIGIC 4–7);
  **EDMAC memcpy с геометрией** («matches the hardware closely, but not perfectly»); кэш-хаки
  (частично), RTC, MPU-свойства (частично), serial flash; **файловый I/O на SD/CF на большинстве
  моделей**; GUI/меню на ~20 EOS-моделях DIGIC 3–5 (ограниченно DIGIC 6/7 и PowerShot); кнопки
  клавиатурные, раскладка своя у каждой модели («Press F1 … they are model-specific»); secondary
  ядра DryOS (Eeko, AE-процессор 5D4) — частично. База **QEMU 2.5.0**. [DOC]
- **Что НЕ моделируется** (раздел WIP/не сделано): «Most hardware devices (audio chip, ADTG, FPGAs,
  **JPCORE**, image processing engine…)», сенсор, LiveView/съёмка — WIP, dual-core IPC, touch screen.
  **JPCORE = кодек-блок Canon, прямо назван неэмулируемым** — видео/кодек в README не упоминается
  вовсе, т.е. тракт до фильма у Canon-эмулятора закрыт так же, как у нас. [DOC]
- Зеркало на GitHub `reticulatedpines/magiclantern_simplified` (проверено API, откр. 2026-12-04):
  qemu-части в нём НЕТ (нет contrib/qemu) — берут только с HeptaPod. [CODE]
- Применимость к Z50: мозаика та же, что у нас (меню/кнопки/файловый I/O есть, кодека нет) —
  образцов кодера не даёт; полезен как самый долгоживущий пример дисциплины «модель устройства =
  разбор по прошивке» и как источник приёмов EDMAC-геометрии (у нас это ресайзер/IMP).

### 3.2. Fujifilm (fujihack) — эмулятора нет, только Unicorn-harness

- Локальная проверка `sources\fujihack_fujihack` (2026-12-04): весь «эмулятор» — `etc\unicorn\main.py`
  (Unicorn ARM, печать регистров, подстановка сниппетов; entry.S/stub.S/rust.rs — харнессы) +
  `etc\screen.c`. Полного эмулятора камеры нет. [CODE, LOCAL]
- Сеть: поиск «fujihack fujifilm firmware emulator qemu» (2026-12-04, лимит поиска — ответ модели,
  не источников; но локальный факт закрывает вопрос). Гипотеза «QEMU-эмулятор Fujifilm в wiki
  FujiHack» кодом не подтверждена. [CODE]

### 3.3. GoPro — эмулятора нет

Поиск «GoPro firmware emulator HERO8 qemu» (2026-12-04): ни одного проекта эмуляции GoPro-прошивки;
находки — общие гайды по QEMU и GoPro Labs (https://gopro.github.io/labs — официальные
экспериментальные прошивки, не эмулятор). Для GP1/GP2 (наш кремний!) эмулятора не существует —
наш z50-эмулятор фактически единственный в семействе M10V/M20V. [DOC]

### 3.4. Ricoh/Pentax — эмулятора нет; RTOS подтверждён eSOL eT-Kernel

- Поиск (2026-12-04): QEMU-машины для GR III/Pentax нет; активная работа — `hhornbacher/gr3x-fw-hack`
  (уже у нас как `gr3x-fw-hack`), hackaday.io/project/191721 «Ricoh GR3(x) firmware exploration and
  hacking» — запуск своих приложений без правки прошивки. [DOC]
- Пресс-релиз eSOL «RICOH IMAGING Selects eSOL's eT-Kernel Platform»
  (https://esol.com/news/news_16.html, из поисковой выдачи, не открывал) — подтверждение, что RTOS
  Ricoh/Pentax = eT-Kernel (свой род T-Kernel, как у нашего Z50). [DOC]
- «GR III doom» / GRKit — нативный код в RTOS, не эмуляция (у нас всё разобрано). yunhyok-разборы
  исполняют оригинальный код в angr/Unicorn по кускам — не эмулятор камеры. [DOC]

### 3.5. Hasselblad — эмулятора нет; X2D/X2DII: Android-часть без эмуляции камера-тракта

- Поиск «Hasselblad X2D Android emulator AOSP» (2026-12-04): эмулятора нет; найдены
  https://github.com/Konamill-bot/x2d-cim-notes (у нас) — **негативный результат** RE CIM-прошивки X2D,
  и Reddit-пост про RE X1D-50c (https://www.reddit.com/r/hasselblad/comments/1xjnpqf/, не открывал).
  DigitalCameraWorld: юристы Hasselblad давили на джейлбрейк-проект (страницу не открывал). [DOC]
- Android-эмулятор для X2DII (а X2DII действительно Android-класс) в открытом доступе не найден;
  локальные `Jimmy6Smiles_Hasselblad-X2DII-400MP-Source` и `derrickyau9_--_Hasselblad-X2DII-ADB-Enable`
  — материалы к ADB/исходникам, не эмулятор. [DOC]

### 3.6. Olympus/OM, Sigma, Leica — без изменений: полных эмуляторов нет

- Olympus: единственный содержательный — `flatpanda/om-emu` (уже у нас; MN10300, OSD-engine, VSC —
  без видеотракта). Сеть новых не дала (в прошлых сериях уже смотрели; в этой серии поиски
  не тратились). Sigma fp/Leica: по поисковым запросам этой серии эмуляторов нет — только моды/патчи
  (fp-codec-lab, fpl-modkit, leica-m10-toolkit — всё уже у нас). [DOC]

### 3.7. Ambarella и i.MX/OMAP/STM32-камеры

- Ambarella: QEMU-машины нет (поиск, лимитированный ответ модели; сам факт согласуется с листингом
  upstream hw/arm — файлов ambarella нет, проверено в п.1 через тот же API-листинг). [CODE+DOC]
- i.MX: в upstream QEMU есть машины fsl-imx25/31/6/6ul/7/**8mm/8mp** (тот же API-листинг hw/arm,
  откр. 2026-12-04) — т.е. сам SoC моделируется, но **ISP/кодек i.MX8 не моделируются** (в upstream
  hw нет ни одного кодека — см. п.4). [CODE]
- OMAP/STM32: upstream-машины есть (omap, stm32f1xx/f2xx/f405/l4x5 в том же листинге), медиа-блоков
  (IVAHD и т.п.) в моделях нет. [CODE]

### 3.8. Промежуточный вывод по п.3

Ни у одной камеры (Canon, Fuji, GoPro, Ricoh, Hasselblad, Olympus, Sigma, Leica, Ambarella)
**нет полноценного эмулятора с видеотрактом**. Ближайшие к цели — chocotan/a7c2-qemu (п.2.2: запись
заявлена, не доведена) и WonderLantern zr-qemu (у нас: запись реально работает, см. п.6). У Canon —
самая большая отработанная база моделей периферии (EDMAC, MPU, файловый I/O), у ma1co — лучший
шаблон «регистры+RAM+хост-кодек+IRQ» (bionz_jpeg.c, п.2.1).

## 4. Модели аппаратных видеокодеров в QEMU вообще

### 4.1. Upstream QEMU: ни одного устройства кодека (негатив, по коду)

- В hw upstream QEMU каталога `video` не существует: hw/meson.build
  (https://raw.githubusercontent.com/qemu/qemu/master/hw/meson.build, откр. 2026-12-04) содержит
  только `subdir('display')` и `subdir('virtio')` из медиа-имен. [CODE]
- goldfish в upstream — только RTC: hw/rtc/meson.build
  (https://raw.githubusercontent.com/qemu/qemu/master/hw/rtc/meson.build, откр. 2026-12-04) —
  единственная строка `CONFIG_GOLDFISH_RTC → goldfish_rtc.c`; в hw/misc/meson.build goldfish-строк
  нет (откр. 2026-12-04). Камеры/кодеков goldfish в upstream нет — они живут в собственном форке
  QEMU внутри Android Emulator (android.googlesource.com/platform/external/qemu), где камера
  подаётся гостю через goldfish pipe с хост-стороны (webcam0/emulated/virtualscene), т.е. это
  транспорт кадров, а не регистровая модель кодека; точный путь файла камерного сервиса в текущем
  дереве не найден (пробовал android/…/emu/ — listing без «camera»; помечаю «точный файл не открыт»).
  [CODE+DOC]

### 4.2. OpenIPC/qemu-bench — ГЛАВНАЯ НАХОДКА ЗАДАЧИ: регистровые модели видеокодеров для камерных SoC, с реальным кодированием

- Репо: https://github.com/OpenIPC/qemu-bench (откр. 2026-12-04): «QEMU models of IP-camera, DVR/NVR
  and STB SoCs — HiSilicon, Goke, Xiongmai, Anyka, SigmaStar, Novatek; boots unmodified OpenIPC and
  vendor firmware». ~147 машин, 592 коммита, 25★; база QEMU v10.2.0 (setup.sh скачивает дерево
  QEMU и накладывает свои hw/include/patches). SPDX моделей — GPL-2.0-or-later (2026, Dmitry Ilyin /
  OpenIPC). [DOC]
- **`qemu/hw/misc/hisi-vedu.c` — это ровно тот шаблон «регистры + DMA из ОЗУ гостя + кодер + кольцо +
  IRQ», которого нам не хватает** (raw-файл прочитан:
  https://raw.githubusercontent.com/OpenIPC/qemu-bench/master/qemu/hw/misc/hisi-vedu.c, откр.
  2026-12-04): [CODE]
  - MMIO 0x10000 на 0x11410000: INTMASK 0x0000 (бит 0 EOP), INTCLR 0x0004 (write-1-clear),
    START 0x0008, PIC_SIZE 0x0014 ((W−1)|(H−1)<<16), RESET 0x004C, REG_IMAGE 0x0058 (адрес
    «картинки регистров» в DDR), INTSTAT 0x3000, RAWINT 0x3004, BUS_IDLE 0x3010;
  - **большая часть конфигурации живёт в DDR-«регистровом образе»** (`vedu_fetch()` по START):
    адреса luma/chroma в +0x104/+0x108, stride +0x1f4, база/размер стрим-кольца +0x16c/+0x4a0,
    ячейки WP/RP +0x12c/+0x130, slice QP +0x61c, PTS +0x4a4/+0x4a8 — тот же приём «дескрипторные
    банки в ОЗУ», что у нашего кодера Z50 (банки 0x470/0x474/0x490, кольцо 0x4B0/0x4B4 у abaeyens);
  - вход: `vedu_dma_read()` → `dma_memory_read(&address_space_memory,…)`, `vedu_load_nv12()` читает
    NV21 построчно с обработкой паддинга/краёв; выход: `ring_write()` пакетов «64-байтный заголовок
    (длина, NAL-тип, канал, PTS, бит last-slice) + payload» в кольцо гостя и обновление ячейки WP
    (`vedu_stl(wp_cell, c->scanned)`);
  - **кодирование настоящее, без внешних библиотек**: модель парсит SPS/PPS САМОГО ГОСТЕВОГО
    драйвера (`hevc_parse_sps/pps`, `h264_enc_parse_headers`), свои slice-заголовки пишет
    BitWriter'ом (`bw_ue/bw_se`) и зовёт `h264_pic_slice_cabac/cavlc` из `hantro-h264.c` или
    `hevc_enc_slice_data` из `hevc-enc.c` (в репо лежат `hantro-h264.c` + таблицы
    `hantro-h264-tables.h` + `hantro-h264-inter.c.inc` и `hevc-enc.c` + `hevc-enc-inter.c.inc` —
    то есть межкадровое кодирование, не I_PCM/skip-заглушка);
  - завершение: таймер +1 мс виртуального времени после START, затем IRQ (SPI 47/48, два SysBus
    IRQ), статусы EOP/BUF_FULL/RING_FULL; трассировка `dump-dir` → `vedu-<n>.h264/.h265/.mjpeg`;
  - ограничения честно перечислены в коде: PIC_MAX 4096, кольцо ≤64 МиБ, ≤8 каналов, без B-слоев/
    weighted pred/tiles/WPP, deblock всегда (0,0), референс — только собственный предыдущий кадр.
- **Остальные кодеки того же репо** (листинг qemu/hw/misc, откр. 2026-12-04): [CODE-LISTING]
  - `gm-h264e.c` — Grain Media MCP280 H.264-кодер («producing real slices» по README); рядом полная
    камерная обвязка Grain Media: `gm-vcap.c`, `gm-cap020.c`, `gm-isp.c`, `gm-3dnr.c`, `gm-scaler.c`,
    `gm-scal010.c`;
  - `hevc-enc.c` — общий H.265-кодер (используется и для Novatek «H.26x engine codes real H.264/
    H.265 под родные заголовки драйвера» по README);
  - `hisi-vdec.c`, `hisi-jpgd.c`, `hantro-h264.c` — декодеры (Hantro VC8000D/G2, WAVE5 у SigmaStar —
    по README через libavcodec);
  - **тракт захвата**: `hisi-vi.c`, `hisi-viu.c`, `hisi-vou.c`, `hisi-mipi-rx.c`, `hisi-scene.c`
    (VI/VPSS с «frames» — синтетический источник кадров), у Axera — `axera-vin.c`, `axera-vcmd.c`,
    `axera-ivps-engine.c`, у Ambarella — `amb-dsp.c`, у Anyka — `ak-isp.c`, у Fullhan — `fh-isp.c`,
    `fh-v200-isp.c`, `fh-v200-vpu.c`, `fh-csi.c` — то есть смоделированы и сенсорная сторона, и ISP,
    и скейлеры, и кодер — полный конвейер, аналогичный нашему «сенсор → ISP → ресайзер → кодер»;
  - README (93 КБ) заявляет загрузку неизменённых прошивок до «full Linux userspace» и пример:
    Xiongmai «streams H.265 over RTSP from a test picture» — т.е. видеотракт проходит целиком через
    модель. [DOC]
- Применимость к Z50: **семейство не Milbeaut, но архитектурный донор без ограничений лицензии
  (GPL-2.0+)**: (а) ready-made H.264 CABAC/CAVLC + H.265 энкодеры, которые можно переиспользовать
  вместо I_PCM-заглушки abaeyens; (б) шаблон DDR-регистрового образа/кольца пакетов с WP/RP —
  сверить с нашим протоколом драйвера Z50 (статусы 0x240704F0/4F4, кольцо); (в) синтетическая сцена
  в `hisi-scene.c` — образец для нашего сенсора; (г) дисциплина «модель читает заголовки гостевого
  драйвера, а не выдумывает протокол».

### 4.3. virtio-video / vhost-device-video — хост-кодек через V4L2, но не регистровая модель

- vhost-device-video (Rust, staging):
  https://raw.githubusercontent.com/rust-vmm/vhost-device/main/staging/vhost-device-video/README.md
  (откр. 2026-12-04): «virtio-video device using the vhost-user protocol», транслирует virtio-video
  v3 в **V4L2 mem2mem stateful decoder** («targets Arm SoCs that implement stateful decode/encode
  devices such as Qcom Venus, RPi, MediaTek»), для теста — vicodec (FWHT 640×480); «work-in-progress»,
  гостю нужен out-of-tree драйвер; QEMU подключает через `-device vhost-user-video-pci` + chardev
  socket + `share=on`. Encoder-бэкенда пока нет (только v4l2-decoder и null). [DOC]
- В mainline QEMU устройства virtio-video нет (обсуждение 2020-05:
  https://lists.nongnu.org/archive/html/qemu-devel/2020-05/msg05882.html — из поисковой выдачи, не
  открывал). Зрелая реализация протокола — crosvm (doc: https://crosvm.dev/doc/devices/virtio/video/
  index.html — из поисковой выдачи, не открывал). [DOC]

### 4.4. virtio-media (ChromeOS) — V4L2 в гостя через virtio; crosvm-only

- https://github.com/chromeos/virtio-media: README
  (https://raw.githubusercontent.com/chromeos/virtio-media/main/README.md, откр. 2026-12-04):
  «encapsulation of V4L2 API into virtio», virtio device ID 48, commandq+eventq; режимы:
  passthrough хостового V4L2-устройства (`v4l2_device_proxy.rs`) и эмуляция (`simple_device.rs`,
  FFmpeg-декодер в extras). TRY_IT_OUT.md (откр. 2026-12-04) — все примеры только на crosvm
  (`--simple-media-device`, `--v4l2-proxy /dev/video0`, `--media-decoder=ffmpeg/vaapi`);
  **QEMU-реализации в репо нет** (листинг top-level: только device/driver/extras). [CODE+DOC]

### 4.5. RFC «QEMU video subsystem» (2025-03) — только предложение, про камеры, не про кодеки

- https://lists.gnu.org/archive/html/qemu-devel/2025-03/msg02804.html (откр. 2026-12-04): David
  Milosevic (9elements), «video subsystem in QEMU … similar to how QEMU handles audio», первый шаг —
  UVC-эмуляция с бэкендами V4L2/GStreamer/libcamera (`-videodev v4l2,id=cam0,… -device usb-video`);
  virtio-video/virtio-media упомянуты как «future extensions»; кода в письме нет. [DOC]

### 4.6. Xilinx VCU — модели нет

- Xilinx/AMD wiki «QEMU Device Model Development»
  (https://xilinx-wiki.atlassian.net/wiki/spaces/A/pages/861569267/, откр. 2026-12-04) — это туториал
  «напишите модель сами» (вымышленный amd-xor-test, 2 регистра); **ни слова про VCU/кодек**. Поиск
  «Xilinx VCU encoder QEMU device model» (2026-12-04) модели не находит; вывод: у VCU (H.264/H.265
  4K60) QEMU-модели нет, стек VCU требует железо. [DOC]

### 4.7. hantro / venus / cedrus / rkvenc / exynos MFC / OMAP IVAHD — моделей нет

- Поиск «qemu device model "hantro" OR "cedrus" OR "rkvenc" OR "exynos mfc"…» (2026-12-04): моделей
  нет; существуют только Linux-драйверы с описаниями регистров (cedrus — drivers/staging/media/sunxi/
  cedrus, LWN https://lwn.net/Articles/752333/ — из выдачи, не открывал; hantro — staging/media/
  hantro; s5p-mfc; rk-деревья) — **эти драйверы и есть лучший референс регистров**, если понадобится
  чужой образец регистра-уровня. До OpenIPC/qemu-bench это был бы пустой пункт; теперь образцы есть
  (п.4.2). [DOC]

### 4.8. i.MX8 ISP — модели нет

- В upstream hw/arm есть машины fsl-imx8mm/imx8mp (API-листинг п.1), но ни одного ISP-устройства
  upstream нет (hw/meson.build не содержит «isp»-подкаталога; весь codec/ISP-слой отсутствует).
  Поиск «i.MX8 ISP qemu» отдельных проектов не дал. [DOC]

### 4.9. Итог по п.4

До этой серии публичный образец «регистры+DMA+хост-кодек+IRQ» был один в своём роде —
`expeed6_h264.c` у abaeyens. Теперь их три класса: (1) **OpenIPC/qemu-bench — регистровые модели
кодеров камерных SoC с настоящим CABAC/CAVLC/HEVC-кодированием** (лучший донор), (2) ma1co/bionz_jpeg
(хост-libjpeg, шаблон декодера), (3) virtio-video/virtio-media (хост-V4L2, не регистровый уровень).
Регистровых моделей Milbeaut-кодера по-прежнему нет нигде — протокол придётся снимать с прошивки
Z50, но сам движок кодирования можно взять готовый у qemu-bench.

## 5. Документация Milbeaut M-10V / EXPEED 6 и GPL-исходники с кодеком/ISP/захватом

### 5.1. Регистровые мануалы — по-прежнему НЕТ в открытом доступе (подтверждено этой серией)

- Поиск «"Milbeaut" "hardware manual" SC2000 OR M10V OR MB86S22 register specification pdf»
  (2026-12-04): регистровых документов нет; публичны только брифы. «SC2006A LSI Specification» снова не нашлось (совпадает с итогом док. 47 §4.1 — документ не входит
  в репозиторий — и серии от 24.11:
  единственное упоминание — список литературы в `Documentation/driver-api/clk-m10v.rst` ядра GP2,
  у нас в `sources\hypoxic_GP2-linux-4.19.124`). [DOC]
- Бриф SC2000 (https://socionextus.com/wp-content/uploads/2017/07/SC2000__SNA-Info_high-res-.pdf,
  из поисковой выдачи, сам не скачивал — **у нас уже есть** в a6-docs, док. 47 §4.3).
  Разбор gethypoxic «Socionext GP1 Research, SC2000a, M10v»
  (https://gethypoxic.com/blogs/technical/socionext-gp1-sc2000a-study — из выдачи; текст уже
  сохранён у нас в [`a1-github\web\hypoxic_gp1_sc2000a_study.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a1-github/web/hypoxic_gp1_sc2000a_study.md)); свежий его фрагмент из
  teardown HERO6 (откр. 2026-12-04: https://gethypoxic.com/blogs/technical/gopro-hero6-teardown-preliminary):
  «GP1 is very close to a Socionext Milbeaut SC2000A EVB w/ RTOS» — независимое подтверждение
  родства GP1↔EVB и наличия Cortex-M0-сопроцессора. [DOC]
- «SC2000A datasheet» сверх брифа не существует. «Milbeaut M-10V hardware manual» — не индексируется.
  Вывод прежних серий (заменять мануал GPL-исходниками) остаётся в силе. [DOC]

### 5.2. Ricoh OSS-портал — ПОЛНЫЙ список архивов (это главный «даташит без NDA» по M-10V)

Страница https://www.ricoh-imaging.co.jp/english/products/oss/ (откр. 2026-12-04, полный список
получен; база www.ricoh-imaging.co.jp). Ключевые архивы (у нас уже скачаны только два,
`GRIV_121` и `GRIII_221`, в `sources\ricoh-imaging_oss\_tarballs\`): [DOC]

| Продукт | Версии | Прямая ссылка (путь) |
|---|---|---|
| **PENTAX K-3 III Monochrome** | 1.00, 2.00–2.20 | `/japan/products/oss/k-3-3-mono/K3mkIIIMC_220.tar.gz` (2.20), `…/K3mkIIIMC_213.tar.gz` и т.д. |
| **PENTAX K-3 III** | 1.00–2.20 (23 версии) | `/japan/products/oss/k-3-3/K3mkIII_220.tar.gz` (2.20) и т.д. |
| **GR IV / GR IV HDF** | 1.01–1.21 | `/resources/japan/products/oss/gr-4/GRIV_121.tar.gz` и т.д. |
| **GR IV Monochrome** | 1.00–1.11 | `/resources/japan/products/oss/gr-4/GRIVMC_111.tar.gz` и т.д. |
| GR III / HDF | 1.00–2.21 | `/resources/japan/products/oss/gr-3/GRIII_221.tar.gz` и т.д. |
| GR IIIx / HDF | 1.00–1.71 | `/resources/japan/products/oss/gr-3x/GRIIIx_171.tar.gz` и т.д. |
| G900SE / II | 1.00–1.06 | `/japan/products/oss/g900se/G900SE_106.tar.gz` и т.д. |

- **Важная поправка к серии от 24.11:** у под-исследования A1 404-ились `GRIIIx_141` и `K3mkIII_220` — потому
  что они лежат под `/japan/products/oss/…`, а не под `/resources/…` (там только «свежие» GR IV и
  GR III). Теперь пути известны точно: K-3 III и K-3 III Mono и G900SE — под `/japan/`.
- Что внутри архивов (по уже скачанным GR IV/GR III): ядро Linux 5.15.182 / кастомное 1.21.2,
  stubby-загрузчик с конфигами `config-sc2000-{rtos,rtos-2core,linux}.h`, busybox, systemd.
  **K-3 III Mono — единственный архив, где Milbeaut-плата Mono-модификации; по составу должен
  совпадать с K-3 III 2.20** (тот же SoC SC2000A). [DOC; серия от 24.11 + этот список]

### 5.3. Mainline-пути Milbeaut-драйверов (проверены raw-ссылками, откр. 2026-12-04)

База torvalds/linux (зеркало GitHub); все файлы GPL-2.0, Socionext 2018: [CODE]

| Драйвер | Проверенная прямая ссылка | Что даёт для Z50 |
|---|---|---|
| UART USIO | https://raw.githubusercontent.com/torvalds/linux/master/drivers/tty/serial/milbeaut_usio.c | UART «ttyUSI» — наш консольный путь (совпадает с «verified Socionext UART source» K-3 III) |
| Клок-контроллер | https://raw.githubusercontent.com/torvalds/linux/master/drivers/clk/clk-milbeaut.c | карта клоков M10V (примечание: файл плоский в drivers/clk, НЕ в подкаталоге) |
| HDMA | https://raw.githubusercontent.com/torvalds/linux/master/drivers/dma/milbeaut-hdmac.c | slave-DMA движок M10V — образец DMA-регистров |
| XDMA | https://raw.githubusercontent.com/torvalds/linux/master/drivers/dma/milbeaut-xdmac.c | второй DMA-движок |
| Таймер | https://raw.githubusercontent.com/torvalds/linux/master/drivers/clocksource/timer-milbeaut.c | системный таймер (socionext,milbeaut-timer) |
| SDHCI | https://raw.githubusercontent.com/torvalds/linux/master/drivers/mmc/host/sdhci-milbeaut.c | контроллер карты |
| DT EVB | https://raw.githubusercontent.com/torvalds/linux/master/arch/arm/boot/dts/socionext/milbeaut-m10v-evb.dts | плата «socionext,milbeaut-m10v-evb» + «socionext,sc2000a»; **узлов display/panel НЕТ** — подтверждает «дисплей у RTOS» |

- **Кодека/ISP/захвата в mainline нет** — в дереве только clk/timer/serial/dma/mmc (+pinctrl).
  SLVS-EC/MIPI-RX Milbeaut в mainline отсутствуют. [CODE]
- Эти файлы у нас уже есть выборкой (`sources\linux-mainline-milbeaut\` — 10 файлов), т.е.
  скачивать не надо; ссылки даны для точечных сверок с будущими версиями ядра.

### 5.4. Драйверы кодека/ISP/захвата в вендорских деревьях Milbeaut — где искать точечно

- **Кодек (H.264/H.265) ядерного драйвера в публичных Milbeaut-деревьях НЕТ**: кодер принадлежит
  RTOS-миру (GR IV: `camera-controller`, `camera-ipcu-spec` в /etc/revisions — пользоват. демоны;
  ядро не имеет VPU-драйверов). Поэтому «прямых ссылок на файлы драйвера кодека» в GPL-деревьях
  не существует — протокол кодера снимается только с прошивок (наш путь) или берётся готовый
  движок из qemu-bench (п.4.2). [DOC; консистентно с 24.11]
- **Захват/ISP**: ближе всего GR III-ядро (кастомное 1.21.2): `drivers/video/fbdev/mlb_ipcu_fb.c`,
  `drivers/video/fbdev/socionext/{disp8m-fb,disp8m-dpi,fdb,f_hdmi_tx14}.c`, `drivers/sniipcu/*`,
  `drivers/mailbox/{f_ipcu,snrtos_ipcu,ipcu_client}.c` — уже извлечено у нас
  (`sources\ricoh-imaging_oss\GRIII_221\`). MIPI-RX Milbeaut в ядрах GR III/IV нет (сенсором
  владеет RTOS). [DOC; серия от 24.11; состав подтверждён ранее под-исследованием A1]
- **GoPro HERO6/7 (GP1) GPL-ядро**: официальная страница OSS — community.gopro.com/s/article/
  Open-Source-Software — JS-оболочка, не рендерится (откр. 2026-12-04); https://gopro.com/en/us/legal/opensource
  — 403 (откр. 2026-12-04); прямых ссылок на ядро GP1 в сети не найдено (поиск 2026-12-04),
  teardown hypoxic ссылок на GPL тоже не даёт (откр. 2026-12-04). Совпадает с прежним выводом A1:
  «отдельных репо с ядром GP1 у hypoxic нет». Если GPL-ядро GP1 вообще выкладывалось — только по
  запросу через поддержку GoPro. [DOC]
- **Sony ZV-E10 GPL** — уже у нас (`sony-zve10-gpl-2.02`, ядро 3.0.27 mach-cxd900x0); кодека/ISP
  там нет (все в CP/RTOS), как у Milbeaut-деревьев. [DOC; серия от 03.12]
- **MB9AF1xx** (упомянут в исходном вопросе рядом с M-10V) — это семейство **Fujitsu FM3, Cortex-M3 MCU**
  до 144 МГц, ныне Infineon; к кодеку M-10V отношения не имеет, в нашем контексте ложный след
  (проверка: поиск FM3 MB9AF1xx, 2026-12-04; страница Infineon FM3 —
  https://www.infineon.com/products/microcontroller/32-bit-fm-arm-cortex-microcontroller/fm3-32-bit-arm-cortex-m3
  — из поисковой выдачи, не открывал). [DOC]

### 5.5. Прочее, что подтверждено в этой серии по документам

- Пресс-релиз SC2000 = M10V 8-е поколение (eu.socionext.com/nextnews/…, из поисковой выдачи,
  не открывал; у нас есть аналогичный sn_pr-набор в a6-docs/datasheets). [DOC]
- Design & Reuse страница Milbeaut SC2000 (https://www.design-reuse.com/ip/view/MMV_334/…) —
  маркетинговое описание IP, регистров нет (из поисковой выдачи, не открывал). [DOC]

## 6. Чужой опыт «полноценный эмулятор камеры, который пишет видео»

### 6.1. Arne Baeyens (qemu-expeed) — блог-пост 08.11.2026: записи видео НЕт, но MIPU частично смоделирован

- https://arnebaeyens.com/blog/2026/doom-on-nikon-z6ii (откр. 2026-12-04): «Features currently
  supported include photo live view, menu navigation, image playback, still image capture, auto
  exposure»; «I've also emulated part of Nikon's 'MIPU' … so live view passes through the emulated
  RAW development pipeline rather than just a JPEG pasted into the display scanout memory». **Про
  запись видео и H.264-кодер в посте ни слова** (кодер expeed6_h264.c у него в коде есть — он
  обслуживает, судя по всему, живой вид; «writing the movie file» не заявлено). Дата поста —
  08.11.2026; репо https://github.com/abaeyens/qemu-expeed; «over 16k lines of QEMU C code» (LLM-
  assisted); периферия «resembles GoPro GP1/GP2 SoCs»; DOOM грузится как задача T-Kernel.
  Репо уже у нас (`abaeyens_qemu-expeed`, обновлён 12.01 по серии от 03.12) — блог добавляет только
  статусы и подтверждение «GP1-подобности». [DOC]

### 6.2. WonderLantern — единственная сцена, где в эмуляторе реально пишется видео (EXPEED 7)

- **z63-qemu** README (https://raw.githubusercontent.com/WonderLantern/z63-qemu/main/README.md,
  откр. 2026-12-04): «the capture models and the Wave5 (HEVC/AVC) encoder of WonderLantern's
  zr-qemu are in, but **no recording has completed on this body yet**»; корпусной MCU — модель
  STM32F4 (Cortex-M4); TCG-плагины z63log/z63watch/z63ftrace («firmwares' own log calls to fw.log»);
  дисциплина: «an access that no model claims **stops the VM and prints the PC. It never returns an
  invented value**», всё заявленное помечено `DECLARED`, регресс — smoke.sh. Репо уже у нас.
  [CODE-DOC]
- **z9-qemu** README (https://raw.githubusercontent.com/WonderLantern/z9-qemu/main/README.md, откр.
  2026-12-04): «The shared devices and functional HE codec now have **complete ZR C1.11 two30-second
  Main10/R3D recording evidence**»; оговорка «This is not Z9 VIDEO qualification»; по-китайски:
  «整轮录像失败结果» — полный цикл записи с исходными алгоритмами НЕ прошёл («original codec
  arithmetic… not qualified»); зависимости хоста: `libx265-dev libx264-dev libjpeg-dev`; прямо
  написано: «original ISP/DSP/codec algorithms remain unimplemented». Т.е. запись идёт **через
  хост-кодеки x264/x265 + собственный GPL-«forward encoder»**, не через восстановленный алгоритм
  камеры. Репо уже у нас (обе копии: `WonderLantern_z9-qemu`, `s3lemming_z9-qemu`). [CODE-DOC]
- **zr-qemu** [NOTICE.md](../../NOTICE.md) (https://raw.githubusercontent.com/WonderLantern/zr-qemu/main/NOTICE.md,
  откр. 2026-12-04): «functional forward encoder and C API bridge» — GPL-2.0-or-later; «Public
  x265/x264 encode diagnostic data and are not Nikon/RED implementations»; inverse-путь HE — из
  публичного LibRaw PR826 (LGPL-2.1). NEW для нас: **`docs/recording-qualification221.json`**
  (https://raw.githubusercontent.com/WonderLantern/zr-qemu/main/docs/recording-qualification221.json,
  откр. 2026-12-04) — готовый шаблон квалификации записи: `native_checks` (809/1027),
  `original_inputs_consumed`, sha256 результата/аудита/бинарника (одинаковый в двух прогонах),
  roundtrips меню с per-state SHA-256, счётчики кадров/длительности, byte-equality repeat-check,
  для R3D — `red_images` (6) и `minimum_green_rank_correlation` (~0.957); явные
  `original_algorithms_verified: false`. **Это лучший публичный чек-лист приёмки «эмулятор пишет
  видео» — брать для наших критериев У3** (док. 47 §7.3). [CODE]
- **НОВОЕ репо: `WonderLantern/zf-qemu`** — в sources НЕТ. README (откр. 2026-12-04, raw): машина
  Nikon Zf C3.01 на QEMU 10.2.4, устройства из наработок Z9/Z6III/ZR, CLI-лаунчер + браузерная
  консоль (localhost WebUI, LCD/EVF 3 fps), кнопки/диски, загрузка SD; source-only, синтетические
  кадры, без заявлений о записи. [DOC]
- Поисковая сводка по zr-qemu (2026-12-04) ещё уточняет статусы: zr-qemu NOTICE — «Movie recording
  incomplete» (ограничение-дисклеймер), z63 — перенос Wave5 без завершённой записи, z9/ZR —
  «recording evidence» есть. Сверить с локальным `WonderLantern_zr-qemu` (у нас из серии от 03.12 он шёл как
  «реально пишется 4K HEVC Main10 и 6K R3D») — противоречия нет: запись подтверждена для ZR-конфига
  shared-устройств, НЕ для «физической» квалификации. [DOC]

### 6.3. LuoStickmin (EXPEED 4/5) — валидационные прототипы, записи нет

- Все ключевые репо уже у нас (`LuoStickmin_{D750,D780,D850}-QEMU`,
  `Nikon-Expeed-4-and-5-firmware-tool`, `E4_HQ_VID`, `FAILED_RESEARCHING`). Из сети (поиск
  2026-12-04): D750-QEMU = «QEMU validation prototype (M0), LCD dump, 1080p 64/60 Mbps bitrate
  patcher»; issue #2 (https://github.com/LuoStickmin/Nikon-Expeed-4-and-5-firmware-tool/issues/2,
  из выдачи, не открывал) — валидация D7500 0112 перенесена в D850-QEMU. Про запись видео — ничего.
  [DOC]

### 6.4. RdWing — новых текстов не найдено

Поиск по WriteUp-статьям RdWing новых материалов не дал (репо известны, модели Wave5/дисплей уже
разобраны в сериях от 24.11/03.12: у RdWing модель Wave5-совместимого VPU на `0x16010000` с
x265/x264 на хосте и файлом, который пишет сама прошивка — док. 47 §7.4). [DOC; прежние серии]

### 6.5. Синтез п.6

Полный «эмулятор камеры → видеофайл» в открытом доступе существует только у WonderLantern (ZR/Z9,
EXPEED 7) и устроен так же, как наш план У3: модель кодера принимает команды прошивки, кадры
берёт из RAM гостя, кодирует **на хосте (x264/x265 + собственный GPL forward-encoder)**, кладёт
битстрим и поднимает IRQ; файл пишет сама прошивка на виртуальную карту. Никто (ни abaeyens, ни
LuoStickmin, ни Canon/ML, ни Sony-проекты) до собственного файла фильма на EXPEED 6 не дошёл.
Отсюда: наш У3 — не «отставание», это передний край; недостающее — только протокол кодера Z50,
которого нет нигде в сети, и движок кодирования, который теперь есть у qemu-bench.

---

## Итог: скачать в первую очередь (ранжировано)

Сверено со списком `<workspace>\mv10\sources\` (247 папок, один `ls` от 2026-12-04): ни одного из
перечисленного ниже в sources нет. Ничего не скачивалось в sources — только рекомендации.

| № | Что скачать (репо/файл/архив) | Куда | Почему (обоснование) | Оценка объёма |
|---|---|---|---|---|
| **1** | **OpenIPC/qemu-bench** — https://github.com/OpenIPC/qemu-bench (ветка master) | `sources\OpenIPC_qemu-bench` | **Главный донор для У3 (модель кодера)**: `qemu\hw\misc\hisi-vedu.c` — проверенный по коду образец «MMIO-регистры + DDR-образ регистров + DMA из RAM гостя + кольцо пакетов с WP/RP + таймер/IRQ + дампы битстрима»; `hantro-h264.c` + `hantro-h264-tables.h` + `hantro-h264-inter.c.inc` — **настоящий H.264 CABAC/CAVLC-энкодер с межкадровым кодированием** (GPL-2.0+), `hevc-enc.c` — H.265; плюс модели тракта захвата (`hisi-vi/viu/mipi-rx/scene`, `gm-vcap/cap020/isp/3dnr/scaler`, `axera-vin/ivps`, `amb-dsp`, `ak-isp`, `fh-isp/csi`) — образцы для нашего сенсора/ISP/ресайзера; 147 машин, boots unmodified firmware; QEMU 10.2.0. Совпадения адресов с Z50 нет (HiSilicon/Novatek ≠ Milbeaut) — это архитектурный донор движка и дисциплины, протокол всё равно снимать с EG1630 | весь репо мал (hw/include/patches + docs; ~несколько МБ; setup.sh тянет QEMU отдельно — его можно не качать) |
| **2** | **ma1co/qemu** — https://github.com/ma1co/qemu (только `hw/arm/bionz.c` + `hw/{dma,misc,timer}/bionz_*` + `include/hw/...`) и **ma1co/openmemories-ci** — https://github.com/ma1co/openmemories-ci | `sources\ma1co_qemu` (можно sparse: только bionz-файлы), `sources\ma1co_openmemories-ci` | **Лучший шаблон «регистры + гость-RAM + хост-кодек + IRQ»** (`bionz_jpeg.c`: сборка заголовка 0xa9 из гостевых q-таблиц, libjpeg-декод на хосте, IRQ per-channel); 5 машин Sony (CXD4108/4115/4132/**90014/90045**), парсер NAND "EXBL"; CI-репо покажет, какие тесты гоняют прошивку; 26★/30★. Milbeaut-несовместимо, но для сопоставления с под-исследованием E3 по Sony — база | fork QEMU 5.x огромен целиком — качать ТОЛЬКО sparse-выборку bionz-файлов (десятки КБ) + CI-репо (мал) |
| **3** | **chocotan/a7c2-qemu** — https://github.com/chocotan/a7c2-qemu | `sources\chocotan_a7c2-qemu` | Самый свежий «эмулятор камеры» класс Sony (активен 11.2026): контракт виртуальной карты `rm-file-device.c` («55 aa», BPB=длина/512) — прямой референс нашего критерия «прошивка пишет файл сама»; паттерн AP(QEMU)↔CP(нативно, peer-RAM + notify-IPC); tech-доки 01–12 + progress-журналы с честными статусами; MIT, 12★ | средний (source/patches + python; без прошивок) |
| **4** | **chocotan/zve10-qemu** — https://github.com/chocotan/zve10-qemu | `sources\chocotan_zve10-qemu` | Машина CXD90045 (ближайшее поколение Sony к нашему ARMv7): 640×480 кадры от родного AP, EventManager-ввод; [`docs/setup.md`](../setup.md) — рецепт распаковки ZV-E10 2.03; MIT. Сравнить с локальным `cokeenet_zve10-qemu` (другой проект на ту же камеру) | малый |
| **5** | **Ricoh OSS: K-3 III и K-3 III Monochrome** — https://www.ricoh-imaging.co.jp/japan/products/oss/k-3-3/K3mkIII_220.tar.gz и https://www.ricoh-imaging.co.jp/japan/products/oss/k-3-3-mono/K3mkIIIMC_220.tar.gz | `sources\ricoh-imaging_oss\_tarballs\` (рядом с уже скачанными GRIV_121/GRIII_221) | В исходном вопросе прямо назван K-3 III Mono; это третий/четвёртый независимый Milbeaut SC2000A-пример (после GR IV и GR III): ядро + stubby; пополнит сверку «что общего в SC2000A-деревьях» (и проверку, что у Mono в ядре то же отсутствие кодека). Поправка путей: K-3 III/Mono/G900SE под `/japan/products/oss/…`, GR — под `/resources/…` | большие (~200+ МБ каждый) — качать только 2.20, не все версии |
| **6** | **nolan2628/ZVE10-Astra-Public** — https://github.com/nolan2628/ZVE10-Astra-Public | `sources\nolan2628_ZVE10-Astra-Public` | Софт-растеризатор 640×480 Morton Z-order RGBA4444, браузерный пульт, Zig-shim toolchain (SONAME-переписывание, 557 символов) — методы для нашего «рисуем на хосте + грузим в гостя»; 198★, GPLv3 | средний |
| **7** | **WonderLantern/zf-qemu** — https://github.com/WonderLantern/zf-qemu | `sources\WonderLantern_zf-qemu` | Новая машина (Zf C3.01, EXPEED 7) с браузерной консолью; устройства из Z9/Z6III/ZR-наработок — сверка с нашими z63/zr-копиями и дополнительный источник ролей устройств | средний |
| 8 (опц.) | `rust-vmm/vhost-device` → `staging/vhost-device-video` — https://github.com/rust-vmm/vhost-device | справочно | Если когда-нибудь пойдём по пути virtio-video — референс V4L2-m2m бэкенда; иначе не нужно | малый |
| 9 (опц.) | HeptaPod `magic-lantern` ветка `qemu` (Mercurial, не git!) — https://foss.heptapod.net/magic-lantern/magic-lantern/-/tree/branch/qemu/contrib/qemu | справочно | Самая большая база «моделей периферии камеры» (EDMAC с геометрией, MPU, файловый I/O) — но кодека там нет; тяжёлое Mercurial-дерево; брать точечно при нужде в EDMAC-приёмах | большое |

Не качать (проверено): GoPro GPL-ядро GP1 (не выложено — только через поддержку GoPro), `gopro.com/legal/opensource`
(403),/community-страница GoPro (JS-оболочка), upstream-«hw/arm/milbeaut» (не существует), зеркала ML на GitHub
(qemu-части нет), `magiclantern_simplified` (без contrib/qemu), virtio-media (crosvm-only, для нас мимо).

## Честный ответ: существует ли где-либо в открытом доступе полная модель тракта «сенсор → ISP → кодер → MOV» для Milbeaut/EXPEED

**Нет — не существует.** По всем шести направлениям (п.1–6):

1. Официальной модели Milbeaut в QEMU нет и никогда не было (проверено по API/истории qemu-репо и
   по qemu-devel); фирменный симулятор Socionext не публичен; UniPhier-машин тоже нет.
2. У Sony модели видеотракта нет: ma1co — JPEG-декод на хосте без записи; chocotan/a7c2 — запись
   заявлена в README, но их же самый свежий tech-док фиксирует «capture_verified=false, ни одного
   MP4/JPG не получено»; zve10-эмуляторы — только меню/кадры.
3. Ни у одной камеры (Canon JPCORE прямо назван неэмулируемым; Fuji/GoPro/Ricoh/Hasselblad/Olympus/
   Sigma/Leica/Ambarella) эмулятора с записью видео нет, кроме...
4. ...WonderLantern zr/z9 (EXPEED 7, НЕ наш чип): запись работает через хост-кодеки (x264/x265) +
   их собственный GPL forward-encoder, с честной оговоркой «original codec arithmetic not
   implemented». Это подтверждает наш план У3 и даёт шаблон приёмки, но не Milbeaut-протокол.
5. Регистровых документов Milbeaut-кодера/ISP/захвата (SC2000A LSI Specification и т.п.) в открытом
   доступе по-прежнему нет (подтверждено повторным поиском); «даташит без NDA» — только GPL-деревья
   Ricoh (уже скачаны, кодека в ядрах нет — кодер в RTOS).
6. Протокол кодера H.264 EXPEED 6 (адреса 0x2407xxxx Z50) нигде публично не описан: у abaeyens —
   модель того же блока, но сверка с Z50 не проводилась (док. 47 §7.4), у остальных кодера нет
   вовсе.

**Что это значит практически**: недостающие звенья тракта Z50 существуют в
открытом доступе как строительные блоки, но не как готовая модель: (а) движок кодирования — взять
у OpenIPC/qemu-bench (hantro-h264/hevc-enc, GPL-2.0+); (б) каркас «регистры+DMA+кольцо+IRQ» —
тот же qemu-bench (hisi-vedu.c) + наш локальный abaeyens `expeed6_h264.c`; (в) шаблон приёмки —
`recording-qualification221.json` у zr-qemu (уже скачан); (г) недостающее и невосполнимое из сети —
точные адреса/регистры/протокол кодера и захватного тракта Z50: их нет ни в одном публичном
источнике, они снимаются только с прошивки EG1630 (что у нас и начато: стенд encoder_geometry_lab,
89 записей).

## Первоисточники

- `<workspace>` — рабочее пространство исследований [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.ru.md) (в репозиторий не входит); `<tmp>` — временный каталог рабочей станции `C:\tmp`.
