# Набор: эмулятор Nikon Z50 + документация (для ИИ и разработчика)

[English version](README-AI.md)

> Архивный документ. Первоисточник: корень проекта эмулятора (файл README-AI).

Начинать с **[`TZ-EMULATOR-RU.md`](TZ-EMULATOR.ru.md)**: что работает, что нет, задачи и критерии
приёмки. Затем [`docs/AGENTS.md`](../raw/AGENTS-workflow-log.ru.md) (правила проекта и хронология сборок) и
[`docs/research/Z50-FIRMWARE-MANUAL-RU.md`](../../../workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md).

| Папка | Содержимое |
|---|---|
| [`emulator/`](../../../workspace-2026-12-16/) | Генератор QEMU-машины `prepare_z50.py`, сгенерированный `qemu/nikon-z50-*.c/h`, скрипт сборки, Python-обвязка, стенды и тесты |
| `upstream/z30-qemu/` | Исходная модель Z30 (WonderLantern), из которой генерируется Z50; нужна генератору |
| `upstream/z6-qemu/` | Модель Z6 (тот же EXPEED 6) с непрерывным LV: SDES/RAW/ISP/LCD — образец для задач Т1–Т4 |
| [`tools/`](../../../tools/) | Сборщики экспериментальных EG, декодеры логов камеры, анализ роликов, экспорт Ghidra |
| [`docs/`](../../) | Вся документация по камере, прошивке, T-Kernel, open gate; карта видеотракта |
| [`hardware-evidence/camera/`](../../../workspace-2026-12-16/hardware-evidence/camera/) | Расшифрованные логи и анализ роликов с настоящей камеры |
| [`hardware-evidence/emulator/`](../../../workspace-2026-12-16/hardware-evidence/emulator/) | Отчёты последних проверок в эмуляторе |
| [`MANIFEST.json`](../../../MANIFEST.json) | Список файлов с SHA-256 |

Не включено (большое или чужое): исходники и сборка QEMU 10.2.4 (скачиваются,
см. [`emulator/fetch_packages.py`](../../../workspace-2026-12-16/emulator/fetch_packages.py), [`emulator/build-windows.sh`](../../../workspace-2026-12-16/emulator/build-windows.sh)), образы SD,
прошивки Nikon и наши EG-сборки, ролики. Для запуска нужен декодированный EG
Z50 C2.60 и пути как в исходном проекте (`output/...`, `emulator/.local/...`).

Правила: не выдавать модель за железо; любой ответ вместо устройства — опция с
пометкой гипотезы; результаты — отказ / неизвестно / ошибка эмуляции; любую
прошивку для камеры прогонять через [`emulator/photo_safety_probe.py`](../../../workspace-2026-12-16/emulator/photo_safety_probe.py).
