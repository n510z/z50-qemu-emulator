# Обзор GitHub «Ptp nikon» для USB-отладчика Z50 (02.11.2026)

[English version](ptp-github-review.md)

> Архивный документ. Первоисточник: Z:\proshivka\emulator\docs\research\PTP-GITHUB-REVIEW-RU.md.


Просмотрены все 25 репозиториев поиска `Ptp nikon` (3 страницы). Все проекты работают со
стороны ПК или телефона (управляют камерой), ни один не меняет прошивку. Поэтому они не
показывают внутренний диспетчер PTP в EG, но дают три вещи: способ отправить любую
команду из Windows, карту занятых кодов Nikon и проверенные на Z30 детали.

## Полезные

| Репозиторий | Что берём |
|---|---|
| Ekrynox/Nikon-Ekrynox-SDK (C++/C#, MIT) | Отправка любой PTP-команды через **WPD** в Windows без своего драйвера, все три фазы: без данных (`WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITHOUT_DATA_PHASE`), чтение с камеры (`..._WITH_DATA_TO_READ` → `READ_DATA` → `END_DATA_TRANSFER`), запись в камеру (`..._WITH_DATA_TO_WRITE` → `WRITE_DATA` → `END_DATA_TRANSFER`). Ответ: `WPD_PROPERTY_MTP_EXT_RESPONSE_CODE` и `..._RESPONSE_PARAMS`. Полная таблица кодов Nikon (`NEK/nikon_enum.hpp`) |
| laoziocean-code/z-cloud-ai (Kotlin, MIT) | Проверено на **Z30** (EXPEED 6, VID 0x04B0, PID 0x0452): LV по PTP `0x9201/0x9203/0x9202`, `GetEvent 0x90C7`, запись в камеру `0x90CD`. Камера: «Настройки → USB» = **MTP/PTP**. Неизвестные коды (`0x90C5/0x90C6`) → `0x2005`. Внутренняя структура в прошивке (84 Б) не равна формату на проводе (614 Б) |
| dognotdog/ptpwebcam (Swift) | Живой просмотр Nikon по PTP на macOS — запасной образец формата кадра `0x9203` |
| laheller/ptplibrary (Java) | PTP/USB и PTP/IP для Canon и Nikon — ещё одна таблица кодов |

Остальные (импорт фото по Wi-Fi, управление D300/D70/D850, KeyMission 360 на Ambarella,
облачные SDK) для отладки прошивки Z50 не нужны.

## Коды Nikon и что из них следует

Заняты: `0x90C0–0x90CF`, `0x9200–0x920F`, `0x9400–0x9473`, `0x9801–0x9805`; в Z50 ещё
`0x9520–0x9533` (список Z50 `0x11df7140`). **Свободно `0x9FF0–0x9FFF`** — коды отладчика.

Z50 уже поддерживает (по её списку `0x11df7140`): `ChangeCameraMode 0x90C2`,
`GetEvent 0x90C7`, `StartLiveView 0x9201`, `EndLiveView 0x9202`, `GetLiveViewImage 0x9203`,
`StartMovieRecord 0x920A`, `EndMovieRecord 0x920B`, `GetLiveViewImageEx 0x9428`. События:
`MovieRecordInterrupted 0xC105`, `MovieRecordComplete 0xC108`, `MovieRecordStarted 0xC10A`,
`LiveViewStateChanged 0xC10C`. Коды ответа: `0x2001` OK, `0x2005` не поддерживается,
`0x2019` занято, `0xA00B` не в LV.

Значит, ещё **до** отладочной прошивки ПК может сам: перевести камеру в видео, начать
запись 4K, забрать кадр живого просмотра (розовый или нет), получить событие «запись
прервана», остановить запись. Это первый шаг: проверить канал ПК ↔ Z50 на рабочей S57,
без риска для камеры.

## Что это не даёт

Ни один проект не читает и не пишет память камеры: таких команд у Nikon штатно нет.
Для отладчика по-прежнему нужно в EG: диспетчер PTP (точка перехвата), API отправки
ответа и данных, проверка видеорежима (`state[0]==1`) перед записью и вызовом.
