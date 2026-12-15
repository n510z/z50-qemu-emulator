# Сборка QEMU

[English version](build.md)

← [Оглавление](../README.ru.md)

## Как устроена сборка

QEMU не правится руками: модель Z50 **генерируется**.

1. `prepare_z50.py` (117 КБ, копия в [tools/](../tools)) читает upstream-модель
   z30 и выдаёт сгенерированный оверлей `nikon-z50-*.c/h` (копии в
   [patches/qemu-overlay/](../patches/qemu-overlay)).
2. `build-windows.sh` (копия в [tools/](../tools)) запускает:
   `prepare_z50.py` → `configure --target-list=arm-softmmu --without-default-devices
   --without-default-features --enable-tcg --enable-fdt=internal` (полный список
   флагов — в самом скрипте) → `ninja qemu-system-arm.exe`.
3. `build_evidence.py --snapshot` до сборки и `build_evidence.py` после —
   манифест сборки с хешами (показывает, соответствует ли бинарник исходникам;
   устаревший `z50-build.json` стенд фиксирует, а не переписывает).

Результат: `emulator/.build/build/qemu-system-arm.exe`
(относительно корня рабочего набора; в репозиторий не входит — путь в
«Первоисточниках»).

## Правила

- **QEMU меняется только через `prepare_z50.py` + `build-windows.sh`**
  (правило 6 ТЗ, [archive/project/TZ-EMULATOR.ru.md](archive/project/TZ-EMULATOR.ru.md)).
  Правка сгенерированных файлов руками теряется при следующей генерации.
- После сборки: `capture_mmio_trace.py` на S13 без флагов — 0 исключений и те
  же 1003 записи как **набор** (порядок между ядрами меняется),
  `tg_register_probe.py`, `run_tests.py`. «Набор, который не собирается, не
  принимается».
- В этой среде возможна частичная сборка: компилируется изменённый объект платы
  и идёт перелинковка существующей сборки (S159); полный манифест сборки при
  этом не переобъявляется успешным.

## Известные ловушки

| Симптом | Причина и лечение |
|---|---|
| «QEMU exited before opening its debugger», код 0xC0000135, пустой `devices.log` | Нет DLL MinGW в PATH — исправлено в `run_evidence.py: qemu_path()` (S167): ищется папка с `libglib-2.0-0.dll` (`Z50_MINGW_BIN`, встроенная, `C:/msys64/mingw64/bin`) |
| ninja/python не находятся | Нет джанкции `.toolchain/msys64` на MSYS2 |
| Долгая загрузка пакетов MSYS2 | Медленный пакет качается по HTTP-диапазонам (`fetch_python_ranges.py`) и проверяется подписями pacman |

## Проверка после сборки

Минимальная проверка здоровья — [usage.ru.md](usage.ru.md), `boot_health.py`.
Отчёт сохраняет хеши реально использованных прошивки и QEMU.

## Первоисточники

- workspace: [`emulator`](../workspace-2026-12-16/) — корень рабочего набора эмулятора.
- workspace: `Z:\proshivka\emulator\emulator\.build\build\qemu-system-arm.exe` (только локально) — собранный бинарник (в репозиторий не входит).
- workspace: [`emulator/emulator/qemu`](../workspace-2026-12-16/emulator/qemu/) — дерево QEMU с наложенным оверлеем (правки — только через генератор).
