# Z50 open gate: архив на 05.11.2026

[English version](README.md)

> Архивный документ. Первоисточник: корень проекта эмулятора (README), 05.11.2026.

Начать с [docs/EXPERIMENTS-S1-S108-RU.md](../../../workspace-2026-12-16/docs/EXPERIMENTS-S1-S108-RU.md) (сводка опытов), затем [docs/TZ-S109-RU.md](../../../workspace-2026-12-16/docs/TZ-S109-RU.md) (задачи). Полная хронология: [docs/AGENTS.md](../raw/AGENTS-workflow-log.ru.md).

- docs/, docs/research/: документы
- emulator/: исходники эмулятора и тесты (QEMU собирается заново, см. [docs/emulator-README-RU.md](../../../workspace-2026-12-16/docs/emulator-README-RU.md))
- tools/: сборщики прошивок, USB-клиент в tools/z50_usb
- firmware-builds/: ключевые EG, рядом манифесты и INSTALL-RU.md, контрольные суммы в MANIFEST.json
- hardware-evidence/: результаты с камеры без видео

Прошивки: S107 (3840×2160 + метка, файл чище), S108 (настоящий 3280×2160, есть сетка). Обе не проверены кнопками на камере.
EG содержит код Nikon: архив личный, не публикуйте. Оригинальной прошивки здесь нет, сборщикам нужен исходный EG.
Камера: только UHS-I, битрейт не выше штатного High.

Сессия S109 (05.11.2026, без камеры): Э1–Э10 из TZ-S109 выполнены в эмуляторе
(52 новых теста), live view продвинут за исторический блокер (см.
[docs/research/S109-SESSION-RU.md](../../../workspace-2026-12-16/docs/research/S109-SESSION-RU.md) (документ не входит в репозиторий)).
Для сборки QEMU на новой машине: официальные контейнеры Nikon → [`tools/inspect_firmware.py`](../../../workspace-2026-12-16/tools/inspect_firmware.py),
затем [`emulator/build-windows.sh`](../../../workspace-2026-12-16/emulator/build-windows.sh); junction `.toolchain/msys64` на MSYS2 обязателен.
