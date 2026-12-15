# reports/ — образцы отчётов прогонов

[English version](README.md)

Вверх: [корень](../README.ru.md)

Отобранные отчёты прогонов (исходный набор — 426 файлов): хроника достижения
состояния питания 4 и сопутствующие пробы. Полный JSON содержит сэмплы
состояния (power, pending_mask, setup_state, lcd), хеши прошивки/QEMU и входы
устройств. Разбирать выводы по этим файлам — см. также
[docs/history.ru.md](../docs/history.ru.md) (хроника S157–S167) и
[docs/exmcu-cosim.ru.md](../docs/exmcu-cosim.ru.md) (со-симуляция MCU).

| Файл | Прогон | Что измерено | Итог |
|---|---|---|---|
| `boot-health-s158-stock.json/.log` | сток, только батарея+настройки | питание, маска, LCD | `[QEMU]` питание 0, маска 0xA, `boot_incomplete` |
| `boot-health-s159-bounded-lens-stock-final.json/.log` | + канал 13 MCU (lens-ack) | маска, готовность, питание | `[QEMU]` маска 0, готовность 1, питание вернулось в 1, OSD нет |
| `boot-health-s160-nor-stock.json/.log` | + NOR-калибровка | экран, питание | `[QEMU]` «Err» внизу, питание 1 |
| [`boot-health-s160-sd-nor.json`](boot-health-s160-sd-nor.json) | + NOR + карта | питание | `[QEMU]` питание 1 (до S167) |
| [`boot-full-scene-stock.json`](boot-full-scene-stock.json) | сцена на frame-device | сцена | `[QEMU]` база для проверок сцены |
| [`probe-s157-startwin.json`](probe-s157-startwin.json) | S157: точки останова на цепочке стартового окна | `power_sm`, `open_window 0x10410ccc`, `handler 0x101fe95c`, `poll_done` | `[QEMU]` попадания сняты; вывод S158 — не хватало отдельного кадра канала 4 типа 3 |
| [`probe-s157-bootframes.json`](probe-s157-bootframes.json) | S157: точки останова на кадрах загрузки | `power_sm`, `ch10_receiver`, `key_decoder`, `init_0x1A0C`, `screen_slot5_input`, `set_pending_mask`; срезы kernel_start/end | `[QEMU]` попадания сняты; последний кадр цепочки — `set_pending_mask` 5 |
| [`probe-s157-svc13.json`](probe-s157-svc13.json) | S157: точки останова на сервисе 13 | `ch4_receiver`, `svc_flags`, `svc_process13 0x101f8f12`, `svc_msg13` | `[QEMU]` попадания сняты |
| `boot-health-s162-z30sync.json/.log` | S162: контрольный прогон после синхронизации рабочего дерева с upstream z30-qemu | питание/маска/калибровка по виртуальным секундам | `[QEMU]` стартовое окно не завершается: питание 1, маска 1, LCD выключен, `boot_incomplete` |
| [`boot-health-s163-vsmoke.json`](boot-health-s163-vsmoke.json) | S163: короткая smoke-проверка стенда | 4 сэмпла состояния | `[QEMU]` питание 1, LCD выключен, `boot_incomplete` без ошибок исполнения |
| `boot-health-s164-baseline.json/.log` (+ `edge`, `edge-toggle`, `repeat` с логами) | S164: 4 варианта кадров OFF→ON по рецепту qemu-expeed (`run_variant.py`), впервые в виртуальном времени | траектория питания 0/1→2→3→1, OSD | `[QEMU]` все варианты завершаются питанием 1 и OSD 720×480: фронт выключателя и смена статуса не дают переход 2→4 |
| [`boot-health-s164-bridge.log`](boot-health-s164-bridge.log) | S164: вариант запуска с мостом | переменные моста (`Z50_EXMCU_BRIDGE=47150`, шаг 10 мс) | `[QEMU]` журнал конфигурации варианта |
| [`s164-bridge-mcu.log`](s164-bridge-mcu.log) | S164: журнал MCU-стороны моста | лок-степ, кадры SoC↔MCU | `[UNI]` лок-степ держится (MCU 4000 мс = QEMU 4001 мс); первый кадр EG — запрос версии «02.60.00 Z 50» — дошёл до USART2 MCU на 1210 мс; ответа ещё нет (POWER-ON не завершён) |
| `boot-health-s165-cosim.json/.log` | S165: прогон с живым мостом | питание/маска при ожидании ответов MCU | `[QEMU]` питание 0, маска 7: EG ждёт ответов MCU и дальше не идёт |
| [`s165-cosim-mcu.log`](s165-cosim-mcu.log) | S165: журнал MCU-стороны на SPI | кадры SoC↔MCU | `[UNI]` MCU ответил на запрос версии «02.10.00» (ch1) и шлёт инициативные кадры (ch15 тип 0x13, ch16, ch13) — первый ответ настоящей прошивки STM32 в эмуляторе |
| `s165-wake-trace.log…trace7.log`, [`s165-wake-1500.log`](s165-wake-1500.log), [`s165-wake-2500.log`](s165-wake-2500.log) | S165: трассы пробуждения MCU (Unicorn), 9 файлов | записи RAM/регистров (RCC, TIM10, NVIC, PowMg), периодические срезы состояния до 1500/2500 мс | `[UNI]` по трассам найдены три ошибки модели (TIM10 = «проверка PMIC» `0x0802E3E8`; CNT таймера; баг Unicorn 2.1.4 с IT-блоками) — см. [docs/exmcu-cosim.ru.md](../docs/exmcu-cosim.ru.md), §8.1 |
| `s166-pdaf-gen-probe.json/.log` | S166: проба генератора карты PDAF-коррекции | цели `generator 0x1025bec0`, `init_A/init_B`, `group_rect`, `item_get/store`; дампы `group_table`, `item_desc_0c`, `media_bank_0c` | `[QEMU]` попадания `item_get` сняты; байты таблицы групп и дескриптора элемента 0x0C сняты |
| [`boot-health-s167-nor-tg-sd.json`](boot-health-s167-nor-tg-sd.json) | S167: NOR + парные TG + SD | все 8 этапов `boot_health` | `[QEMU]` `passed: true`, питание 4, маска 0, LCD/OSD настроены (прошивка EG1630WO, sha 39cbfe04…) |
| [`rec-ui-probe-s167-nor-tg.json`](rec-ui-probe-s167-nor-tg.json) | S167: проба кнопки REC | маска запрета до/после REC, новые файлы на копии карты | `[QEMU]` маска 0x4000 до и после; REC не стартует (отклонён прошивкой, не ошибкой эмуляции); карта смонтирована штатно (NIKON001.DSC, /DCIM, /NIKON/Z_50) |

Пример кадра экрана эмулятора (S161b: OSD прошивки, REC перечёркнут):
[images/boot-health-s161b-screen.png](../images/boot-health-s161b-screen.png)
(встроен с подписью в [docs/usage.ru.md](../docs/usage.ru.md)).

## reports/open-gate/ — камерные пробы open-gate (2026-11-05)

15 небольших файлов результатов линии open-gate S96–S108 (разбор — в
[docs/open-gate-compare.ru.md](../docs/open-gate-compare.ru.md), изображения
сравнений — в [images/open-gate-compare/](../images/open-gate-compare)).
Важно: это результаты **камерных** экспериментов, управляемых по USB
(PTP/WPD), — не результаты эмулятора и не записи QEMU; в репозитории они
хранятся как аппаратные свидетельства поведения камеры, с которым сверяются
модели эмулятора (протокол регистров кодера и т.п.). Фото стены используются
также как сцены-входы пробы `native_pipeline_probe.py`
([docs/archive/emulator/README.ru.md](../docs/archive/emulator/README.ru.md)).

| Файл | Прогон | Что измерено | Итог |
|---|---|---|---|
| [`filter-sweep-results.json`](open-gate/filter-sweep-results.json) | перебор фильтров ресайзера (11 вариантов: t2-138, t2-75-nikon, t2-32-z6, t1-75, nikon-both, stock-308, start-38/50/14, imp-3446) | RMS остаточной ряби и спектр периодов | `[CAM]` лучший `nikon-both` (RMS 0.502); `imp-3446` резко хуже (RMS 11.1) |
| `grid-sweep-results.json/.log` | перебор ширины T1 на S108 (4000/3968) | период 28 и уровни линий | `[CAM]` T1 4000 + энкодер 3280: p28 0.314 — вклад даёт ширина энкодера |
| `grid-encoder-results.json/.log` | ширина энкодера 3280 против 3328 | запись, период 28 | `[CAM]` 3280 пишется (p28 0.981); 3328 падает (`StartMovieRecord: PTP 0xa004`) |
| [`grid-row5.log`](open-gate/grid-row5.log) | правка RAM строки 5 + кроп 1:1 | картинка записи | `[CAM]` строка 5 запись не меняет; 3280×2160, 120 кадров, 149.5 Мбит/с |
| [`preview-compare-strict.json`](open-gate/preview-compare-strict.json) | строгие повторы превью: stock (шаг 0x20004) / box9 (0x20009) / box6 | живость, 3 хеша кадров, остаточные линии | `[CAM]` stock и box9 живые (линии 1.34–1.42); box6 не живой (`live: false`) |
| [`preview-compare-sweep.json`](open-gate/preview-compare-sweep.json) | перебор отводов/коэффициентов превью (6 вариантов шага 9/2) | отводы, линии | `[CAM]` линии 1.26–1.47, живые при 8–9 отводах |
| [`preview-strict.log`](open-gate/preview-strict.log), [`preview-strict2.log`](open-gate/preview-strict2.log), [`preview-strict3.log`](open-gate/preview-strict3.log) | три серии строгих прогонов превью | линии, живость, команды record/stop | `[CAM]` stock 0.58–1.34; box12/box6 не живые (`Stall: stopping`); запись стартует и останавливается (`8193`) |
| [`s101-results.json`](open-gate/s101-results.json) | S101: живое переопределение полей писателя (ctl/b370/b374/b398/all/150mbps) | рябь, битрейт | `[CAM]` рябь 0.53 не меняется — группа `0x2006b370` опровергнута; b374 даёт 1920×1080 |
| [`s105-results.json`](open-gate/s105-results.json) | S105: живые размеры из одной сборки (a 3840+pasp, b 3280, c энкодер 3840×2560) | запись MOV, битрейт | `[CAM]` a и b пишут (153.6 / 149.6 Мбит/с); c падает (WPD `0x800703E3`, файла нет) |
| [`s108-check.log`](open-gate/s108-check.log) | S108: проверка стабильной сборки | декод MOV, USB-циклы, превью против записи | `[CAM]` 3 MOV (3280×2160 23.98/29.97, 1920×1080), 5 USB-циклов живы, превью против записи: масштаб 0.99, dy 6 |
| [`sensor-sweep-results.json`](open-gate/sensor-sweep-results.json) | перебор входных ширин сенсора (w28…w308, a26…b32) | строчные линии, яркость | `[CAM]` узкие окна 26/28/38 почти без строчных линий (0–2) |

## Первоисточники

- workspace: [`emulator/reports`](../workspace-2026-12-16/reports/) — исходный набор отчётов прогонов (426 файлов), из которого отобраны эти образцы.
- workspace: [`emulator/hardware-evidence/open-gate`](../workspace-2026-12-16/hardware-evidence/open-gate/) — исходная папка камерных результатов open-gate (копии: [`open-gate/`](open-gate/), изображения: [../images/open-gate-compare/](../images/open-gate-compare)); полный журнал той серии `run-tests-20261105.log` остался в рабочем наборе.
