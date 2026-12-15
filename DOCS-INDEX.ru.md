# z50-qemu-emulator · каталог документов (16.12.2026)

[English](DOCS-INDEX.md)

Документы эмулятора QEMU Nikon Z50: снимок рабочей папки на 16.12.2026 ([workspace-2026-12-16](workspace-2026-12-16)). Инструкция по запуску — [GUIDE.ru.md](GUIDE.ru.md).

Всего документов: **148**. Заголовки приведены так, как они написаны в файлах (документы на русском).

## Разделы

- [С чего начать](#start) (11)
- [Этапы S158–S170: загрузка, меню, первые MOV](#s158) (6)
- [Этапы S174–S191: объектив, FTZ, Live View, запись](#s174) (18)
- [Этапы S193–S213: Open Gate 3840/4176, память, битрейт](#s193) (21)
- [Этапы S214–S230: тайминги 4176/UHD 40p и 4096](#s214) (14)
- [ТЗ и история версий эмулятора](#tz) (14)
- [Устройство прошивки и видеотракта](#fw) (12)
- [Open Gate: исследования S109–S143](#og) (30)
- [USB/PTP-отладчик](#usb) (5)
- [Приложения, звук, Bluetooth](#apps) (3)
- [Внешние источники и обзоры](#ext) (14)

<a id="start"></a>
## С чего начать

назначение эмулятора, покрытие периферии, текущее ТЗ и правила работы

| Документ | Заголовок |
|---|---|
| [README-AI.md](workspace-2026-12-16/README-AI.md) | Набор: эмулятор Nikon Z50 + документация (для ИИ и разработчика) |
| [README-RU.md](workspace-2026-12-16/README-RU.md) | Z50 open gate: архив на 05.11.2026 |
| [TZ-EMULATOR-RU.md](workspace-2026-12-16/TZ-EMULATOR-RU.md) | ТЗ v9: эмулятор Nikon Z50 (EXPEED 6, C2.60): что не доделано и что сделать |
| [EMULATOR-COVERAGE-2026-12-11-RU.md](workspace-2026-12-16/docs/EMULATOR-COVERAGE-2026-12-11-RU.md) | Эмулятор Nikon Z50: покрытие периферии, пробелы и план доработок |
| [emulator-README-RU.md](workspace-2026-12-16/docs/emulator-README-RU.md) | Актуально: контракты S87–S90-r1, 04.11.2026 |
| [EMULATOR-V11-README-RU.md](workspace-2026-12-16/docs/EMULATOR-V11-README-RU.md) | Обновлённый эмулятор Nikon Z50 — v10 с измерениями v11 и диагностикой S78 |
| [INDEX-RU.md](workspace-2026-12-16/docs/INDEX-RU.md) | Актуально, 05.11.2026 |
| [README-RU.md](workspace-2026-12-16/docs/README-RU.md) | Попытка переноса Wonder Lantern на Nikon Z50 первого поколения |
| [BACKUP-README-RU.md](workspace-2026-12-16/docs/research/BACKUP-README-RU.md) | Бэкап проекта: модификация прошивки Nikon Z50 (C 2.60) и эмулятор |
| [EMULATOR-KIT-README-RU.md](workspace-2026-12-16/docs/research/EMULATOR-KIT-README-RU.md) | Набор: эмулятор Nikon Z50 + документация (для ИИ и разработчика) |
| [UPDATE-2026-12-16.ru.md](UPDATE-2026-12-16.ru.md) | z50-qemu-emulator · что добавлено 16.12.2026 (github2) |

<a id="s158"></a>
## Этапы S158–S170: загрузка, меню, первые MOV

автономная загрузка, MCU, интерактивное MENU, запись MOV реальной прошивкой, модель MIPU LUT

| Документ | Заголовок |
|---|---|
| [S158-STATUS-RU.md](workspace-2026-12-16/S158-STATUS-RU.md) | S158: автономная загрузка Z50, 18.11.2026 |
| [S159-STATUS-RU.md](workspace-2026-12-16/S159-STATUS-RU.md) | S159: датчик положения и обмен MCU при запуске |
| [S167-STATUS-RU.md](workspace-2026-12-16/S167-STATUS-RU.md) | S167: запуск проб восстановлен, питание доходит до 4, маска запрета записи совпала с камерой, 23.11.2026 |
| [S168-STATUS-RU.md](workspace-2026-12-16/S168-STATUS-RU.md) | S168: тулчейн установлен, QEMU пересобран, сняты 4 блокера UI (АКБ, 4 ГБ SD, TFTTILT, live-видео + View-LUT), 10.12.2026 |
| [S169-STATUS-RU.md](workspace-2026-12-16/S169-STATUS-RU.md) | S169: реальное интерактивное MENU и сквозная запись валидных .MOV (1080p, 4K, Open Gate 3216×2160) реальной прошивкой Nikon Z50, 10.12.2026 |
| [S170-STATUS-RU.md](workspace-2026-12-16/S170-STATUS-RU.md) | S170: разбор LUT-Replica-Lab и abaeyens/qemu-expeed, 15-битная модель EXPEED 6 MIPU Real-LUT (0x20380000), конвертер .cube → .mipulut и разблокиров… |

<a id="s174"></a>
## Этапы S174–S191: объектив, FTZ, Live View, запись

виртуальный объектив и FTZ, Live View, виртуальная SD, IIP, 4K25 и Open Gate в QEMU

| Документ | Заголовок |
|---|---|
| [S174-STATUS-RU.md](workspace-2026-12-16/S174-STATUS-RU.md) | S174. Эмулятор Nikon Z50. Состояние на 12 декабря 2026 года |
| [S175-STATUS-RU.md](workspace-2026-12-16/S175-STATUS-RU.md) | S175. Поиск реализаций и запуск Nikon Z50 |
| [S176-STATUS-RU.md](workspace-2026-12-16/S176-STATUS-RU.md) | S176 · виртуальный объектив Z50 · 12 декабря 2026 |
| [S177-STATUS-RU.md](workspace-2026-12-16/S177-STATUS-RU.md) | S177 · Z50 с FTZ и Sigma 18–35 мм f/1.8 · 12 декабря 2026 |
| [S178-STATUS-RU.md](workspace-2026-12-16/S178-STATUS-RU.md) | S178. Nikon Z50 C2.60, виртуальный FTZ и запуск Live View |
| [S179-STATUS-RU.md](workspace-2026-12-16/S179-STATUS-RU.md) | S179. Nikon Z50 C2.60, Live View и запись на виртуальную карту |
| [S180-STATUS-RU.md](workspace-2026-12-16/S180-STATUS-RU.md) | S180. Проверка Live View по камере Nikon Z 50 C2.60 |
| [S181-STATUS-RU.md](workspace-2026-12-16/S181-STATUS-RU.md) | S181. Nikon Z 50 C2.60 WI, отладка через PTP, карта и FTZ |
| [S182-STATUS-RU.md](workspace-2026-12-16/S182-STATUS-RU.md) | S182. Nikon Z 50 C2.60 WI, первая выдача кадров IIP |
| [S183-STATUS-RU.md](workspace-2026-12-16/S183-STATUS-RU.md) | S183. Nikon Z 50 C2.60 WI, проверка REC с доступной картой |
| [S184-STATUS-RU.md](workspace-2026-12-16/S184-STATUS-RU.md) | S184. Z 50 C2.60 WI. Формат Live View и возврат буферов |
| [S185-STATUS-RU.md](workspace-2026-12-16/S185-STATUS-RU.md) | S185. Z50 WI, дата и запись на виртуальную SD |
| [S186-STATUS-RU.md](workspace-2026-12-16/S186-STATUS-RU.md) | S186. Время и превью в MOV на Z50 WI |
| [S187-STATUS-RU.md](workspace-2026-12-16/S187-STATUS-RU.md) | S187. Проверка запуска, остановки H.264 и сохранения MOV |
| [S188-STATUS-RU.md](workspace-2026-12-16/S188-STATUS-RU.md) | S188. Запись Z50 с виртуальным FTZ |
| [S189-STATUS-RU.md](workspace-2026-12-16/S189-STATUS-RU.md) | S189. Запись Nikon Z50 с входным изображением |
| [S190-STATUS-RU.md](workspace-2026-12-16/S190-STATUS-RU.md) | S190. Z50 C2.60 WI. 4K25 и Open Gate в QEMU |
| [S191-STATUS-RU.md](workspace-2026-12-16/S191-STATUS-RU.md) | S191. Nikon Z50, возврат в Live View после 4K25 и обе оси Open Gate |

<a id="s193"></a>
## Этапы S193–S213: Open Gate 3840/4176, память, битрейт

охват кадра, Guard, 4176×2784, буферы, управление битрейтом на камере

| Документ | Заголовок |
|---|---|
| [S193-STATUS-RU.md](workspace-2026-12-16/S193-STATUS-RU.md) | S193 · Nikon Z50 · Open Gate 3840×2560, 25p |
| [S194-STATUS-RU.md](workspace-2026-12-16/S194-STATUS-RU.md) | S194 · Nikon Z50 · проверка трёхкадровой полосы |
| [S195-STATUS-RU.md](workspace-2026-12-16/S195-STATUS-RU.md) | S195 · Nikon Z50 · Open Gate 3840×2560 25p |
| [S196-STATUS-RU.md](workspace-2026-12-16/S196-STATUS-RU.md) | S196. Закрытие MOV и возврат Live View на Z50 |
| [S197-STATUS-RU.md](workspace-2026-12-16/S197-STATUS-RU.md) | S197. Nikon Z50, охват фотографии в Open Gate |
| [S198-STATUS-RU.md](workspace-2026-12-16/S198-STATUS-RU.md) | S198. Сохранение границ кадра Z50 |
| [S199-STATUS-RU.md](workspace-2026-12-16/S199-STATUS-RU.md) | S199. Нижняя строка и охват Guard |
| [S200-STATUS-RU.md](workspace-2026-12-16/S200-STATUS-RU.md) | S200. Open Gate 4176×2784 в QEMU |
| [S201-STATUS-RU.md](workspace-2026-12-16/S201-STATUS-RU.md) | S201. Проверка памяти для 4176×2784 на Nikon Z50 |
| [S202-STATUS-RU.md](workspace-2026-12-16/S202-STATUS-RU.md) | S202. Повторное использование памяти при записи 4176×2784 |
| [S203-STATUS-RU.md](workspace-2026-12-16/S203-STATUS-RU.md) | S203. Память Z50 и запись 4176×2784 в QEMU |
| [S204-STATUS-RU.md](workspace-2026-12-16/S204-STATUS-RU.md) | S204. Временная память 4176, Guard 30p и проверка 40p |
| [S205-STATUS-RU.md](workspace-2026-12-16/S205-STATUS-RU.md) | S205. Запись 4K40 и возврат из 4176×2784 в эмуляторе Z50 |
| [S206-STATUS-RU.md](workspace-2026-12-16/S206-STATUS-RU.md) | S206. Nikon Z50, длинная запись и выход из Open Gate |
| [S207-STATUS-RU.md](workspace-2026-12-16/S207-STATUS-RU.md) | S207. Второй дубль в одной сессии Nikon Z50 |
| [S208-STATUS-RU.md](workspace-2026-12-16/S208-STATUS-RU.md) | S208. Запись на Nikon Z50, V2.60 с USBW 148 |
| [S209-STATUS-RU.md](workspace-2026-12-16/S209-STATUS-RU.md) | S209. Буферы Z50 и скорость карты |
| [S210-STATUS-RU.md](workspace-2026-12-16/S210-STATUS-RU.md) | S210. Управление битрейтом на физической Nikon Z50 |
| [S211-STATUS-RU.md](workspace-2026-12-16/S211-STATUS-RU.md) | S211. Частота H.264 и выбор размера при STOP на Z50 |
| [S212-STATUS-RU.md](workspace-2026-12-16/S212-STATUS-RU.md) | S212. Nikon Z50 C2.60 WI. Проверка управления блоками и размера MOV |
| [S213-STATUS-RU.md](workspace-2026-12-16/S213-STATUS-RU.md) | S213. Z50, проверка настроек H.264, очередей и тактов |

<a id="s214"></a>
## Этапы S214–S230: тайминги 4176/UHD 40p и 4096

повторы кадров, ожидание Y/UV, замеры штатного 4K30, ранняя остановка 4096×2560

| Документ | Заголовок |
|---|---|
| [S214-STATUS-RU.md](workspace-2026-12-16/S214-STATUS-RU.md) | S214. Z50 — зависание 4176×2784 25p до завершения REC |
| [S215-STATUS-RU.md](workspace-2026-12-16/S215-STATUS-RU.md) | S215. Повторы кадров при отставании обработки 4176×2784 25p |
| [S216-STATUS-RU.md](workspace-2026-12-16/S216-STATUS-RU.md) | S216. Почему 4176×2784 теряет кадры при задержке обработки |
| [S217-STATUS-RU.md](workspace-2026-12-16/S217-STATUS-RU.md) | S217. Ожидание Y/UV и прогноз повторов в 4176×2784 25p и UHD 40p |
| [S218-STATUS-RU.md](workspace-2026-12-16/S218-STATUS-RU.md) | S218. Сколько времени стоит ожидание готовых кадров |
| [S219-STATUS-RU.md](workspace-2026-12-16/S219-STATUS-RU.md) | S219. Два измерения штатного 4K30 на физической Z50 |
| [S220-STATUS-RU.md](workspace-2026-12-16/S220-STATUS-RU.md) | S220. Проверка списка сеток для UHD 40p |
| [S221-STATUS-RU.md](workspace-2026-12-16/S221-STATUS-RU.md) | S221. Повторная запись 4176×2784 25p и UHD 40p |
| [S222-STATUS-RU.md](workspace-2026-12-16/S222-STATUS-RU.md) | S222. Повторный REC и возврат кадров на Nikon Z50 |
| [S223-STATUS-RU.md](workspace-2026-12-16/S223-STATUS-RU.md) | S223. Проверка ширины 4176 и уровня AVC |
| [S224-STATUS-RU.md](workspace-2026-12-16/S224-STATUS-RU.md) | S224. Запись 4176×2176 и 4176×1984 в QEMU |
| [S225-STATUS-RU.md](workspace-2026-12-16/S225-STATUS-RU.md) | S225. Повторный старт 4176 и возврат буферов |
| [S229-STATUS-RU.md](workspace-2026-12-16/S229-STATUS-RU.md) | S229. Состояние Z50 после DSC_0049 |
| [S230-STATUS-RU.md](workspace-2026-12-16/S230-STATUS-RU.md) | S230. Z50 WT, досрочная остановка 4096×2560 25p |

<a id="tz"></a>
## ТЗ и история версий эмулятора

технические задания v2…v10, v10/v11, проверки

| Документ | Заголовок |
|---|---|
| [DIAG-S28-RU.md](workspace-2026-12-16/docs/research/DIAG-S28-RU.md) | Z50: разбор карты S27 и логгер временных рядов S28, 31.10.2026 |
| [EMULATOR-TZ-RU.md](workspace-2026-12-16/docs/research/EMULATOR-TZ-RU.md) | ТЗ v2: эмулятор Nikon Z50 (EXPEED 6, C2.60) — сделано, не сделано, правила приёмки |
| [EMULATOR-TZ-v10-RU.md](workspace-2026-12-16/docs/research/EMULATOR-TZ-v10-RU.md) | ТЗ v10: эмулятор, отладчик и что ещё не сделано (2026-11-02) |
| [EMULATOR-TZ-v6-RU.md](workspace-2026-12-16/docs/research/EMULATOR-TZ-v6-RU.md) | ТЗ v6: эмулятор Nikon Z50 (EXPEED 6, C2.60) — что работает, чего нет, что сделать |
| [EMULATOR-TZ-v9-RU.md](workspace-2026-12-16/docs/research/EMULATOR-TZ-v9-RU.md) | ТЗ v9: эмулятор Nikon Z50 (EXPEED 6, C2.60): что не доделано и что сделать |
| [S130-TZ-RU.md](workspace-2026-12-16/docs/research/S130-TZ-RU.md) | S130 — ТЗ: 100 % матрицы, 3:2, квадратный пиксель в файле, без гребёнки и без пост-ресайза |
| [S79-CAMERA-RU.md](workspace-2026-12-16/docs/S79-CAMERA-RU.md) | S79 на камере, 03.11.2026 |
| [TZ-EMULATOR-v2-history-RU.md](workspace-2026-12-16/docs/TZ-EMULATOR-v2-history-RU.md) | ТЗ v2: эмулятор Nikon Z50 (EXPEED 6, C2.60) — сделано, не сделано, правила приёмки |
| [TZ-EMULATOR-v6-history-RU.md](workspace-2026-12-16/docs/TZ-EMULATOR-v6-history-RU.md) | ТЗ v6: эмулятор Nikon Z50 (EXPEED 6, C2.60) — что работает, чего нет, что сделать |
| [TZ-S109-RU.md](workspace-2026-12-16/docs/TZ-S109-RU.md) | ТЗ: что доделать в прошивке и эмуляторе после S108 |
| [TZ-S121-RU.md](workspace-2026-12-16/docs/TZ-S121-RU.md) | ТЗ на S121: настоящий 4K Open Gate 3:2 с квадратным пикселем (3248×2160 / 3280×2160) без сеток, без правой полосы на LCD и с рабочим плеерем |
| [V10-INTEGRATION-REVIEW-RU.md](workspace-2026-12-16/docs/V10-INTEGRATION-REVIEW-RU.md) | Проверка и объединение обновления v10 |
| [V11-CAMERA-AND-S78-RU.md](workspace-2026-12-16/docs/V11-CAMERA-AND-S78-RU.md) | Измерения Z50 и диагностическая S78, 03.11.2026 |
| [VERIFICATION-LOCAL-V10-RU.md](workspace-2026-12-16/docs/VERIFICATION-LOCAL-V10-RU.md) | Результаты локальной проверки v10 |

<a id="fw"></a>
## Устройство прошивки и видеотракта

атлас EG, ОС T-Kernel, видеотракт, IMP, руководство по модификации, чертёж реконструкции

| Документ | Заголовок |
|---|---|
| [FIRMWARE-AND-EMULATOR-RU.md](workspace-2026-12-16/docs/FIRMWARE-AND-EMULATOR-RU.md) | Прошивка и видеотракт Nikon Z50 C2.60 |
| [INDEX.md](workspace-2026-12-16/docs/firmware-atlas/INDEX.md) | Атлас исследуемого кода Nikon Z50 |
| [IMP-2000-INVESTIGATION-RU.md](workspace-2026-12-16/docs/IMP-2000-INVESTIGATION-RU.md) | IMP status 0x2000: разбор после S78 |
| [POWER-INPUT-SENSOR-RU.md](workspace-2026-12-16/docs/POWER-INPUT-SENSOR-RU.md) | Почему штатный Z50 выбирает переход питания 2 → 3 |
| [EG-ATLAS-RU.md](workspace-2026-12-16/docs/research/EG-ATLAS-RU.md) | Атлас прошивки EG (функции, вызовы, таблицы, константы) |
| [GRID-ANALYSIS-RU.md](workspace-2026-12-16/docs/research/GRID-ANALYSIS-RU.md) | Сетка ~28 строк в S122: где она рождается (анализ 08.11.2026, без камеры) |
| [slot-map-step28.md](workspace-2026-12-16/docs/research/slot-map-step28.md) | Карта слотов-одноразок и обёрток op'ов CaptureService (шаг 28, blueprint) |
| [TKERNEL-RU.md](workspace-2026-12-16/docs/research/TKERNEL-RU.md) | ОС камеры: SMP T-Kernel и чем она полезна (31.10.2026) |
| [TKERNEL-S27-RU.md](workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md) | Z50: исправление фонового логгера и проверка ядра, 31.10.2026 |
| [Z50-FIRMWARE-MANUAL-RU.md](workspace-2026-12-16/docs/research/Z50-FIRMWARE-MANUAL-RU.md) | Руководство по исследованию и модификации Nikon Z50 C2.60 |
| [Z50-RECONSTRUCTION-BLUEPRINT-RU.md](workspace-2026-12-16/docs/research/Z50-RECONSTRUCTION-BLUEPRINT-RU.md) | Nikon Z50 C2.60: устройство прошивки и ОС — суммаризация как инструкция реконструкции |
| [INDEX.md](workspace-2026-12-16/docs/tkernel-library/INDEX.md) | Архивная библиотека T-Kernel для исследования Z50 |

<a id="og"></a>
## Open Gate: исследования S109–S143

сессии, ТЗ S121, сводка опытов S1–S108, дорожная карта open gate

| Документ | Заголовок |
|---|---|
| [EXPERIMENTS-S1-S108-RU.md](workspace-2026-12-16/docs/EXPERIMENTS-S1-S108-RU.md) | Nikon Z50 open gate: сводка опытов S1–S108 |
| [OPEN-GATE-ROADMAP-RU.md](workspace-2026-12-16/docs/OPEN-GATE-ROADMAP-RU.md) | Open gate и условия проверки результата |
| [OPEN-GATE-STATUS-20261104-RU.md](workspace-2026-12-16/docs/OPEN-GATE-STATUS-20261104-RU.md) | Open gate Z50: установленное и неизвестное, 04.11.2026 |
| [OPEN-GATE-DOCUMENT-20261104-RU.md](workspace-2026-12-16/docs/research/OPEN-GATE-DOCUMENT-20261104-RU.md) | Разбор документа «Режим Open Gate в Nikon», 04.11.2026 |
| [OPEN-GATE-REPOS-REVIEW-RU.md](workspace-2026-12-16/docs/research/OPEN-GATE-REPOS-REVIEW-RU.md) | Open gate в чужих проектах: что применимо к Z50 (01.11.2026) |
| [OPEN-GATE-RU.md](workspace-2026-12-16/docs/research/OPEN-GATE-RU.md) | Nikon Z50: карта кода и путь к open gate |
| [OPEN-GATE-S16-RU.md](workspace-2026-12-16/docs/research/OPEN-GATE-S16-RU.md) | Open gate: S15 и S16-r1, 31.10.2026 |
| [S109-SESSION-RU.md](workspace-2026-12-16/docs/research/S109-SESSION-RU.md) | Сессия S109: эмулятор по ТЗ-S109 без камеры, 05.11.2026 |
| [S110-SESSION-RU.md](workspace-2026-12-16/docs/research/S110-SESSION-RU.md) | Сессия S110: закрытие нереализованного в эмуляторе по плану ЭМ-0…ЭМ-8 |
| [S111-SESSION-RU.md](workspace-2026-12-16/docs/research/S111-SESSION-RU.md) | Сессия S111: от эмулятора до open-gate (2026-11-06, без камеры) |
| [S112-SESSION-RU.md](workspace-2026-12-16/docs/research/S112-SESSION-RU.md) | Сессия S112 (07.11.2026): прорыв карты LV — блокер StartLV найден до инструкции |
| [S119-SESSION-RU.md](workspace-2026-12-16/docs/research/S119-SESSION-RU.md) | S119 сессия (2026-11-08): вскрытие зависания S118 на камере, фикс эмулятора и починка просмотра П4 |
| [S120-SESSION-RU.md](workspace-2026-12-16/docs/research/S120-SESSION-RU.md) | Сессия S120 (08.11.2026): устранение правой полосы глюков на LCD, сетки П2 и фиолетовой шапки П4 |
| [S122-CAMERA-RU.md](workspace-2026-12-16/docs/research/S122-CAMERA-RU.md) | S122–S124: камера по USB (08.11.2026) |
| [S122-SESSION-RU.md](workspace-2026-12-16/docs/research/S122-SESSION-RU.md) | Сессия S122 (08.11.2026): разбор S121-линейки и сборка S122 |
| [S122-SUMMARY-RU.md](workspace-2026-12-16/docs/research/S122-SUMMARY-RU.md) | Итог сессии 08.11.2026: open gate 3:2 на Z50 — что удалось, что нет, что понятно |
| [S125-RESEARCH-RU.md](workspace-2026-12-16/docs/research/S125-RESEARCH-RU.md) | S125: аудит эмулятора и прошивки Z50 — пробелы, гипотезы, план фиксов |
| [S126-RU.md](workspace-2026-12-16/docs/research/S126-RU.md) | S126: проверка выводов S125, исправления клиента и эмулятора, сборка S126 |
| [S127-RU.md](workspace-2026-12-16/docs/research/S127-RU.md) | S127 / S128: замер S126 на камере и путь к полной матрице |
| [S131-FULL-SENSOR-DISPLAY-EMULATION-AUDIT-RU.md](workspace-2026-12-16/docs/research/S131-FULL-SENSOR-DISPLAY-EMULATION-AUDIT-RU.md) | S131: полный захват, увеличение разрешения, экран и эмуляция без камеры |
| [S131-RU.md](workspace-2026-12-16/docs/research/S131-RU.md) | S131: проверка выводов S130 и исправление вертикальных полос S128 |
| [S132-IMPLEMENTATION-STATUS-RU.md](workspace-2026-12-16/docs/research/S132-IMPLEMENTATION-STATUS-RU.md) | S132: фактическое состояние реализации |
| [S133-RU.md](workspace-2026-12-16/docs/research/S133-RU.md) | S133: исправление жизненного цикла экранного масштаба |
| [S134-RU.md](workspace-2026-12-16/docs/research/S134-RU.md) | S134: просмотр 3216×2160 на камере и полный экран при записи |
| [S135-RU.md](workspace-2026-12-16/docs/research/S135-RU.md) | S135: выбор «Open Gate / обычный 4K» в меню, полоса при остановке, предпросмотр |
| [S136-RU.md](workspace-2026-12-16/docs/research/S136-RU.md) | S136: Open Gate в меню размера кадра, по умолчанию обычный 4K |
| [S138-RU.md](workspace-2026-12-16/docs/research/S138-RU.md) | S137 и S138: значки строк Open Gate, загрузчик приложений, «Змейка» |
| [S139-RU.md](workspace-2026-12-16/docs/research/S139-RU.md) | S139: предпросмотр после остановки записи |
| [S143-RU.md](workspace-2026-12-16/docs/research/S143-RU.md) | S143 — картинки ролика Open Gate без правой полосы |
| [SESSION-FINAL-RU.md](workspace-2026-12-16/docs/research/SESSION-FINAL-RU.md) | Итог сессии: путь к open gate — что сделано и что осталось |

<a id="usb"></a>
## USB/PTP-отладчик

отладка по USB, живые параметры тракта

| Документ | Заголовок |
|---|---|
| [PTP-DEBUGGER-RU.md](workspace-2026-12-16/docs/research/PTP-DEBUGGER-RU.md) | USB-отладчик Nikon Z50 через PTP — находки и план (02.11.2026) |
| [PTP-GITHUB-REVIEW-RU.md](workspace-2026-12-16/docs/research/PTP-GITHUB-REVIEW-RU.md) | Обзор GitHub «Ptp nikon» для USB-отладчика Z50 (02.11.2026) |
| [USB-DEBUG-PLAN-RU.md](workspace-2026-12-16/docs/research/USB-DEBUG-PLAN-RU.md) | Отладочная прошивка по USB: что есть, чего не хватает, порядок (02.11.2026) |
| [USB-S70R-CAMERA-RU.md](workspace-2026-12-16/docs/research/USB-S70R-CAMERA-RU.md) | S70R на камере: живое чтение видеотракта по USB (02.11.2026) |
| [USB-LIVE-PARAMS-PLAN-RU.md](workspace-2026-12-16/docs/USB-LIVE-PARAMS-PLAN-RU.md) | Универсальная видеосборка: параметры тракта по USB без перепрошивки (проект) |

<a id="apps"></a>
## Приложения, звук, Bluetooth

платформа NKA, звуковой стек, BT-геймпад

| Документ | Заголовок |
|---|---|
| [APPS-PLATFORM-RU.md](workspace-2026-12-16/docs/research/APPS-PLATFORM-RU.md) | Приложения на Nikon Z50 (C2.60): как это устроено и как писать свои |
| [AUDIO-STACK-RU.md](workspace-2026-12-16/docs/research/AUDIO-STACK-RU.md) | Звук в Nikon Z50 C2.60: что найдено (2026-11-12, дополнено 2026-11-13) |
| [BT-GAMEPAD-RU.md](workspace-2026-12-16/docs/research/BT-GAMEPAD-RU.md) | S145 — Bluetooth-геймпад для NES.NKA (HID-хост в ARM926, без перепрошивки) |

<a id="ext"></a>
## Внешние источники и обзоры

GitHub-поиск, чужие проекты, docx-документы, firewere, Ghidra

| Документ | Заголовок |
|---|---|
| [AGENTS.md](workspace-2026-12-16/AGENTS.md) | Nikon Z50 research workflow |
| [AGENTS.md](workspace-2026-12-16/docs/AGENTS.md) | Nikon Z50 research workflow |
| [DOCX-REVIEW-RU.md](workspace-2026-12-16/docs/DOCX-REVIEW-RU.md) | Что дают два документа для эмулятора Z50 |
| [NOTICE.md](workspace-2026-12-16/docs/NOTICE.md) | Attribution |
| [EXPEED6-DOCS-NIKONPATCH-REVIEW-RU.md](workspace-2026-12-16/docs/research/EXPEED6-DOCS-NIKONPATCH-REVIEW-RU.md) | Обзор: «Возможности камер с EXPEED 6», «Архитектура и модификация прошивок камер», nikon-patch |
| [FIREWERE-SIBLING-RU.md](workspace-2026-12-16/docs/research/FIREWERE-SIBLING-RU.md) | Родственный проект firewere: что принято, что проверено, что нет |
| [GHIDRA-SERVER-RU.md](workspace-2026-12-16/docs/research/GHIDRA-SERVER-RU.md) | Полный анализ EG в Ghidra на арендованном сервере |
| [GITHUB-NIKON-20261104-P1-5-RU.md](workspace-2026-12-16/docs/research/GITHUB-NIKON-20261104-P1-5-RU.md) | GitHub «Nikon», сортировка по обновлению, страницы 1–5 (04.11.2026) |
| [GITHUB-NIKON-SEARCH-P1-7-RU.md](workspace-2026-12-16/docs/research/GITHUB-NIKON-SEARCH-P1-7-RU.md) | GitHub: поиск «nikon», сортировка по обновлению, страницы 1–7 (2026-11-02) |
| [GITHUB-NIKON-UPDATES-20261104-RU.md](workspace-2026-12-16/docs/research/GITHUB-NIKON-UPDATES-20261104-RU.md) | GitHub «nikon»: обновления, страницы 1–6 (04.11.2026) |
| [HW-ARCH-DOC-REVIEW-RU.md](workspace-2026-12-16/docs/research/HW-ARCH-DOC-REVIEW-RU.md) | Разбор «Аппаратная Архитектура Nikon Z50.docx» (01.11.2026) |
| [MOD-ECOSYSTEM-DOC-REVIEW-RU.md](workspace-2026-12-16/docs/research/MOD-ECOSYSTEM-DOC-REVIEW-RU.md) | Разбор «Модификация прошивок и эмуляторы камер.docx» (01.11.2026) |
| [NIKON-DEV-NOTES-RU.md](workspace-2026-12-16/docs/research/NIKON-DEV-NOTES-RU.md) | Заметки: «Разработка и модификация прошивок Nikon» и NikonFirmwarePatch (31.10.2026) |
| [NIKON-FIRMWARE-TOOLS-REVIEW-RU.md](workspace-2026-12-16/docs/research/NIKON-FIRMWARE-TOOLS-REVIEW-RU.md) | simeonpilgrim/nikon-firmware-tools — что полезно для Z50 (02.11.2026) |
