# tools/lab/emulator-tools/s164-exmcu/ — со-симуляция EX MCU (S164–S165)

[English version](README.md)

← [tools/lab/](../../README.ru.md)

Инструменты двух сессий 2026-11-20 по со-симуляции power-MCU (EX MCU ex1630,
класс STM32F407) с Z50-эмулятором. День (S164): варианты кадров OFF→ON по
рецептам qemu-expeed (`run_variant.py`, впервые виртуальное время), ядро
исполнения настоящей прошивки MCU на Unicorn (`ex_mcu.py`: SysTick, вложенные
прерывания, USART2, TIM1–TIM14) и мост QEMU↔MCU (`Z50_EXMCU_BRIDGE`, сборка
`-s164`); проверка связки: первый кадр EG — запрос версии — дошёл до USART2
MCU. Вечер (S165): исправлены три ошибки модели MCU (TIM10 = «проверка PMIC»,
CNT таймера, ошибка Unicorn 2.1.4 с IT-блоками) и livelock NVIC; линия
MCU↔SoC опознана как SPI1/SPI4 ведомый + DMA2 (не USART2); MCU прошёл
POWER-ON сам и ответил на запрос версии «02.10.00» — первый ответ настоящей
прошивки STM32 в эмуляторе `[UNI]` + `[STATIC+QEMU]`.

Результаты и выводы — [docs/exmcu-cosim.ru.md](../../../../docs/exmcu-cosim.ru.md)
(§7–§8); строки S164/S165 хроники —
[docs/history.ru.md](../../../../docs/history.ru.md); отчёты прогонов —
[reports/](../../../../reports/README.ru.md). Итог серии: до состояния питания 4
загрузку позже довели NOR-калибровкой и парными TG (S167) — без моста; модель
PMIC по I2C с правдоподобными данными так и не написана `[PLANNED]`.

## Легенда статусов

Теги связанного документа `exmcu-cosim`:

| Тег | Значение |
|---|---|
| `[CAM]` | подтверждено на физической камере |
| `[QEMU]` | исполнено настоящим кодом прошивки SoC в QEMU |
| `[UNI]` | исполнено в Unicorn / на хост-стенде |
| `[STATIC]` | выведено из байтов образа / дизассемблирования — не исполнялось |
| `[STATIC+QEMU]` | статический вывод, проверенный исполнением в связке с QEMU-стендом |
| `[HYP]` | гипотеза, не проверено |
| `[PLANNED]` | запланировано, не сделано |

## Состав

Полный список — [FILES.tsv](../../FILES.tsv) (пути `emulator-tools/s164-exmcu/…`;
все 46 файлов датированы 2026-11-20). Группы:

| Группа | Файлов | Что делает | Примеры |
|---|---|---|---|
| `crash_probe*.py` | 9 | потрошили падение POWER-ON в `memclr` (около 0x08020572): по-инструкционные трассы (S165) | [`crash_probe.py`](crash_probe.py), [`crash_probe9.py`](crash_probe9.py) |
| `it_iso*.py`, `it_probe*.py`, [`it_emu.py`](it_emu.py) | 11 | изоляция ошибки Unicorn 2.1.4: хук записи на условной записи внутри IT-блока портит состояние IT у следующего блока | [`it_iso6.py`](it_iso6.py), [`it_probe2.py`](it_probe2.py) |
| `link_*.py` | 3 | проверка линии MCU↔SoC SPI1/SPI4 + DMA2: доставка одного кадра SoC после POWER-ON и реакция MCU (S165) | [`link_test.py`](link_test.py), [`link_test_lib.py`](link_test_lib.py) |
| `patch_*.py` | 3 | патчи модели MCU: семантика NVIC ISER/ICER/ICPR, останов только на разрешённом IRQ, константы SPI1/SPI4 | [`patch_nvic.py`](patch_nvic.py), [`patch_hb.py`](patch_hb.py) |
| `fix_*.py` | 3 | разовые правки локальных копий (якоря, переводы строк, NUL-байты) | [`fix_anchor.py`](fix_anchor.py), [`fix_nul.py`](fix_nul.py) |
| ядро и мост | 6 | [`ex_mcu.py`](ex_mcu.py) — ядро CoMcu (SysTick, вложенные прерывания, USART2, TIM1–TIM14); [`bridge.py`](bridge.py) — сторона MCU сокет-моста `Z50_EXMCU_BRIDGE`; [`run_cosim.sh`](run_cosim.sh) — lockstep-запуск «MCU + QEMU»; [`run_variant.py`](run_variant.py) — варианты кадров OFF→ON без правки `z50_input.py`; [`guard_bridge.py`](guard_bridge.py) / [`apply_bridge_edit.py`](apply_bridge_edit.py) — компиляция моста только с настоящим `qemu/sockets.h` и идемпотентная вставка блока S164 в `prepare_z50.py` | [`ex_mcu.py`](ex_mcu.py), [`bridge.py`](bridge.py), [`run_cosim.sh`](run_cosim.sh) |
| прочие пробы и справка | 11 | [`wake_probe.py`](wake_probe.py) (пост PowMg 0x10 = POWER-ON), [`mcu_probe.py`](mcu_probe.py) / [`co_probe.py`](co_probe.py) (состояние MCU), `ctx_probe*.py`, [`busy_probe.py`](busy_probe.py), [`tb_probe.py`](tb_probe.py), [`periph_probe.py`](periph_probe.py), [`exdis.py`](exdis.py) (дизасм с литералами), [`blref.py`](blref.py) / [`lits.py`](lits.py) | [`wake_probe.py`](wake_probe.py), [`mcu_probe.py`](mcu_probe.py), [`exdis.py`](exdis.py) |

## Как запускать

- Интерпретатор: `python -I -B -X utf8 <скрипт>`; почти всё требует `unicorn`,
  `crash_probe9.py` и `exdis.py` — ещё и `capstone`.
- **Workspace-only dependency (not included)**: `run_ex1630` — загрузчик образа
  MCU из Unicorn-прогонов [`mv10/tmp/exemu/`](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu) (в репозиторий не входит); без него
  не стартуют `ex_mcu.py`, `mcu_probe.py`, `wake_probe.py`. `run_variant.py`
  рассчитан на соседний `z50_input.py` из [`tools/lab/`](../../).
- **Пути рабочей станции**: 20 из 46 скриптов несут жёстко прописанные пути
  исследовательской рабочей станции (флаг `USERPATH` в FILES.tsv) —
  отредактируйте пути вверху скрипта перед запуском.
- **Образ прошивки MCU не входит в репозиторий**: `run_cosim.sh` (флаг
  `FWREF`) запускает QEMU-сборку `-s164` и прошивку `ex1630_021000.bi`;
  lockstep-запуск — `run_cosim.sh ВИРТ_СЕКУНДЫ ТЕГ`.

## Статус

Исторические пробы одной недели (2026-11-20), записи того, как получены
результаты S164/S165. Не сопровождаются; часть рассчитана на рабочее дерево и
вне его не запустится. RAM-хуки записи в MCU не вешать (ошибка Unicorn 2.1.4 с
IT-блоками, см. `it_iso*`) — это правило сохранено в комментариях проб.

## Лицензия

Лицензии — в заголовках файлов, где они есть (заголовки не добавлялись и не
удалялись). Лицензия репозитория — GNU GPL v2.0 или новее (файл
[COPYING](../../../../COPYING) в корне репозитория); файлы без заголовка покрыты ею.

## Первоисточники

- workspace: [`emulator/emulator/tools/s164-exmcu`](../../../../workspace-2026-12-16/emulator/tools/s164-exmcu/) — оригиналы
  этих скриптов (2026-11-20).
- workspace: [exemu — скрипты](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu), [exemu2 — скрипты](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu2) —
  Unicorn-прогоны EX MCU, поверх которых построен `ex_mcu.py` (не входят).
- workspace: [`emulator/reports`](../../../../workspace-2026-12-16/reports/) — отчёты прогонов S164/S165
  (отобранные копии: [reports/](../../../../reports/README.ru.md)).
