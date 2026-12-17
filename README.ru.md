# z50-qemu-emulator — эмулятор Nikon Z50 на QEMU (EXPEED 6)

[English version](README.md)

<!-- quick-start -->
**RU**  Здесь собрана модель Nikon Z50 для QEMU. На ПК можно заново сгенерировать исходники устройств и проверить, как модель обрабатывает кадры, масштабирование и передачу данных.

**EN**  This QEMU project models the Nikon Z50. You can regenerate the device sources on a PC and test frame handling, scaling and data transfers.

## Проверка на ПК · Check on your PC

| Русский | English |
|---|---|
| Python 3.12 и GCC для ПК в PATH. В Windows подойдёт MSYS2 MinGW64. Скрипт скачает пять исходных файлов и лицензию [Z30](https://github.com/WonderLantern/z30-qemu/tree/e365ac4ed21359c6f9fa4203efd41549cc0c0925) и проверит их SHA-256. | Use Python 3.12 and host GCC on PATH. On Windows use MSYS2 MinGW64. The script downloads five pinned [Z30](https://github.com/WonderLantern/z30-qemu/tree/e365ac4ed21359c6f9fa4203efd41549cc0c0925) sources and their license, then verifies SHA-256. |
| [UNI] `OVERLAY-PASS 20 files` и `Z50-MODELS-PASS`. Проверяются 13 тестов. Ещё один требует исторических EG и явно пропускается. | [UNI] Expect `OVERLAY-PASS 20 files` and `Z50-MODELS-PASS`. The suite runs 13 tests and explicitly skips one requiring historical EG images. |

**Code → Download ZIP** · Распакуйте проект и откройте PowerShell в папке с [reproduce.py](reproduce.py). / Extract the project and open PowerShell in the folder containing [reproduce.py](reproduce.py).

```powershell
py -3.12 -m pip install unicorn==2.1.4
py -3.12 -B reproduce.py
```

**RU**  **Полная загрузка.** Для окна камеры нужны отдельно собранный QEMU, исходники Z30, свой EG и калибровка `nor-13e80000.bin`. [Проверка входных файлов](workspace-2026-12-16/check_live_inputs.py) и [инструкция](GUIDE.ru.md).

**EN**  **Full boot.** The camera window requires a QEMU build, Z30 sources, your own EG and `nor-13e80000.bin` calibration data. See [input check](workspace-2026-12-16/check_live_inputs.py) and [instructions](GUIDE.md).

**RU** · [Подготовка](GUIDE.ru.md) · [Сборка](docs/build.ru.md) · [Работа с эмулятором](docs/usage.ru.md) · [Образы](docs/firmware-and-builds.ru.md)

**EN** · [Setup](GUIDE.md) · [Build](docs/build.md) · [Usage](docs/usage.md) · [Images](docs/firmware-and-builds.md)

[Опыты по теме / Related tests (reports in Russian)](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources/README.ru.md) · [Все 12 серий / All 12 series](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/README.ru.md)

<!-- /quick-start -->

> **[Поддержать проект](https://donatr.ee/zondst/)** · Разработка заняла почти два месяца. Ваша поддержка поможет продолжить исследования Nikon Z50, тестировать новые функции на камере и выпускать обновления.

QEMU-эмулятор, который загружает **настоящую прошивку** Nikon Z50 C2.60
(EXPEED 6 / Socionext Milbeaut M-10V) и позволяет проверять логику сборок и
выживаемость при загрузке без камеры. База модели устройства —
[WonderLantern/z30-qemu](https://github.com/WonderLantern/z30-qemu); оверлей Z50
генерируется `prepare_z50.py`. См. [запуск сборки 15.12](GUIDE.ru.md).

[QEMU] В [S169](workspace-2026-12-16/S169-STATUS-RU.md) прошивка открывала MENU и записывала MOV на виртуальную SD по вызову API записи. Этот опыт не проверял нажатие REC. В [S170](workspace-2026-12-16/S170-STATUS-RU.md) i-меню открыли после диагностического сброса флага.

В [S239](workspace-2026-12-16/reports/s239-evidence/wv-og30-long/verified.json) проверка файла прошла для 372 кадров H.264, 3216×2160, 30000/1001 кадра/с. Это частота потока в файле. Сенсор, кодер и тайминги моделируются. Качество картинки и скорость на железе требуют отдельных испытаний.

> **Безопасность.** Материалы связаны с реальной камерой: правила обращения с
> камерой, прошивками, картами памяти и NOR-данными — в
> [SAFETY.ru.md](SAFETY.ru.md) ([English](SAFETY.md)).

## Архив S167 от 23.11.2026 и ранние загрузочные тесты

**До 100 % эмулятор не доведён** (итог серии от 2026-11-23:
[S167-STATUS.ru.md](docs/archive/project/S167-STATUS.ru.md); хроника
исследований S1–S167 — [docs/history.ru.md](docs/history.ru.md)).

| Работает | Не работает |
|---|---|
| Автономная загрузка прошивки до экрана видеорежима (состояние питания **4**, как у камеры) | Запись: REC **отклоняется** прошивкой (маска запрета 0xD0A4, бит 0x4000 — совпадает с камерой) |
| Карта монтируется штатно: прошивка сама создаёт `NIKON001.DSC`, `/DCIM`, `/NIKON/Z_50` | Нет тракта «сенсор → ISP → кодер → MOV»: пикселей сенсора нет (только синтетика), запись не доходит до кодера |
| Проверка логики селектора режимов, конфигурации кодера, «контрактов» памяти | Меню в QEMU **не открываются** (прошивка в состоянии ошибки «Err»); клавиши меню не двигают |
| Выживаемость пропатченных модулей при загрузке (boot-тест EG-сборок) | Кнопки/кастомные вводы не эмулируются как физические; битрейт и пределы настоящего кодера не воспроизводятся |
| Ловушка загрузчика: модули с патченным кодом в `0x103542DC..+0xE8` отклоняются (нужен trust-patch флаг) | Экран в QEMU — это кадры модели scanout (гипотеза), не видеотракт |

Что эмулятор **даёт**: быстрый стенд «загрузится ли сборка» и «какие регистры
пишет прошивка» без цикла «перепрошил → снял → вынул батарею».
Что **не даёт**: доказательств записи, живой картинки, меню.

Экран эмулятора — кадры модели scanout 720×480 (сток C2.60, прогон по рецепту
`boot_health.py` 2026-12-06; сырой кадр этих прогонов зеркален по горизонтали, здесь отражён обратно):

| Состояние ошибки после загрузки | Оверлей живого вида без ошибки |
|---|---|
| ![Экран эмулятора: диалог «Error. Turn camera off and then on again.» и индикатор Err](images/boot-error-dialog.png) | ![Экран эмулятора: оверлей живого вида без диалога ошибки, область живой картинки чёрная](images/boot-sensor-lv-overlay.png) |

Слева — режим M, REC перечёркнут, диалог «Error. Turn camera off and then on again.» и
«Err» внизу: в этом состоянии не открываются меню и отклоняется REC. Справа — тот же сток
с синтетической тестовой таблицей на входе RAW-сенсора (`--sensor-image`):
OSD в стиле живого вида без диалога, но область живой картинки чёрная — изображения с
сенсора модель не даёт (`live_view_verified=false`). Оба кадра — экран, не видеотракт
`[QEMU]`. Другой кадр (прогон S161b) и правила работы с флагом scanout —
в [docs/usage.ru.md](docs/usage.ru.md).

### Легенда статусов

Теги, используемые в документах этого репозитория:

| Тег | Значение |
|---|---|
| `[CAM]` | подтверждено на физической камере (лог-строки, файлы, фото) |
| `[QEMU]` | исполнено настоящим кодом прошивки в QEMU |
| `[UNI]` | исполнено в Unicorn / на хост-стенде с заглушками сервисов |
| `[STATIC]` | выведено из байтов образа / дизассемблирования / декомпиляции — не исполнено |
| `[HYP]` | гипотеза, не проверено |
| `[PLANNED]` | запланировано, не сделано |
| `[CODE]` | прочитано в коде/файлах внешнего репозитория |
| `[DOC]` | написано в описании внешнего источника |
| `[CODE,UNI]` | код внешнего репозитория + исполнение на стенде |
| `[DOC+UNI]` | описание внешнего источника + исполнение на стенде |
| `[STATIC+QEMU]` | статический разбор, проверенный исполнением в связке с QEMU-стендом |
| `[CALC]` | вывод/расчёт из зафиксированных фактов |
| `[USR]` | сказал или увидел пользователь, без журнала |
| `[EMU]` | только модель: Unicorn / QEMU / стенд |
| `[SYNTH]` | синтетические данные, не с камеры |
| `[ARCH]` | повторно измерено по архивным данным (локальный тег отчёта s126) |
| `[DATA]` | данные/фрагменты внешнего репозитория (локальные теги аудита источников, [`docs/sources-audit/`](docs/sources-audit/)) |
| `[CODE-MODS]` | код модов прошивки во внешнем репозитории |
| `[CODE-DOC]`, `[CODE/DOC]`, `[DOC/CODE]` | код и описание внешнего репозитория вместе |
| `[CODE-LISTING]` | листинг кода внешнего репозитория |
| `[UNKNOWN]` | не известно |

## Состав репозитория

| Путь | Что там |
|---|---|
| [docs/setup.ru.md](docs/setup.ru.md) | Что нужно: upstream-исходники, тулчейн, прошивка EG, карта |
| [docs/build.ru.md](docs/build.ru.md) | Рецепт сборки `qemu-system-arm.exe` (генератор + ninja) |
| [docs/usage.ru.md](docs/usage.ru.md) | Рабочий рецепт запуска: [`boot_health.py`](tools/boot_health.py), [`emu_watch.py`](tools/emu_watch.py), карта `snapshot=on` |
| [docs/capabilities-limits.ru.md](docs/capabilities-limits.ru.md) | Границы применимости, ловушка загрузчика, маска запрета записи |
| [docs/sources-audit.ru.md](docs/sources-audit.ru.md) | Аудит внешних источников E1–E4: что взять из каждого форка |
| [docs/upstream-repos.ru.md](docs/upstream-repos.ru.md) | Какие upstream-репозитории существуют и как их получить |
| [docs/firmware-and-builds.ru.md](docs/firmware-and-builds.ru.md) | Прошивки и EG-сборки: почему бинарники не распространяются здесь, sha256 |
| [docs/exmcu-cosim.ru.md](docs/exmcu-cosim.ru.md) | Со-симуляция power MCU (STM32F407): что есть, план, мост QEMU↔MCU, итоги S164/S165 |
| [docs/open-gate-compare.ru.md](docs/open-gate-compare.ru.md) | Камерные пробы open-gate 2026-11-05: переборы сетки/энкодера/фильтров, сравнения превью (результаты камеры, не эмулятора) |
| [docs/workspace-map.ru.md](docs/workspace-map.ru.md) | Карта исходного рабочего пространства (пути оригиналов) |
| [tools/](tools/README.ru.md) | [`boot_health.py`](tools/boot_health.py), [`emu_watch.py`](tools/emu_watch.py), [`build_safe.py`](tools/build_safe.py), генератор [`prepare_z50.py`](tools/prepare_z50.py) и обвязка |
| [tools/lab/](tools/lab/README.ru.md) | Код: лаборатории, пробы и приёмочные тесты серии S13…S167 (290 файлов) + со-симуляция EX MCU S164–S165 |
| [tools/s157-boot-chain/](tools/s157-boot-chain/README.ru.md) | Код: пробы и патч-сборщики цепочки загрузки S157–S160 (75 файлов) |
| [patches/qemu-overlay/](patches/qemu-overlay/) · [описание](patches/README.ru.md) | Оверлей модели Z50 поверх QEMU 10.2.4 (GPL-2.0+, наследие z30-qemu) |
| [reports/](reports/README.ru.md) | Отчёты прогонов S157–S167 (boot-health, пробы, мост MCU) и камерные пробы [reports/open-gate/](reports/open-gate) как образцы доказательств |
| [`images/*.png`](images/) | Снимки экрана эмулятора 720×480: прогон S161b (2026-11-20), диалог ошибки и оверлей живого вида (сток C2.60, 2026-12-06) — показаны выше, в разделе «Состояние» |
| [images/open-gate-compare/](images/open-gate-compare/) · [описание](docs/open-gate-compare.ru.md) | 4 изображения камерных сравнений серии open-gate (встроены с подписями в [docs/open-gate-compare.ru.md](docs/open-gate-compare.ru.md)) |
| [hardware-evidence/](hardware-evidence/README.ru.md) | Снимки RAM камеры (батарея, датчик положения, ответы объектива) — входы моделей |
| [docs/sources-audit/](docs/sources-audit) | Полные отчёты E1–E4 + итоговый аудит (первоисточники) |
| [docs/archive/](docs/archive/README.ru.md) | Историческая документация проекта (RU/EN, как есть); необработанные журналы работы — дословные английские источники с полными русскими переводами |

Папки [`tools/lab/`](tools/lab/) и [`tools/s157-boot-chain/`](tools/s157-boot-chain/) — исторические исследовательские
скрипты (пробы, лаборатории, тесты), записи того, как получен каждый результат
серии; они не сопровождаются, а образы прошивок, которые части скриптов нужны,
в репозиторий не входят — детали в README самих папок.

Корневые файлы: [AGENTS.md](AGENTS.md) — правила проекта и политика честности
(обязателен к прочтению), [SAFETY.ru.md](SAFETY.ru.md) — безопасность,
[docs/history.ru.md](docs/history.ru.md) — хроника исследований S1–S167,
[MANIFEST.json](MANIFEST.json) — манифест артефактов рабочего набора с SHA-256
(это **не** перечень файлов этого репозитория), [NOTICE.md](NOTICE.md) —
лицензионная заметка о наследии z30-qemu, [COPYING](COPYING) — GPL-2.0.
Русские версии корневых файлов: [AGENTS.ru.md](AGENTS.ru.md), [NOTICE.ru.md](NOTICE.ru.md).
Необработанные журналы работы: [docs/archive/raw/README.ru.md](docs/archive/raw/README.ru.md).

## Как это работает

1. `prepare_z50.py` генерирует оверлей модели Z50 из upstream-модели z30 —
   [patches/qemu-overlay/](patches/README.ru.md).
2. `build-windows.sh` собирает `qemu-system-arm.exe` из upstream QEMU 10.2.4 —
   [docs/build.ru.md](docs/build.ru.md).
3. `boot_health.py` / [`emu_watch.py`](tools/emu_watch.py) запускают прошивку EG и пишут отчёт с
   хешами входов и честным исходом — [docs/usage.ru.md](docs/usage.ru.md).

Подготовка окружения (скачивание QEMU, тулчейн, прошивка, карта) —
[docs/setup.ru.md](docs/setup.ru.md).

## Загрузка прошивки в QEMU

[Подготовка сборки и запуск](GUIDE.ru.md). WO/S156 — модифицированный EG. В публичной копии нет WO и калибровочного раздела NOR. Ноябрьские журналы описывают более раннюю версию модели.

Критичные правила:

1. **Один экземпляр QEMU за раз.** [`emu_watch.py`](tools/emu_watch.py) сам отказывает, если QEMU уже
   запущен; параллельные прогоны портят тайминг и исчерпывают RAM.
2. **Каталог сессии — на локальном диске** (`Z50_SESSION_DIR`): на сетевом
   диске кадры перезаписываются каждые 100 мс и падают с `OSError 22`.
3. **`qemu-system-arm.exe` — общее имя** с qemu-ВМ сборки ядра проекта
   (z50-linux). Различайте по командной строке, не убивайте вслепую
   (см. [docs/usage.ru.md](docs/usage.ru.md)).
4. **Прошивки и EG-сборки в этом репозитории не распространяются** —
   опубликованы только имена, статусы и SHA-256
   ([docs/firmware-and-builds.ru.md](docs/firmware-and-builds.ru.md)).

## Связанные репозитории серии

| Репозиторий | Тема |
|---|---|
| [z50-open-gate](https://github.com/n510z/z50-open-gate/blob/main/README.ru.md) | открытый затвор 3840×2560 |
| [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.ru.md) | ядро Linux и qemu-ВМ ядра |
| [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.ru.md) | SAPP / приложения из карты |
| [z50-firmware-re](https://github.com/n510z/z50-firmware-re/blob/main/README.ru.md) | реверс прошивки |
| [z50-ghidra](https://github.com/n510z/z50-firmware-re/blob/main/z50-ghidra/README.ru.md) | Ghidra-проекты и методика поиска |
| [z50-apps-menu](https://github.com/n510z/z50-apps-menu/blob/main/README.ru.md) | меню приложений из карты |
| [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.ru.md) | H.264-кодек |
| [z50-cpu-perf](https://github.com/n510z/z50-cpu-perf/blob/main/README.ru.md) | CPU/производительность |
| [nikon-research-landscape](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/README.ru.md) | обзор всех направлений |
| [z50-firmware-reconstruction](https://github.com/n510z/z50-firmware-reconstruction/blob/main/README.ru.md) | реконструкция модуля EG на читаемом C, карта символов, образ EG-RECON |

## Благодарности

- [WonderLantern/z30-qemu](https://github.com/WonderLantern/z30-qemu) — база
  модели устройства (GPL-2.0-or-later); Z50-оверлей — исследовательская работа,
  сгенерированная `prepare_z50.py`, гипотезы до подтверждения трассами.
- [abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed) — регистровый
  протокол кодера EXPEED 6, с которым сверяется модель.
- [OpenIPC/qemu-bench](https://github.com/OpenIPC/qemu-bench) — референс
  настоящего энкодера (план, шаг 3, не скачан).
- [QEMU](https://www.qemu.org/) 10.2.4 загружается отдельно. [Подготовка исходников и проверка SHA-256](docs/setup.ru.md).

## Лицензия и права

Репозиторий публикуется под свободной лицензией **GNU GPL v2.0 или новее**
(`GPL-2.0-or-later`); текст лицензии — файл [COPYING](COPYING) в корне
репозитория, происхождение и ограничения описаны в [NOTICE.md](NOTICE.md).
Лицензия покрывает собственные материалы: Z50-оверлей модели устройства,
документацию, собственные сценарии сборки и стенды, снимки экрана и кадры.
Модель устройства и оверлей Z50 — производные от z30-qemu под
**GPL-2.0-or-later**. Файлы без собственного SPDX-заголовка покрыты лицензией
репозитория.

- Файлы, у которых есть заголовок лицензии, сохраняют его. `SPDX-License-Identifier:
  GPL-2.0-or-later` несут 113 файлов: все файлы [patches/qemu-overlay/](patches/README.ru.md),
  99 файлов [`tools/lab/`](tools/lab/) и скрипты [tools/](tools/README.ru.md) `boot_health.py`, `boot_z50.py`,
  `prepare_z50.py`, `session_z50.py`, `z50_input.py`; заголовок совпадает с лицензией
  репозитория. Заголовки не добавлялись и не удалялись.

Файлы, несущие другую лицензию, сохраняют её и не переквалифицируются:

| Файлы | Лицензия | Происхождение |
| --- | --- | --- |
| 85 файлов [`tools/lab/`](tools/lab/) и шесть скриптов [`tools/`](tools/) ([`build_safe.py`](tools/build_safe.py), [`build_z50.py`](tools/build_z50.py), [`build_video_v2.py`](tools/build_video_v2.py), [`build_video_v7.py`](tools/build_video_v7.py), [`create_sd.py`](tools/create_sd.py), [`bootlog_qemu.py`](tools/bootlog_qemu.py)) | GPL-3.0-or-later | собственные файлы этого репозитория, заголовки сохранены |

- Сторонние компоненты (upstream QEMU, MSYS2, upstream-модели камер) сохраняют
  свои лицензии — см. [docs/upstream-repos.ru.md](docs/upstream-repos.ru.md),
  раздел «Как получать».
- Данные с камеры и пропатченные EG-сборки остаются в рабочем наборе
  исследователя и в репозиторий не попадают.
- Кадры и иллюстрации исследования опубликованы под лицензией репозитория по решению сопровождающих проекта от 2026-12-06.

При повторном использовании материалов необходимо указывать этот репозиторий,
а также оригинальные репозитории и проекты, перечисленные в разделе «Благодарности».

## Первоисточники

- workspace: [`emulator`](workspace-2026-12-16/) — рабочий набор эмулятора, источник этого репозитория (ноябрь 2026).
- workspace: [`isledovania/2026-11-24-socionext-lcd`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/README.ru.md) — исходники рабочего драйвера экрана и рекордера ([`emu_watch.py`](tools/emu_watch.py), [`emurec.py`](tools/emurec.py)).
- workspace: `Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN` (только локально) — рабочая сборка WO/S156.
- workspace: [`Z:\proshivka\линукс\run-qemu.ps1`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/run-qemu.ps1) — скрипт qemu-ВМ ядра (репозиторий z50-linux).

## Обновление 16.12.2026

Что добавлено после 07.12 и где лежит — [UPDATE-2026-12-16.ru.md](UPDATE-2026-12-16.ru.md). Сводка по всей коллекции — [../GAPS-AUDIT.ru.md](https://github.com/n510z/z50-open-gate/blob/main/collection/GAPS-AUDIT.ru.md).

## Инструкции и каталог документов (16.12.2026)

[GUIDE.ru.md](GUIDE.ru.md) — установка и запуск на Windows; [DOCS-INDEX.ru.md](DOCS-INDEX.ru.md) — все документы по темам.
