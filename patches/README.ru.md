# patches/qemu-overlay/ — оверлей модели Z50 поверх QEMU 10.2.4

[English version](README.md)

← [Корень](../README.ru.md)

Сгенерированные файлы модели Nikon Z50 (EXPEED 6, Milbeaut M-10V), которые
`prepare_z50.py` кладёт поверх дерева QEMU 10.2.4 при сборке
([docs/build.ru.md](../docs/build.ru.md)). Это и есть «патчи QEMU» проекта —
они существуют в виде файлов и копированы сюда как есть (состояние 22.11.2026).

## Состав

| Файл | Что моделирует |
|---|---|
| `nikon-z50-display.c` (241 КБ) | плата/машина Z50: память, IRQ-маршрутизация (GIC), hook кодера — `z50_v6_h264_access` (строки ~1371–1410 в моделях; IRQ поднимается на строках 387–398, сейчас 106 — мёртвый код, нужно 110) |
| `nikon-z50-v6-models.h` (98 КБ) | модели EXPEED 6: ресайзер (фазы/коэффициенты/RAW12), ch8 (матрица по SPI), интервалы кэша; библиотечные, не все подключены |
| `nikon-z50-gpu.h` (28 КБ) | GPU/заливка DMA (наследие z30) |
| `nikon-z50-frame-device.h` | тестовый источник кадра (`--frame-image`, полный ресайзер DMA) |
| `nikon-z50-isp.h`, `nikon-z50-isp-pixels.h` | ISP: чтение RAW-буферов по дескрипторам гостя, NV12, IRQ |
| `nikon-z50-bus-wait.h` | ожидания шин |
| `nikon-z50-orientation.h` | датчик положения, MMA8452Q-совместимый (S159, экспериментальный) |
| `z50-display-map.h` | карта LCD-слоёв |

## Правовой статус

- Производное от [WonderLantern/z30-qemu](https://github.com/WonderLantern/z30-qemu),
  **GPL-2.0-or-later** ([NOTICE.md](../NOTICE.ru.md), [COPYING](../COPYING)).
- Гипотезы, а не подтверждённое железо: «GPU and functional ISP models are
  inherited work, not newly validated Z50 hardware behavior» (NOTICE). Не
  переиспользует host-call адреса Z30 для имитации успешного старта Z50.
- **Не править руками**: оверлей перегенерируется `prepare_z50.py`; правки —
  только в генераторе (правило 6 ТЗ). Решение о прямых правках рабочего дерева
  QEMU (новый файл модели кодера, hook, IRQ 110) ещё не принято
  (состояние на 2026-12-04: не разрешены), см.
  [docs/capabilities-limits.ru.md](../docs/capabilities-limits.ru.md).

## Как применяется при сборке

```
prepare_z50.py  →  .build/qemu-10.2.4 + оверлей  →  configure  →  ninja  →  qemu-system-arm.exe
```

Проверка сборки — [docs/build.ru.md](../docs/build.ru.md); проверка загрузки —
[docs/usage.ru.md](../docs/usage.ru.md).

## Первоисточники

- workspace: [`emulator/emulator/qemu`](../workspace-2026-12-16/emulator/qemu/) — рабочее дерево, куда `prepare_z50.py` кладёт оверлей (состояние копии — 22.11.2026).
- workspace: [`emulator/emulator/prepare_z50.py`](../workspace-2026-12-16/emulator/prepare_z50.py) — генератор (справочная копия — [tools/](../tools/README.ru.md)).
