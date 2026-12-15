# S181. Nikon Z 50 C2.60 WI, отладка через PTP, карта и FTZ

12 декабря 2026 года. Продолжение [S180](S180-STATUS-RU.md). При чтении физической камеры использовались GetStorageIDs, GetStorageInfo, свойства PTP и чтение через монитор S70R. Команды записи видео, смены настроек и обновления на камеру не отправлялись.

## Сравнение с картой и без доступного носителя

| Измерение | Ранний замер | Повтор с картой |
|---|---:|---:|
| Идентификатор хранилища PTP | 0x10000 | 0x10001 |
| Разрешение карты 0xc18e70c0 | 0 | 1 |
| Состояние карты 0xc18e70c4 | 1 | 0 |
| Номер режима | 25 | 25 |
| Незавершённые задания в 12 отсчётах | 5–6 | 5 |
| Продвижение номеров кадров | 113 | 99 |

[Ранний ответ PTP](hardware-evidence/camera/s180-identify.json) показывает, что носитель был недоступен. Физическое отсутствие карты и временная недоступность по этим данным не различаются. В [повторном измерении](hardware-evidence/camera/s181-storage.json) 63 831 015 424 байта всего и 60 770 484 224 байта свободно. Поле 0xc288fd2c содержит 3 317 000 мс, то есть 55 мин 17 с. Это оценка свободного места. Длина непрерывной записи не проверена. Значение доступа PTP относится к операциям хоста.

[Пять свойств PTP](hardware-evidence/camera/s181-card-props.json) 0xd1a6, 0xd1a2, 0xd0a0, 0xd0a4 и 0xd1f0 совпали с [показаниями до записи S177](hardware-evidence/camera/s177-usb/rec-061525/before.json). Значение 0xd0a4 в тот момент равно 0x4000. Во время [прежней записи](hardware-evidence/camera/s177-usb/rec-061525/record.json) оно было 0x400. Для REC нужны и дальнейшие переходы.

В [новом эталоне](hardware-evidence/camera/s181-with-card.json) 12 замеров, служба 9, захват 2, готовность 3, очередь и блокировка нулевые. Счётчики прихода и обработки событий равны нулю во всех 12 замерах. Теперь сравнения S180 и S181 используют этот файл по умолчанию. Предыдущие отчёты сохранены с их исходным эталоном. В [s178_ui.py](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s178_ui.py) параметр --wait-card требует готовности Live View и сочетания 1/0 по карте до нажатия клавиш.

## Одинаковые чтения на камере и в QEMU

[До изменения FTZ](reports/s181-evidence/autonomous.json) QEMU прошёл 221 номер кадра, счётчик незавершённых заданий вырос с 85 до 306. [Сравнение с картой](reports/s181-evidence/buffers-with-card.json) подтверждает тот же дисбаланс, что и ранний замер. В этом старом прогоне QEMU состояние карты 0x800, разрешение 0. Он не годится для вывода о доступности REC.

[Виртуальный PTP](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s181_ptp.py) читает из таблицы WI указатель на обработчик 0x94FD. После сохранения автономной трассы в одноразовом QEMU отправляет 30 запросов FEE2 к тем же 39 полям, что [USB-скрипт](tools/z50_usb/s179_display.py). На 0x1041998a каждое из четырёх слов ответа совпало с памятью в момент останова. [Журнал вызовов](reports/s181-evidence/session.json) подтверждает возврат и восстановление контекста всех 30 вызовов. Реального USB-контроллера в этой проверке нет. Возврат отправителя заменён в памяти одноразового эмулятора. Файлы прошивки не менялись. Совпадение [30 ответов](reports/s181-evidence/ptp.json) с отладчиком проверяет чтение внутри QEMU. [Сравнение с камерой](reports/s181-evidence/comparison-with-card.json) отдельно показывает расхождения.

## Объектив

На [раннем снимке WI](reports/s181-evidence/last-observed.png) видно предупреждение fEE. [Модель FTZ](emulator/models/nikon-z50-lens.h) теперь воспроизводит измеренные ответы 70:40, 70:41, 70:28, 70:C2, 70:E7 и 70:EA. [Серия с пятью ответами](hardware-evidence/camera/s181-lens70-valid.json) и [дополнительный замер](hardware-evidence/camera/s181-lens70-extra.json) использованы в тесте. После первых пяти ответов прошивка запросила 70:EA, в [журнале](reports/s181-evidence/ftz-initial.log) 121 отказ. Этот промежуточный прогон остановлен. Исправлено разделение запроса на 8 байт и ответа на 6 байт. [Повторный замер шести ответов](hardware-evidence/camera/s181-lens70-six.json) показывает, что 70:28 иногда приходится читать несколько раз из-за обновления буфера. Маркер 0x55 и контрольная сумма проверяются. 70:28 и 70:C2 меняются. Текущая модель использует статический снимок, управление мотором и диафрагмой FTZ полностью не воспроизведено.

## Повторение

Из Z:\proshivka следующие команды проверяют сохранённые данные и воспроизводят тест в одноразовом QEMU. Для новых запусков укажите новые папки вывода и существующий виртуальный образ FAT32 на 4 ГиБ.

```powershell
python -B open+lut/s174-tools/s181_compare.py emulator/reports/s181-evidence/ptp.json
python -B open+lut/s174-tools/s180_buffers.py emulator/reports/s181-evidence/autonomous.json
python -B -u open+lut/s174-tools/s174_trace.py "$env:TEMP/s174/s179-32k.img" "$env:TEMP/s174/s181-new" --seconds 300 --compact --lv-diagnostics --device Z50_PPC_FRAME_EDGE=1 --virtual-lens --mode-dial M --og-chart --attach-ms 25000 --device Z50_MVD_MODEL=1 --device Z50_PPC_DRAIN_MODEL=1 --device Z50_PPC_PAIR_TG=1 --device Z50_PPC_STREAM_PERIOD_NS=66666668 --device Z50_IIP_FE_SYNC=1 --device Z50_EXMCU_HOLD_MS=250 --wi --device Z50_LENS_PROFILE=ftz --free --wi-ptp-after
python -B -u open+lut/s174-tools/s178_ui.py "$env:TEMP/s174/s179-32k.img" emulator/reports/s181-evidence/ui-card-repeat --wi --ftz --wait-card --mcu --attach-ms 25000 --og-chart --device Z50_MVD_MODEL=1 --device Z50_PPC_DRAIN_MODEL=1 --device Z50_PPC_PAIR_TG=1 --device Z50_PPC_STREAM_PERIOD_NS=66666668 --device Z50_IIP_FE_SYNC=1 --device Z50_EXMCU_HOLD_MS=250 --ffmpeg C:/tmp/z50-r76-build/r96-test-tools/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe --key-seconds 22 --keys rec rec menu down
```

Подключённая по USB камера требуется только для [проверки носителя](tools/z50_usb/s181_storage.py), [чтения кольцевых буферов FTZ](tools/z50_usb/s181_lens70.py) и [состояния Live View](tools/z50_usb/s179_display.py). Каждая команда принимает путь нового JSON-файла.

## Результат повторной проверки с виртуальной картой

В [последнем прогоне](reports/s181-evidence/ui-card/ui.json) QEMU 10.2.4 с SHA-256 7629fa0bb085d9697f7b67ca444079ffcc889746b287f7de3ed8debf8a9c524d отработал 100 интервалов по 3 с с WI, FTZ и копией FAT32 на 4 ГиБ. [Экран](reports/s181-evidence/ui-card/00-boot.png) показывает M, AF-F, 1080p60, F1.8 и остаток 17m18s. Предупреждение fEE исчезло. В журнале (`reports/s181-evidence/ui-card/lens-startup.log`) есть успешные 70:EA. За весь прогон ноль отказов объектива. Прошивка создала NIKON001.DSC и каталоги DCIM, NIKON и NIKON/Z_50. Разрешение карты 1, состояние 0, остаток 1 038 000 мс.

Служба 9, захват 2, готовность 1, блокировка 1, очередь 1. Незавершённых заданий 247, входных событий 237, выходных 711. Кнопки не отправлялись из-за неполной готовности. В [более раннем тесте S179](reports/s179-evidence/ui32hold/ui.json) при разрешённой карте два REC не дали MOV. Нужна проверка выдачи первого рабочего задания в 0x100b1f4c и события 0x041a0040 для нового профиля. Отдельно проверить режим 24 против 25 на камере. Синтетическая таблица под интерфейсом не доказывает прохождение пикселей через ISP. Проверка Open Gate по записанному ролику ещё недоступна.

Пройдено 87 тестов. [65 тестов эмулятора](reports/s181-evidence/tests.log), [20 тестов трасс и UI](reports/s181-evidence/ui-tests.log), [два теста повторения USB-замеров](reports/s181-evidence/usb-tests.log).
