# tools/lab/ — лаборатории, пробы и тесты серии исследований эмулятора (S13…S167)

[English version](README.md)

← [tools/](../README.ru.md)

Рабочие скрипты исследовательской серии эмулятора Z50: ограниченные
лаборатории Unicorn и QEMU, точечные пробы загрузки и живого вида, приёмочные
и регрессионные тесты EG-сборок и модели устройства. Папка — историческая
запись «как получен каждый результат» серии S13…S167; она не сопровождается и
не является самодостаточным пакетом. Хроника результатов —
[docs/history.ru.md](../../docs/history.ru.md); отчёты отдельных сессий —
[docs/archive/research/README.ru.md](../../docs/archive/research/README.ru.md)
(S110…S136); отчёты прогонов — [reports/](../../reports/README.ru.md)
(S157…S167); итог серии S167 —
[S167-STATUS.ru.md](../../docs/archive/project/S167-STATUS.ru.md).

## Легенда статусов

| Тег | Значение |
|---|---|
| `[CAM]` | подтверждено на физической камере (журналы, файлы, снимки) |
| `[QEMU]` | исполнено настоящим кодом прошивки в QEMU |
| `[UNI]` | исполнено в Unicorn / на хост-стенде со службами-заглушками |
| `[STATIC]` | выведено из байтов образа / дизассемблирования — не исполнялось |
| `[HYP]` | гипотеза, не проверено |
| `[PLANNED]` | запланировано, не сделано |

## Состав

Полный список с размерами, датами, первыми комментариями, импортами и флагами
— [FILES.tsv](FILES.tsv) (290 файлов: 244 в этой папке + 46 в
[`emulator-tools/s164-exmcu/`](emulator-tools/s164-exmcu/); дубликатов нет — проверено механически). Группы
по шаблону имени:

| Группа | Файлов | Что делает | Примеры |
|---|---|---|---|
| `test_*` | 124 | приёмка и регрессии «сборка годна до прошивки»: внутри 62 `test_open_gate_s*` (EG-сборки S15…S143), 10 `test_diag_s*` (журнальные сборки S20…S58), 4 `test_usb_*` (отладочный канал S69/S70R), 4 `test_boot_*` (батарея, калибровка, объектив), 3 `test_apps_s*` (NES.NKA, S140…S145), 2 `test_ptp_*` (S110–S111); остальные — юниты моделей ([`test_2016_model.py`](test_2016_model.py), [`test_frame_device.py`](test_frame_device.py), [`test_lcd_camera_layout.py`](test_lcd_camera_layout.py), `test_orientation_*.py`) | [`test_open_gate_s120.py`](test_open_gate_s120.py), [`test_diag_s28.py`](test_diag_s28.py), [`test_usb_debug_s70r.py`](test_usb_debug_s70r.py) |
| `lv_stepNN_*` | 48 | раннеры и пробы цепочки запуска живого вида, шаги 22–46 (сессии S110–S113): кто пишет пул-таблицы, гейт режимов, TG-опрос, производитель ошибки 5 StartLV | [`lv_step39_runner.py`](lv_step39_runner.py), [`lv_step45_probe.py`](lv_step45_probe.py), [`lv_step46_runner.py`](lv_step46_runner.py) |
| `*_probe.py` | 19 | точечные пробы в full-QEMU или Unicorn: путь записи, хранилище, watchpoints, MMIO-трассы | [`record_probe.py`](record_probe.py), [`storage_probe.py`](storage_probe.py), [`watch_probe.py`](watch_probe.py) |
| `s<NN>_*` | 8 | пробы одной сессии: RAW-хук (S36/S37), окно сенсора (S49), pasp (S57), нативная таблица S69/S70R, перебор фильтра (S111) | [`s36_hook_probe.py`](s36_hook_probe.py), [`s69_native_probe.py`](s69_native_probe.py), [`s111_filter_b_sweep.py`](s111_filter_b_sweep.py) |
| `*_lab.py` | 12 | ограниченные вычислительные лаборатории: нативные хелперы без полной загрузки — контракты геометрии, согласованность конвейера, правило окна сенсора | [`pipeline_consistency_lab.py`](pipeline_consistency_lab.py), [`recording_lab.py`](recording_lab.py), [`window_rule_lab.py`](window_rule_lab.py) |
| `*_evidence.py` | 3 | разбор пассивных свидетельств: идентичность сборки, гостевые исключения, упорядоченные MMIO-транзакции | [`build_evidence.py`](build_evidence.py), [`guest_evidence.py`](guest_evidence.py), [`mmio_evidence.py`](mmio_evidence.py) |
| `run_*` | 5 | раннеры: [`run_evidence.py`](run_evidence.py), [`run_tests.py`](run_tests.py) и три обёртки `run_photo_safety_s12*.py`, гоняющие [`photo_safety_probe.py`](photo_safety_probe.py) для S122–S124 без правки дерева | [`run_tests.py`](run_tests.py), [`run_photo_safety_s122.py`](run_photo_safety_s122.py) |
| прочие | 25 | инфраструктура и модели: генератор [`prepare_z50.py`](prepare_z50.py), запуск [`boot_z50.py`](boot_z50.py), обвязка [`session_z50.py`](session_z50.py) / [`z50_input.py`](z50_input.py) / [`z50_addresses.py`](z50_addresses.py), консоль и живой экран [`camera_console.py`](camera_console.py) / [`live_camera.py`](live_camera.py) / [`control_z50.py`](control_z50.py) (S110, S154), виртуальный PTP [`ptp_socket_server.py`](ptp_socket_server.py) / [`ptp_virtual_session.py`](ptp_virtual_session.py) (S110–S111), модель ARM926-геймпада [`arm926_hidh_model.py`](arm926_hidh_model.py) (S145), служебные утилиты ([`fat_list.py`](fat_list.py), [`soak_boot.py`](soak_boot.py), [`slow_host.py`](slow_host.py), [`task_stacks.py`](task_stacks.py), [`verify_boot_pair.py`](verify_boot_pair.py), [`capture_mmio_trace.py`](capture_mmio_trace.py), [`sensor_source.py`](sensor_source.py), [`pipeline_v9.py`](pipeline_v9.py), [`pyramid_contract.py`](pyramid_contract.py), [`sensor_capture_contracts.py`](sensor_capture_contracts.py), [`final_scaler_model.py`](final_scaler_model.py), [`nes_cost_probe_s142.py`](nes_cost_probe_s142.py), [`extract_resizer_inputs.py`](extract_resizer_inputs.py), [`fetch_python_ranges.py`](fetch_python_ranges.py)) | [`prepare_z50.py`](prepare_z50.py), [`boot_z50.py`](boot_z50.py), [`camera_console.py`](camera_console.py) |
| [`emulator-tools/s164-exmcu/`](emulator-tools/s164-exmcu/) | 46 | мост и пробы со-симуляции EX MCU STM32F407 (S164–S165) — детали в [README подпапки](emulator-tools/s164-exmcu/README.ru.md) | [`ex_mcu.py`](emulator-tools/s164-exmcu/ex_mcu.py), [`bridge.py`](emulator-tools/s164-exmcu/bridge.py), [`run_cosim.sh`](emulator-tools/s164-exmcu/run_cosim.sh) |

## Как запускать

- Интерпретатор: `python -I -B -X utf8 <скрипт>` (как и для остальных скриптов
  [tools/](../README.ru.md)). Зависимости — из колонки импортов FILES.tsv:
  `unicorn` и `capstone` (исполнение нативных блоков, дизасм), `numpy` / `PIL`
  (кадровые и пиксельные пробы), `ctypes` (модели на C).
- **Workspace-only dependency (not included)**: модули рабочего дерева, на
  которых стоят импорты, — `build_z50`, `z50_native`, `z50_params`,
  `build_open_gate_s*`, `build_diag_s*`, `build_usb_debug_s*`, `read_diag_s*`,
  `display_session`, `rsp` и другие. Без соседей по рабочему дереву
  (`.build/`, upstream-библиотеки) скрипты на этих импортах не стартуют.
- **Пути рабочей станции**: 7 из 244 скриптов этой папки и 20 из 46 скриптов
  [`emulator-tools/s164-exmcu/`](emulator-tools/s164-exmcu/) несут жёстко прописанные пути исследовательской
  рабочей станции (флаг `USERPATH` в FILES.tsv). Перед запуском отредактируйте
  пути вверху скрипта.
- **Образы прошивок не входят в репозиторий**: 129 скриптов ссылаются на
  образы EG, NOR или карты (флаг `FWREF`). Имена и SHA-256 — в
  [docs/firmware-and-builds.ru.md](../../docs/firmware-and-builds.ru.md).

## Статус

Исторические исследовательские скрипты серии S13…S167 (ноябрь 2026): записи
того, как был получен каждый результат. Не сопровождаются; часть рассчитана на
рабочее дерево и вне его не запустится. Успешный `test_*` — приёмка на модели,
в Unicorn или QEMU, а не проверка на камере: классы проверки `[CAM]` / `[QEMU]`
/ `[UNI]` / `[STATIC]` зафиксированы в связанной документации, не в тестах.

Безопасность: любую сборку для камеры сначала прогонять через
`photo_safety_probe.py` (копия здесь); установка на камеру — отдельное решение
владельца камеры, правила — [SAFETY.ru.md](../../SAFETY.ru.md).

## Лицензия

Лицензии скриптов — в заголовках файлов (99 файлов несут
`SPDX-License-Identifier: GPL-2.0-or-later`, 85 файлов — `GPL-3.0-or-later`; заголовки сохранены
как есть, ничего не добавлялось и не удалялось). Лицензия репозитория — GNU GPL v2.0 или новее
(файл [COPYING](../../COPYING) в корне репозитория; подробности — в корневом
[README.ru.md](../../README.ru.md), раздел «Лицензия и права»).

## Первоисточники

- workspace: [`emulator/emulator`](../../workspace-2026-12-16/emulator/) — оригиналы лабораторий, проб и
  тестов этой папки (FILES.tsv: даты 2026-11-05…2026-11-23).
- workspace: [`emulator/emulator/tools/s164-exmcu`](../../workspace-2026-12-16/emulator/tools/s164-exmcu/) — оригинал
  подпапки со-симуляции S164–S165 (файлы 2026-11-20).
