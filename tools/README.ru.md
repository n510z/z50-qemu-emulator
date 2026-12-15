# tools/ — справочные копии скриптов

[English version](README.md)

← [Корень](../README.ru.md)

Это **копии** рабочих скриптов для чтения и переноса, не самодостаточный
пакет. Запуск: `python -I -B -X utf8`. Назначение папки — показать ровно те
скрипты, которыми получены отчёты [reports/](../reports/README.ru.md) и
оверлей [patches/qemu-overlay/](../patches/README.ru.md).

## Драйверы запуска

| Скрипт | Откуда (рабочий набор) | Назначение |
|---|---|---|
| [`boot_health.py`](boot_health.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | автономная проверка загрузки: контрольная точка `0x10035708`, сэмплы каждые N секунд, честные milestones, хеши прошивки/QEMU в отчёте |
| [`boot_z50.py`](boot_z50.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | запуск QEMU с профилем камеры (IMAGES, sd_arguments, make_output); зависимости: session_z50, run_evidence, z50_addresses |
| [`session_z50.py`](session_z50.py), [`z50_input.py`](z50_input.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | обвязка сессии (окно QEMU, аудит, копия карты) и штатный ввод MCU (клавиши, power_state, lcd) |
| [`bootlog_qemu.py`](bootlog_qemu.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | разбор лога QEMU |
| [`emu_watch.py`](emu_watch.py) | [`isledovania/2026-11-24-socionext-lcd/a2-emulator/src/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a2-emulator/src) | рабочий драйвер последней серии исследований (ноябрь–декабрь 2026): lens-ack + NOR + парный TG + карта `snapshot=on`, кадры ЖК в PPM, клавиша по расписанию, рекордер |
| [`emurec.py`](emurec.py) | [`isledovania/2026-11-24-socionext-lcd/main/emu-video/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/main/emu-video) | рекордер PPM→MP4 (`--watch gui-latest.ppm`, сегменты, `--idle`); не убивать — потеряется moov |
| [`create_sd.py`](create_sd.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | карта 512 МиБ MBR/FAT32 (существующий файл не перезаписывает) |
| [`fetch_packages.py`](fetch_packages.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | скачивание QEMU 10.2.4 / зависимостей с проверкой хешей |

## Сборка QEMU и EG

| Скрипт | Откуда (рабочий набор) | Назначение |
|---|---|---|
| [`prepare_z50.py`](prepare_z50.py) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | **генератор модели Z50**: из upstream z30 выдаёт оверлей [patches/qemu-overlay/](../patches/qemu-overlay); все правки модели — только здесь |
| [`build-windows.sh`](build-windows.sh) | [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | configure + ninja → `qemu-system-arm.exe` ([docs/build.ru.md](../docs/build.ru.md)) |
| [`build_safe.py`](build_safe.py) | [`emulator/tools/`](../workspace-2026-12-16/tools/) | «безопасная лестница» EG-сборок S0–S14 (только табличные данные, по шагам; проверка CRC и обратимости; камера-проверенные S5/S11/S13) |
| [`build_z50.py`](build_z50.py), [`build_video_v2.py`](build_video_v2.py), [`build_video_v7.py`](build_video_v7.py) | [`emulator/tools/`](../workspace-2026-12-16/tools/) | зависимости [`build_safe.py`](build_safe.py): база EG, таблицы видеорежимов, правила/гейты |

## Зависимости

- **Workspace-only dependency (not included)**: python-библиотеки upstream-модели
  z30 `display_session`, `rsp`; модули обвязки `run_evidence`, `z50_addresses`,
  `session_z50` в рабочем дереве (копия `session_z50.py` здесь есть, но
  рассчитана на соседей по дереву). Без них скрипты на импортах не стартуют.
- `emu_watch.py` по умолчанию указывает на рабочие пути набора
  (`--emulator-dir`, `--firmware`) — переопределяются аргументами; каталог
  сессии по умолчанию берётся из `%LOCALAPPDATA%`.
- `bootlog_qemu.py` содержит зашитый `sys.path.insert(0, …)` на папку
  USB-приложений в рабочем пространстве (точный путь — в «Первоисточниках») —
  поведение не менялось; вне рабочего набора скрипт не запустится без правки.
- Нужны, но не входят в репозиторий: декодированная прошивка EG
  (`<EG1630WO.BIN>`), образ карты (`<sd-lab.img>`), собранный
  `qemu-system-arm.exe` — см. [docs/setup.ru.md](../docs/setup.ru.md).

Правило безопасности прошивок: любую сборку для камеры сначала прогонять через
`photo_safety_probe.py` (в рабочем наборе); установка на камеру — отдельное
решение владельца камеры (см. [../SAFETY.ru.md](../SAFETY.ru.md)).

## Лаборатории и тесты серии исследований: [lab/](lab/README.ru.md)

290 файлов — лаборатории, пробы и приёмочные тесты серии S13…S167 (группы
`test_*`, `lv_stepNN_*`, `*_probe.py`, `*_lab.py` …) и подпапка
[emulator-tools/s164-exmcu/](lab/emulator-tools/s164-exmcu/README.ru.md)
(мост и пробы со-симуляции EX MCU STM32F407, S164–S165). Подробности,
группировки и счётчики — в [lab/README.ru.md](lab/README.ru.md). Из этой
папки «проверка перед прошивкой» `photo_safety_probe.py` теперь тоже есть в
репозитории.

## Цепочка загрузки S157–S160: [s157-boot-chain/](s157-boot-chain/README.ru.md)

75 файлов — QEMU-пробы с точками останова (стартовое окно, кадры MCU, NVRAM,
события питания, канал объектива), идемпотентные патч-сборщики S157,
камерные читатели `cam_*.py` (USB FEE0/FEE2) и статические помощники `z*`.
Подробности — в [s157-boot-chain/README.ru.md](s157-boot-chain/README.ru.md).

## Чего здесь нет

Сами каталоги `.build/` и upstream-библиотеки не копировались: пробы и тесты
[lab/](lab/README.ru.md) составляют с ними единое дерево, и вне рабочего
дерева часть скриптов не стартует (см. «Workspace-only dependency» в README
папок). Ключевые имена — в [docs/usage.ru.md](../docs/usage.ru.md) и
[docs/capabilities-limits.ru.md](../docs/capabilities-limits.ru.md).

## Происхождение

Копии сняты с рабочего набора эмулятора (ноябрь — декабрь 2026); одинаковые
файлы считаются синхронными на дату последнего отчёта S167 (2026-11-23), если
в отчётах не указано иное. Лицензии скриптов — в заголовках файлов (часть —
GPL-2.0-or-later, шесть сборщиков — GPL-3.0-or-later; заголовки сохранены).

## Первоисточники

- workspace: [`emulator/emulator`](../workspace-2026-12-16/emulator/) — оригиналы драйверов запуска и генератора.
- workspace: [`emulator/tools`](../workspace-2026-12-16/tools/) — оригиналы сборщиков EG.
- workspace: [`isledovania/2026-11-24-socionext-lcd`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/README.ru.md) — оригиналы `emu_watch.py` и `emurec.py`.
- workspace: [`mv10/apps/usb`](https://github.com/n510z/z50-firmware-re/tree/main/mv10-workspace/apps/usb) — папка, зашитая в `bootlog_qemu.py` (`sys.path.insert`).
- workspace: [`emulator/emulator`](../workspace-2026-12-16/emulator/) — оригиналы лабораторий, проб и тестов [lab/](lab/README.ru.md) и [s157-boot-chain/](s157-boot-chain/README.ru.md) (2026-11-05…2026-11-23).
- workspace: [`emulator/emulator/tools/s164-exmcu`](../workspace-2026-12-16/emulator/tools/s164-exmcu/) — оригинал подпапки со-симуляции S164–S165 (2026-11-20).
