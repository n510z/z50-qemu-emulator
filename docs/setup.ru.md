# Подготовка окружения

[English version](setup.md)

← [Оглавление](../README.ru.md)

Эмулятор собирается из четырёх частей: upstream QEMU 10.2.4 + MSYS2-тулчейн +
генератор модели Z50 (`prepare_z50.py`) + прошивка EG. Две первые части в
репозиторий не входят — их скачивают; две последние готовятся в рабочем наборе
исследователя (пути — в «Первоисточниках» в конце документа).

## 1. Upstream QEMU 10.2.4

- Архив исходников QEMU 10.2.4, SHA-256
  `821b545b92f165e57dddccac5077d76d4d436a226595b8813ad59306bbfd0746`
  (контроль из [NOTICE.md](../NOTICE.ru.md)).
- Распакуйте исходники вручную по [инструкции](../GUIDE.ru.md). [fetch_packages.py](../tools/fetch_packages.py) читает список пакетов pacman из `package-urls.txt`. Для загрузки исходников QEMU он не подходит.
- libfdt берётся из зеркала qemu/dtc на точной ревизии
  `b6910bec11614980a21e46fbccc35934b671bd81`, SHA-256
  `e115f987eec23a1ba25150a46ced1675de3716072d3b4905afb3a9cda0f007c7`.

## 2. Тулчейн (Windows / MSYS2)

- MSYS2 распаковывается **только** под `.toolchain`, ничего не устанавливает в
  систему (WSL не нужен).
- Джанкция `.toolchain/msys64` на MSYS2 **обязательна** (иначе ninja/python не
  находятся; приём описан в README рабочего набора — документ не входит в
  репозиторий, см. «Первоисточники»).
- Для DLL MinGW при запуске проб: `run_evidence.py: qemu_path()` ищет папку с
  `libglib-2.0-0.dll` — переменная `Z50_MINGW_BIN`, встроенная папка,
  `C:/msys64/mingw64/bin` (исправление S167; ручной PATH больше не нужен).

## 3. Python

- Python 3.12+ (в рабочем наборе — `%USERPROFILE%\AppData\Local\Programs\Python\Python312`).
  Запуск проб — `python -I -B -X utf8`.
- Часть обвязки импортирует python-библиотеки upstream-модели z30
  (`display_session`, `rsp`) — workspace-only dependency (not included): они
  лежат в рабочем наборе, скрипты из `tools/` этого репозитория — справочные
  копии, а не самодостаточный пакет.

## 4. Прошивка EG (обязательно)

- Нужен **декодированный EG-модуль Z50 C2.60** (например, `<EG1630WO.BIN>`,
  SHA-256 начинается `39cbfe04…`; рабочая копия в рабочем наборе, см.
  «Первоисточники»). Зашифрованный пакет обновления не подходит.
- Прошивки Nikon в этот репозиторий не входят никогда — как получить и почему:
  [firmware-and-builds.ru.md](firmware-and-builds.ru.md).
- Инструмент ключей прошивки: `upstream/nikon-fw-key-tool`, см.
  [upstream-repos.ru.md](upstream-repos.ru.md).

## 5. Виртуальная карта

- 512 МиБ MBR/FAT32, создаётся один раз:
  `python -I -B -X utf8 tools/create_sd.py <путь>/sd-lab.img` (существующий файл
  не перезаписывается). Готовый рабочий образ `<sd-lab.img>` хранится рядом со
  стендом, в репозиторий не входит.
- QEMU подключает её через SDHCI с `snapshot=on` — базовый файл остаётся
  нетронутым, всё пишется во временную копию.

## 6. NOR-калибровка (опционально, но нужно для питания 4)

- `boot_health.py --calibration-nor` читает манифест
  [hardware-evidence/nor-s159/nor-partitions.json](../hardware-evidence/nor-s159/nor-partitions.json)
  (репликация раздела `0x3b`, проверка SHA-256 встроена).
- Сами разделы (`.bin`) — реконструкция из RAM камеры — в репозиторий не
  входят; они лежат в папке `hardware-inputs/nor-s159/` рабочего набора
  (путь — в «Первоисточниках»).

## Первоисточники

- workspace: [`emulator`](../workspace-2026-12-16/) — корень рабочего набора эмулятора.
- workspace: [`emulator/emulator/hardware-inputs/nor-s159`](../workspace-2026-12-16/emulator/hardware-inputs/nor-s159/) — NOR-разделы (`.bin`) для калибровки.
- workspace: [`Z:\proshivka\emulator\README-RU.md`](../workspace-2026-12-16/README-RU.md) — README рабочего набора (приём с джанкцией `.toolchain/msys64`).
- workspace: `Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN` (только локально) — рабочая прошивка стока (SHA-256 `39cbfe04…`).
