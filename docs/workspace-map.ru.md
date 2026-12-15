# Карта рабочего пространства `Z:\proshivka`

[English version](workspace-map.md)

← [Оглавление](../README.ru.md)

Этот репозиторий — витрина части большого рабочего пространства. Карта помогает
найти оригиналы и понять, что куда не вошло. Z: — сетевой диск: рекурсивные
`find`/`grep`/`du` по нему запрещены (зависает), только поштучные `ls`.

## Эмулятор (источник этого репозитория)

| Путь | Содержимое |
|---|---|
| [`emulator/`](archive/emulator/) | корень набора: [AGENTS.md](../AGENTS.md) (политика), MANIFEST.json, ТЗ и статусы S158–S167, docs/, tools/, reports/, hardware-evidence/, firmware*, upstream/, output/ |
| [`emulator/emulator/`](../workspace-2026-12-16/emulator/) | рабочий каталог: `prepare_z50.py` (генератор), `qemu/nikon-z50-*` (сгенерированный оверлей), 264 файла обвязки/проб/тестов, `.build/` (сборка), `.local/` (карты, сессии) |
| `emulator/emulator/.build/build/qemu-system-arm.exe` | собранный QEMU (в репозиторий не входит) |
| [`emulator/reports/`](../workspace-2026-12-16/reports/) | 426 отчётов прогонов (boot-health, tests, probe); образцы отобраны в [reports/](../reports) |
| [`isledovania/2026-11-24-socionext-lcd/a2-emulator/src/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a2-emulator/src) | [`emu_watch.py`](../tools/emu_watch.py) (рабочий драйвер), `encmodel.h/encmodel_test.c` (модель кодера), `mkscene.py`, `mp4build.py` |
| [`isledovania/2026-11-24-socionext-lcd/main/emu-video/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/main/emu-video) | [`emurec.py`](../tools/emurec.py) (рекордер PPM→MP4), тесты |
| [`isledovania/2026-12-04-emu-sources/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-emu-sources) | отчёты E1–E4 аудита источников (скопированы в [docs/sources-audit/](sources-audit)) |
| [`isledovania/2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-EMULATOR-SOURCES-ITOGI-RU.md) | итоговый отчёт аудита (скопирован) |

## Соседние темы (отдельные репозитории серии)

| Тема | Где в пространстве | Репозиторий |
|---|---|---|
| Open gate 3840×2560 | [`isledovania/2026-12-03-round2-lut-opengate/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-03-round2-lut-opengate), [`mv10/docs/`](https://github.com/n510z/z50-firmware-re/tree/main/mv10-workspace/docs) | [z50-open-gate](https://github.com/n510z/z50-open-gate/blob/main/README.ru.md) |
| Ядро Linux / qemu-ВМ ядра | [`линукс/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/linux-r1-r102) (в т.ч. `run-qemu.ps1`) | [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.ru.md) |
| SAPP / приложения из карты | — | [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.ru.md), [z50-apps-menu](https://github.com/n510z/z50-apps-menu/blob/main/README.ru.md) |
| Реверс прошивки | [`firewere/`](https://github.com/n510z/z50-firmware-reconstruction/blob/main/README.ru.md) (декомпиляция; grep запрещён — только через `firmware/INDEX.csv`), [`mv10/sources/`](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/docs/sources-mirror-index.ru.md) | [z50-firmware-re](https://github.com/n510z/z50-firmware-re/blob/main/README.ru.md) |
| Ghidra: зависимости и методика поиска | — | [z50-ghidra](https://github.com/n510z/z50-firmware-re/blob/main/z50-ghidra/README.ru.md) |
| H.264 кодек | [`isledovania/`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/README.ru.md) + `mv10/sources/abaeyens_qemu-expeed` | [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.ru.md) |
| CPU/производительность | [`isledovania/2026-12-04-cpu-fpu-clock/`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock) | [z50-cpu-perf](https://github.com/n510z/z50-cpu-perf/blob/main/README.ru.md) |
| Обзор всех направлений | — | [nikon-research-landscape](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/README.ru.md) |

[`линукс/run-qemu.ps1`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/run-qemu.ps1) — запуск qemu-ВМ ядра; имя исполняемого то же
(`qemu-system-arm.exe`) — см. правило различения в [usage.ru.md](usage.ru.md), §«Перед запуском».

## Копии эмулятора в пространстве (не дублируем)

| Путь | Вердикт |
|---|---|
| `from-c-desktop/emulator/` | **устаревший частичный снапшот** (файлы 07–08.11, до S159: в `qemu/` и [`models/`](../workspace-2026-12-16/emulator/models/) нет `nikon-z50-orientation.h`, 14 файлов против 264). Не копировался; уникальных файлов нет |
| `git/src/emulator/` | более старый снапшот (05–17.11); единственное отличие — каталог `qemu-models/hw/` (старая раскладка сгенерированных моделей). Не копировался |

Рабочим считается [`emulator/emulator/`](../workspace-2026-12-16/emulator/) — оттуда все пути рецептов.

## Что не вошло и почему (сводно)

| Исключено | Причина |
|---|---|
| [`emulator/upstream/`](upstream-repos.ru.md) | сторонние клоны; перечень и способ получения — [upstream-repos.ru.md](upstream-repos.ru.md) |
| `emulator/emulator/.build/`, `.local/`, `dist/`, `.tmp/`, `backups/` | сборка, сессии, комплекты, резервные копии |
| `emulator/firmware/`, `firmware-builds/`, `output/` (бинарники) | прошивки Nikon и EG-сборки — никогда не публикуются ([firmware-and-builds.ru.md](firmware-and-builds.ru.md)) |
| NOR-разделы `.bin` | данные с железа камеры; манифест с хешами опубликован |
| `emulator/docs/research|reports|tkernel-library|source-extracts|server-research|firmware-atlas|external/` | глубокие деревья истории (119 файлов) — остались в рабочем пространстве, перечень в [docs/archive/docs/INDEX.ru.md](archive/docs/INDEX.ru.md) |
