# simeonpilgrim/nikon-firmware-tools — что полезно для Z50 (02.11.2026)

[English version](nikon-firmware-tools-review.md)

> Архивный документ. Первоисточник: Z:\proshivka\emulator\docs\research\NIKON-FIRMWARE-TOOLS-REVIEW-RU.md.


Репозиторий https://github.com/simeonpilgrim/nikon-firmware-tools (NikonHacker, 2147 коммитов).
Прочитано через браузер: README, полный список файлов (GitHub API, 1311 путей),
`FirmwareNotes/FirmwareNotes.md`, `Nikon-Patch/LocalUI/D500.cs`, `D750.cs`, `D5300.cs`,
`PTP Tools/NikonDump/Program.cs` (первые 20 КБ). Общей лицензии в корне нет (есть только
`GNU Patches/gnu-patches-license.txt` и `Java/Emulator/licenses`) — код не копируем, берём идеи.

## Что там есть

| Папка | Что это | Для Z50 |
|---|---|---|
| `Java/Emulator` | эмулятор FR80/TX19A (D5100/D3100, EXPEED 2–3): периферия (resolutionConverter, imageTransferCircuit, DMA, таймеры, SD, LCD), ITRON-инспектор задач/семафоров/почтовых ящиков | ядро CPU не наше (ARM есть только в дизассемблере `disassembly/arm/Darm.java`); идея ITRON-инспектора применима к нашему T-Kernel в QEMU |
| `firmware decode`, `Nikon-Patch/LocalUI` (`CRC.cs`, `Package.cs`, `xor`) | распаковка/упаковка контейнеров старых DSLR (XOR, CRC, MD5) | контейнер Z50 у нас уже решён (`nikon-fw-key-tool`, `build_z50.apply_patch` с CRC) |
| `Nikon-Patch/LocalUI/D*.cs`, `Nikon-Patch-JS/src/nikon_patch/patches.c` | онлайн-патчер: замены байт по смещению с проверкой старого значения | для ARM-моделей (D500, D750, D5) патчей нет вовсе; D5300 (ARM, EXPEED 4): только битрейт 1080p (таблицы бит/с и бит/с÷1000, 24/42 → 64 Мбит/с) и таймаут LV 15 мин (900000 мс → 97 000 000). Та же техника «литерал в таблице», что у нас для битрейта; open gate/геометрии нет |
| `FirmwareNotes/FirmwareNotes.md` | база загрузки и scatter-таблицы копирования (D750/D5300/D5500/D3300: B-firmware на 0x90020000, ядро → 0x10000000; D780 eg1510 база 0x12020000) | подтверждает общую схему (EG + scatter-копии в RAM), для Z50 у нас своя карта (база 0x10020000, scatter 0x11d0d614 → 0xc1800000) |
| `PTP Tools/NikonDump` | сервисный протокол старых камер: 0xFC01/0xFC02 вход/выход сервиса, **0xFE34 чтение памяти (адрес, длина)**, 0xFD31 запись относительно базы `OC_Fx31_base`, 0xFE31 чтение «set»-блоков; TX19 под-команды 0x4152/0x4154 RAM read/write, 0x4155/0x4157/0x4771 EEPROM read/write/save; правка таблиц чёрного уровня, ISO, видео-таблиц прямо в RAM | в Z50 C2.60 этих кодов нет (поиск в таблицах 0x113xxxxx/0x11dfxxxx пуст); их заменил канал 94FD/94FE/94FF (NikonUnlock), которым пользуется S70R. Методика «читать/править таблицу в RAM по USB и сразу смотреть результат» — ровно то, что даст S70-запись |
| `FR IDA Plugin`, `Tx19a IDA Plugin`, `GNU Patches` (fr80 binutils/gcc), `dfr`, `softune` | инструменты для FR/TX19 | не применимо (Z50 = ARMv7 Thumb, у нас Ghidra/Capstone/gcc) |
| `wiki/cameras`, `IDA_files` | заметки/таблицы по старым моделям | не проверялось подробно |

## Что берём

1. **Подтверждение подхода «живые правки в RAM по USB».** NikonHacker на D7000 менял таблицы
   чёрного уровня/ISO/видео через 0xFD31 без перепрошивки. Для open gate это аргумент за S70
   (запись слов только в видео, только регистры захвата/ресайзера/IMP и RAM): подбирать T1/T2,
   буфер ресайзера и плитки IMP1 на живой камере, а не прошивкой на каждую попытку.
2. **ITRON-инспектор → T-Kernel в нашем QEMU:** список задач/семафоров/флагов по таблицам ядра
   (у нас уже есть адреса svc-обёрток и tk_* — [`research/TKERNEL-S27-RU.md`](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md)).
3. Шаблон патча «смещение + ожидаемые байты + новые байты» у нас уже есть (`build_z50.Edit`).

## Чего там нет

Ничего про EXPEED 5/6 видеотракт, ресайзер, IMP, open gate, Z-серию, T-Kernel ARM ABI.
