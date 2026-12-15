# docs/archive/ — архивная документация проекта эмулятора Z50

[English version](README.md)

Архив — это исторические первоисточники исследования прошивки Nikon Z50 и
эмулятора. Документы в [`project/`](project/), [`emulator/`](emulator/) и [`docs/`](docs/) двуязычны: русская
версия — текст первоисточника, английская — его полный перевод. Сырые журналы работы
в [`raw/`](raw/) — наоборот: дословные английские источники с полными русскими переводами.
Пути внутри архивных документов указывают на рабочее пространство и вне его
могут быть неполными. Сведённые воедино свежие выводы — в
[истории проекта](../history.ru.md); правила безопасности — в
[SAFETY.ru.md](../../SAFETY.ru.md). Наверх: [docs/](..) и
[README репозитория](../../README.ru.md).

## project/ — архив корня набора эмулятора

- [README.ru.md](project/README.ru.md) — краткий README набора: карта папок, прошивки S107/S108, правила (05.11.2026).
- [README-AI.ru.md](project/README-AI.ru.md) — README набора для ИИ и разработчика: таблица папок, правила ответов (дата в тексте не указана).
- [TZ-EMULATOR.ru.md](project/TZ-EMULATOR.ru.md) — ТЗ v9 эмулятора: цель, что уже есть, задачи Т1–Т9, «слепые» сверки с камерой, правила приёмки (01.11.2026).
- [S158-STATUS.ru.md](project/S158-STATUS.ru.md) — автономная загрузка: кадр батареи канала 4 MCU, стенд boot_health (18.11.2026).
- [S159-STATUS.ru.md](project/S159-STATUS.ru.md) — модель датчика положения и обмен по каналу MCU 13 (дата в тексте не указана).
- [S167-STATUS.ru.md](project/S167-STATUS.ru.md) — питание доходит до состояния 4, маска запрета записи 0xD0A4/0x4000 совпала с камерой (23.11.2026).

## emulator/ — архив рабочего каталога эмулятора

- [README.ru.md](emulator/README.ru.md) — большой рабочий журнал эмулятора: запуск, флаги, контракты S87–S90-r1 (актуально на 04.11.2026).
- [AUDIT-V8.ru.md](emulator/AUDIT-V8.ru.md) — аудит набора инструментов v8 (01.11.2026).
- [OPEN-GATE-REAL-RESOLUTION.ru.md](emulator/OPEN-GATE-REAL-RESOLUTION.ru.md) — где в прошивке задаётся размер 3840×2160 (01.11.2026).
- [REPOSITORY-NOTES.ru.md](emulator/REPOSITORY-NOTES.ru.md) — заметки о 7 изученных сторонних репозиториях (01.11.2026).

## docs/ — архив документации (бывшая папка docs проекта)

- [INDEX.ru.md](docs/INDEX.ru.md) — указатель документации (обновлён 03.11.2026).
- [README.ru.md](docs/README.ru.md) — хроника попытки переноса Wonder Lantern на Z50 первого поколения (30.10.2026, обновлено 04.11.2026).
- [EXPERIMENTS-S1-S108.ru.md](docs/EXPERIMENTS-S1-S108.ru.md) — сводка опытов S1–S108 (05.11.2026).
- [FIRMWARE-AND-EMULATOR.ru.md](docs/FIRMWARE-AND-EMULATOR.ru.md) — схема прошивки и видеотракта C2.60 (дата в тексте не указана).
- [emulator-README.ru.md](docs/emulator-README.ru.md) — журнал эмулятора: контракты S87–S90-r1 (актуально на 04.11.2026).
- [EMULATOR-V11-README.ru.md](docs/EMULATOR-V11-README.ru.md) — эмулятор v10 с измерениями v11 и диагностикой S78 (дата в тексте не указана).
- [V10-INTEGRATION-REVIEW.ru.md](docs/V10-INTEGRATION-REVIEW.ru.md) — проверка и объединение обновления v10 (03.11.2026).
- [VERIFICATION-LOCAL-V10.ru.md](docs/VERIFICATION-LOCAL-V10.ru.md) — результаты локальной проверки v10 (дата в тексте не указана).
- [V11-CAMERA-AND-S78.ru.md](docs/V11-CAMERA-AND-S78.ru.md) — измерения на камере и диагностическая сборка S78 (03.11.2026).
- [IMP-2000-INVESTIGATION.ru.md](docs/IMP-2000-INVESTIGATION.ru.md) — разбор статуса IMP 0x2000 после S78 (03–04.11.2026).
- [S79-CAMERA.ru.md](docs/S79-CAMERA.ru.md) — отчёт об опыте S79 на камере (03.11.2026).
- [POWER-INPUT-SENSOR.ru.md](docs/POWER-INPUT-SENSOR.ru.md) — почему штатная прошивка выбирает переход питания 2 → 3; парные TG (18.11.2026).
- [TZ-S109.ru.md](docs/TZ-S109.ru.md) — ТЗ: что доделать в прошивке и эмуляторе после S108 (05.11.2026).
- [TZ-S121.ru.md](docs/TZ-S121.ru.md) — ТЗ на S121: настоящий 4K Open Gate 3:2 (08.11.2026).
- [TZ-EMULATOR-v2-history.ru.md](docs/TZ-EMULATOR-v2-history.ru.md) — ТЗ v2 эмулятора: сделано, не сделано, правила приёмки (31.10.2026).
- [TZ-EMULATOR-v6-history.ru.md](docs/TZ-EMULATOR-v6-history.ru.md) — ТЗ v6 эмулятора: что работает, чего нет, что сделать (31.10.2026).
- [OPEN-GATE-STATUS-20261104.ru.md](docs/OPEN-GATE-STATUS-20261104.ru.md) — что установлено и что неизвестно про open gate на 04.11.2026.
- [OPEN-GATE-ROADMAP.ru.md](docs/OPEN-GATE-ROADMAP.ru.md) — open gate и условия проверки результата (дата в тексте не указана).
- [USB-LIVE-PARAMS-PLAN.ru.md](docs/USB-LIVE-PARAMS-PLAN.ru.md) — проект универсальной видеосборки с параметрами тракта по USB (03.11.2026).

## raw/ — сырые журналы работы (дословный английский + русский перевод)

- [AGENTS-workflow-log.ru.md](raw/AGENTS-workflow-log.ru.md) — полный журнал работы над проектом по датам и сборкам
  (английский оригинал: [AGENTS-workflow-log.md](raw/AGENTS-workflow-log.ru.md)).
- [AGENTS-docs-log.ru.md](raw/AGENTS-docs-log.ru.md) — полный журнал документирования
  (английский оригинал: [AGENTS-docs-log.md](raw/AGENTS-docs-log.ru.md)).
- [README.ru.md](raw/README.ru.md) — указатель папки raw.
- [NOTICE-docs.ru.md](raw/NOTICE-docs.ru.md) — правовые пометки к журналам
  (английский оригинал: [NOTICE-docs.md](raw/NOTICE-docs.ru.md)).

## research/ — отчёты исследований (архивный слой)

Дословные копии исходных отчётов исследований (русский оригинал и полный английский перевод);
указатель папки — [research/README.ru.md](research/README.ru.md): 28 документов (open gate в эмуляторе,
сессии S110…S143, аудиостек, Bluetooth-геймпад, карта слотов, обзоры GitHub-проектов и чужих инструментов).

- [21-emulator-boot-chain.ru.md](21-emulator-boot-chain.ru.md) — загрузочная цепочка эмулятора (модули 15/18/21, камера и EX MCU).
