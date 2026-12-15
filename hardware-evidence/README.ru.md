# hardware-evidence/ — входы моделей, снятые с камеры

[English version](README.md)

← [Корень](../README.ru.md)

Небольшие JSON-снимки RAM настоящей камеры (чтение через USB-отладчик FEE2,
без записи) — **входы** моделей эмулятора, а не ожидаемые результаты
(правило 1 ТЗ). Полное дерево снимков — в рабочем наборе (см.
«Первоисточники» в конце).

| Файл | Что это | Кто использует |
|---|---|---|
| [`s158-battery-info.json`](s158-battery-info.json) | три 72-байтовых блока батареи (совпадение `0xc2554458`, `0xc1d896d4`, `0xc2358338`); кадр канала 4 восстановлен по выходу декодера | модель MCU, `test_boot_battery.py` (S158) |
| [`s158-orientation.json`](s158-orientation.json), [`s158-orientation-descriptor.json`](s158-orientation-descriptor.json) | GPIO-дескриптор датчика положения (ресурс 0x77, бит 10) | вариант `Z50_ORIENTATION_VARIANT=1` (S158) |
| [`s159-lens-replies.json`](s159-lens-replies.json) | ответы объектива MCU канала 13 (декодированный снимок) | `--lens-ack` (S159) |
| [`s160-calibration-version.json`](s160-calibration-version.json) | версия калибровки из NOR | `--calibration-nor` (S160) |
| [`nor-s159/nor-partitions.json`](nor-s159/nor-partitions.json) | манифест NOR-разделов (базы, размеры, SHA-256) | `boot_health.calibration_nor()`; сами `.bin` в репозиторий не входят |

Граница: данные с камеры не подставляются в модели как «ожидаемый результат»;
отказавшая аппаратная проверка не опровергается зелёным тестом стенда
([AGENTS.md](../AGENTS.ru.md)).

## Первоисточники

- workspace: [`emulator/hardware-evidence`](../workspace-2026-12-16/hardware-evidence/) — полное дерево снимков RAM камеры, из которого отобраны эти файлы.
