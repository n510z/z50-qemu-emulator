# S183. Nikon Z 50 C2.60 WI, проверка REC с доступной картой

12 декабря 2026 года. Продолжение [S182](S182-STATUS-RU.md).

## Запуск окна

Из корня Z:\proshivka в PowerShell

```powershell
.\emulator\run-live-camera.ps1 -FtzLiveView
```

[Запуск](run-live-camera.ps1) выбирает EG1630WI, M, видео, FTZ, согласованные такты FE и режим Z50_IIP_ROW_INPUT. Для него выключена модель LUT дисплея. Без -SaveCard используется временная записываемая копия виртуальной FAT32 на 4 ГиБ. Параметр -SaveCard с именем нового файла сохраняет прежний механизм фиксации снимка. Другие профили остались прежними. По умолчанию в окне используется синтетическое видео. Для того же источника OG1, что в прогонах, можно добавить `-VideoFile .\emulator\reports\s182-evidence\ui-rec\og-input`.

Индикаторы S15 9, Cap 2, Ready 3, Lock 0 и SD OK позволяют пробовать клавиши. Время запуска меняется от прогона к прогону. [Меню в S182](reports/s182-evidence/s182-next-last-observed.png) отрисовывается прошивкой, но при повторе переход может зависнуть. Фон Live View проходит через мост LCD и не измеряет охват сенсора. Устойчивую запись не подтверждали.

## Проверка кнопок и карты

Два старых запуска прервались до финального осмотра образа. Восстановлены [состояние после первого REC](reports/s182-evidence/ui-rec/ui.json) и [содержимое его FAT](reports/s182-evidence/ui-rec/ui-rec-recovered.json). [Другой образ](reports/s182-evidence/ui-rec/s182-fat-recovered.json) оставался пустым. Обе временные копии освобождены после осмотра.

В [полном повторе](reports/s183-evidence/s183-card/check.json) нажатия REC отправлены при 1/0 по карте. В обработчике 0x102ffc28 дважды пришёл код 0x1e, затем 0 при отпускании. Нулевой R0 в этой точке означает переход к следующим проверкам. Наблюдались [экран перед нажатием](reports/s183-evidence/s183-card/key-01.png) и [рамка фокусировки](reports/s183-evidence/s183-card/key-03.png). Подготовка оставалась нулевой. В журнале 0 запусков H.264 и 0 кадров DMA. На карте NIKON001.DSC и три каталога, без MOV и MP4. К концу осталось 860 заданий. В этом запуске точка ready_b не включалась. Для новых запусков --iip-jobs автоматически включает наблюдение ready_b и двух проверок SDES. В [отдельном прогоне](reports/s183-evidence/s183-branch/check.json) очередь не опустела при готовности, клавиши не отправлялись.

Кнопка проверена по измерениям физического MCU (`../firewere/docs/KEYMAP-Z50-RU.md`). Смещение 0x11 в исходном пакете и 0x1e в диспетчере относятся к разным стадиям обработки. В таблице WI 0x1065c71c маска 0x2000 соответствует 0x1e. Утверждение, что 0x10337dc0 обязательно вызывается при REC, не подтверждается. В 0x102ff92c для кода 0x1e выбрана ветка 0x102ffa40.

## Сравнение с подключённой Z 50

[Три чтения](hardware-evidence/camera/s183-rec.json) S70R в видеорежиме по USB. Номер кадра 147524 → 147543. Незавершённых заданий 5, счётчики событий 0, режим 25, карта 1/0. Поле 0xc20210ec равно 1, слова 0xc24e0e2c и 0xc24e0e30 равны 0. Для повтора с новым именем файла — `python -B emulator/tools/z50_usb/s179_display.py <новый-файл.json> --rec-path --samples 3`. Физической камере не давались команды съёмки или смены настроек.

Для сопоставления аппаратных моделей проверен [qemu-expeed 663416a](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_iip.c#L151-L185). В этой реализации адреса для H.264 обрабатываются отдельно. [Сам проект](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/README.md#L56) отмечает проблему пустых кадров. Наличие файла само по себе недостаточно для проверки Open Gate.


## Путь REC в WI

В [диагностическом прогоне](reports/s183-evidence/s183-gate/check.json) для подачи клавиш разрешена очередь из одного сообщения. На критерий готовности это не влияет, строгая проверка Live View не пройдена. Оба REC дошли до 0x102ffc28. В 0x102ffc28, 0x102ffc3c и 0x102ffcb8 R0 был 0. В 0x10337d96 R0 был 1, переход на 0x10337dae минует частную ветку назначения 0x19. В 0x10337940, 0x10337db4 и 0x102ffcc6 результат 0. Все девять наблюдаемых полей при входе в обработчик совпадают с USB. Это не доказывает, что 0x19 нужен для записи. Следует проверить обработку по умолчанию и связь с переходом режима 24 → 25, без подмены настроек. В тракте захвата к концу 749 незавершённых заданий, значения счётчиков со знаком −32 и −96, подготовка 0, на FAT нет видео. Эту конфигурацию нельзя использовать для оценки качества Open Gate.

В двух дополнительных опытах s183-rec и s183-dispatch служба 15 оставалась в состоянии 0, запуски остановлены до нажатий клавиш. Для повторов добавлен --boot-timeout, сохраняющий результаты при отсутствии старта. [Анализатор](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s183_rec.py) сопоставляет путь нажатий с данными USB, [трассировщик](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s174_trace.py) сохраняет результат осмотра FAT с --sd-copy. Повтор из корня проекта

```powershell
python -B open+lut/s174-tools/s183_rec.py emulator/reports/s183-evidence/s183-gate
python -B -u open+lut/s174-tools/s174_trace.py "$env:TEMP/s174/s179-32k.img" "$env:TEMP/s174/s183-$(Get-Date -Format yyyyMMddHHmmss)" --seconds 260 --compact --lv-diagnostics --device Z50_PPC_FRAME_EDGE=1 --virtual-lens --mode-dial M --og-chart --attach-ms 25000 --device Z50_MVD_MODEL=1 --device Z50_PPC_DRAIN_MODEL=1 --device Z50_PPC_PAIR_TG=1 --device Z50_PPC_STREAM_PERIOD_NS=66666668 --device Z50_IIP_FE_SYNC=1 --device Z50_EXMCU_HOLD_MS=250 --wi --device Z50_LENS_PROFILE=ftz --device Z50_IIP_ROW_INPUT=1 --iip-jobs --point 0x100ad52e --point 0x100ad5c0 --point 0x100ad5ea --point 0x100b226a --point 0x100b227a --point 0x100b2290 --point 0x1020a432 --point 0x1020a3bc --point 0x100aeaac --ready-key rec --ready-key rec --ready-key menu --ready-queue-limit 1 --point 0x1010d63c --point 0x100be838 --ready-point 0x102f17d0 --ready-point 0x102ffc28 --sd-copy --require-card --point 0x100b1fa8 --point 0x100b1fb6 --point 0x1020a444 --after-output-seconds 56 --point 0x102098b8 --point 0x100af5e8 --point 0x100af4f0 --point 0x100aee10 --ready-point 0x102ffc3c --ready-point 0x102ffcb8 --ready-point 0x10337d96 --ready-point 0x10337da0 --ready-point 0x10337940 --ready-point 0x102ffcc6 --ready-point 0x10337db4 --ready-point 0x10336d80 --ready-point 0x10336d84 --ready-point 0x10336d48 --boot-timeout 65
```

[70 тестов эмулятора и USB](reports/s183-evidence/tests.log) и [28 тестов трасс и FAT](reports/s183-evidence/trace-tests.log) прошли. Новый параметр PowerShell прошёл синтаксическую проверку. Для теста запуска окна Tk и сессия QEMU заменены тестовыми объектами, проверены параметры и удаление временной карты при нормальном выходе и сбое. Полные прогоны QEMU выполнены через скрипты трассировки.
