# S211. Частота H.264 и выбор размера при STOP на Z50

13 декабря 2026. Анализ журналов, декодирование старых файлов и автономное исполнение фрагментов WI в Unicorn. Камеру не подключали к тесту, новых MOV с неё нет. Память проекта ([`../open+lut/10-Z50-EXPERIMENTS-MEMORY-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/project-state-2026-12-16/10-Z50-EXPERIMENTS-MEMORY-RU.md)) и указатель ([`../open+lut/11-Z50-STAGES-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/project-state-2026-12-16/11-Z50-STAGES-RU.md)).

## Что действительно можно менять у похожих кодировщиков

В публичном SDK M10V управление частотой именно H.264 существует. Старый разбор воспроизведения ([`../isledovania/2026-12-04-video-playback/d1-dec-sdk/REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-video-playback/d1-dec-sdk/REPORT-RU.md)) уже описал RIBCLK. Теперь проверен и путь записи в версии killsmm/m10v_mono cebff068.

1. [Таблица режимов](https://github.com/killsmm/m10v_mono/blob/cebff0686425b739bf63e87c911591ab30b03c1a/ca7_rtos/target/cpu_tkernel/basefw/include/fj_top.h#L615-L631) содержит 1 или 2 ядра, приблизительно 58, 117, 233, 350, 467 МГц и выключение. [Три активных профиля](https://github.com/killsmm/m10v_mono/blob/cebff0686425b739bf63e87c911591ab30b03c1a/ca7_rtos/target/cpu_tkernel/hostfw/user/src/clk.c#L76-L185) запрашивают максимальный вариант и два ядра. Это выбор предусмотренной частоты. Результата разгона сверх максимума здесь нет.
2. [top.c](https://github.com/killsmm/m10v_mono/blob/cebff0686425b739bf63e87c911591ab30b03c1a/ca7_rtos/target/cpu_tkernel/basefw/fj/system/src/top.c#L2614-L2629) разделяет настройку ядер, выбор частоты и остановку тактирования. [Установка частоты](https://github.com/killsmm/m10v_mono/blob/cebff0686425b739bf63e87c911591ab30b03c1a/ca7_rtos/target/cpu_tkernel/basefw/fj/system/src/top.c#L1868-L1893) использует CLKSEL12.RIBCLK и отдельный CLKSTOP8.RIBCK. HEVENC относится к другому блоку.
3. [Путь записи H.264](https://github.com/killsmm/m10v_mono/blob/cebff0686425b739bf63e87c911591ab30b03c1a/ca7_rtos/target/cpu_tkernel/basefw/fj/movie/h264/src/h264_encode.c#L1674-L1785) читает режим ядер и передаёт его в H264_Ribery_Initialize с H264_MODE_ENCODE. [Мост кодека](https://github.com/killsmm/m10v_mono/blob/cebff0686425b739bf63e87c911591ab30b03c1a/ca7_rtos/target/cpu_tkernel/basefw/fj/movie/h264/src/h264_ribery.c#L720-L734) выбирает RB_CORE_MODE_1 или 2 и назначает порты. Нужна совместимая схема памяти.

**Переносимость на Z50 пока не доказана.** [Ноябрьский журнал](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/live/reports/scout-clk.txt) даёт ноль по 0x2B20102C, как и по нескольким соседним словам. Это не измерение 466 МГц. Декабрьский анализ ([`../isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md)) рассматривал другое окно. Проецирование его гипотезы о сдвиге +0x24 на CLKSEL12 даёт 0x04280050. При этом соседний домен 0x0428102C участвует в [управлении питанием](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/35-Z50-LINUX-USB-LCD-FIX-DOSSIER-RU.md). Совпадения младших цифр адреса недостаточно.

[Проверка на WI](reports/s211-evidence/clock.json) находит H264EV1 и базу кодека 0x24070000 рядом, но не находит отдельных выровненных литералов 0x1D02102C, 0x2B20102C и 0x04280050 либо имён Ribery и RIBCLK. Поиск литералов пропускает адреса, вычисляемые из базы и смещения. По нему нельзя определить количество ядер или исключить делитель. Нужны подтверждённые обращения из пути запуска AVC и корреляция с временем обработки одного кадра при одинаковом входе. Копировать значения из чужого SDK нельзя.

## Другие реализации

* M10V, спецификация (`../mv10/socionext-docs/extracts/SC2000M10V_factsheet_Jul-2020.txt`), строки 115–118. Показатели H.264 4K30, H.265 4K60 и входа 4K120 разделены. [Драйвер Linux](https://github.com/torvalds/linux/blob/master/drivers/clk/clk-milbeaut.c) регистрирует PLL загрузчика с фиксированными множителями.
* [Sony ZV-E10](https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/archive/TODO_AND_EXPLORATION.md#L76-L85) под именем Overclock предлагает повышение битрейта. [Sigma fp](https://github.com/ijigen/fpSup/blob/f3b6b5fed9dbb0ec17a3352290b9d4485e644f72/projects/sensorlab-imx410/validation/20261103-purple-hmax/README.md) проверяла длительность строки сенсора. Из десяти дублей восемь сохранили ошибку первого кадра. [Дерево HERO7](https://github.com/hypoxic/gopro-HERO7/blob/833ed3f815efa26f1f700fa8e94c030b74e9fb13/device-tree/h7/hero7_dtb#L97-L162) описывает фиксированные множители. [GoPro Labs](https://gopro.github.io/labs/control/notes/) умеет выбирать целые частоты кадров. Эти материалы не подтверждают разгон AVC на Z50.
* На [Raspberry Pi](https://github.com/DrEVILish/raspberry-pi-video-codec-performance/blob/b3fddd0bcad6c8983925816f047ba3740e7f256e/hardware/README.md#L53-L60) автор сообщил рост с 74 до 93 кадров/с. В опыте одновременно изменены частоты нескольких блоков и питание. Переносима методика измерения и проверки результата. Копия (`../mv10/sources/DrEVILish_raspberry-pi-video-codec-performance/hardware/README.md`).

## Пересчёт ENCTEST 2

![Расчёт потребности кодировщика](reports/s211-evidence/budget.png)

[Шесть журналов IRQ и четыре оригинала MOV](reports/s211-evidence/budget.json) проверены заново. На исходном 4K30 медиана от отдельного события до готовности составила 25,240 мс, диапазон 25,156–25,372 мс. Бюджет 40p равен 25 мс. На 4K25 медиана 24,653 мс. Три записи 25p с высотой 2160, 2560 и 3200 дают 1,310–1,315 млн макроблоков/с. Расчёт для 4176×2784 при 25p составляет 1 135 350 блоков/с, или 34,53–34,68 мс из 40 при той же скорости обработки блока. Интервал отражает только разброс трёх медиан. Изменение ширины или режима кодирования может изменить скорость.

При перегрузке флаги объединяются, поэтому для 3520 и 3776 измерен интервал между готовыми кадрами. У обоих по пять событий 0x100000. DSC_0223, 0224, 0232, 0233 декодированы полностью, соответственно 78, 102, 102 и 72 кадра. Даже у последнего шаг PTS ровный, 40 мс. Для доказательства частоты съёмки нужны также счётчик экспозиций и реальное время. [Исходные условия](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/enctest2/README-RU.md).

## STOP при смене геометрии

В [S202](reports/s202-evidence/preview-RU.md) уже показана зависимость от порядка возврата размеров. В [новой проверке](reports/s211-evidence/stop.json) сопоставлены записи изменений RAM из [успешного Guard](reports/s210-evidence/guard72/undo-ram.json) и [зависшего 3936](reports/s210-evidence/mid/undo-ram.json). Для 4176 использован отдельный образ S200. Всего 22 вызова, по два слота на сценарий. Службы выдачи памяти подставлены как в S202. Проверки исполняются раздельно. Входные дескрипторы моделируются.

| Вход при отключённом PRM1 | Индекс источника | Копия для превью | Класс копии |
|---|---:|---|---:|
| Guard 3840×2560 | 2 | 3840×2160 | 2 |
| 3936×2624 с правками S210 | 2 | 3840×2160 | 1 |
| 4176×2784 с правками S200 | 2 | 3840×2160 | 1 |
| 3936 или 4176, исходная проверка размера копии WI | 2 | 3840×2160 | 2 |
| Вход уже вернулся к 3840, селектор источника ждёт 3936 или 4176 | 1 | 1920×1080 | 1 |

Проверка 0x100B2F40 видит ширину источника. Участок 0x100B2E3A видит размер подготовленной копии. В эксперименте с широким входом и выключенной PRM1 сохранение исходной проверки копии восстанавливает пару 2/2. При раннем возврате входа на 3840 этого недостаточно. С активной PRM1 даже рабочий Guard даёт 2/1. Вывод применим только к соответствующей фазе.

[Снимок при зависании](reports/s210-evidence/mid/stop-state.json) показывает PRM=0 и нулевую очередь. Он не показывает, что выполнение дошло до обоих участков. По спецификации μT-Kernel (`../mv10/tron-forum-extra/extracts/G000-191105-u04TEF020-S004-03.00.00_en.txt`), строки 6787 и 7026–7059, запрос ожидания и текущие биты объекта различаются. Следующий контроль в эмуляторе должен зафиксировать входные размеры на обоих участках, реальную маску флага, ожидающую задачу и момент завершения превью до возврата Live View. Если ожидание возникло раньше, правка превью сама его не устранит. Повтор на камере пока не обоснован.

## Воспроизведение из корня проекта

Запустить через Python с ключом -B по очереди [s211_clock.py](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s211_clock.py), [s211_budget.py](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s211_budget.py), [s211_stop.py](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s211_stop.py) и [s211_archive.py](https://github.com/n510z/z50-open-gate/blob/main/tools/s174-tools/s211_archive.py). Проверки кода сверяют SHA-256 входного WI. Отчёт о [48 вариантах меню](reports/s211-evidence/menu.json) включает регрессию восьми исходных примеров S210. Результаты выбора строки см. в памяти проекта ([`../open+lut/10-Z50-EXPERIMENTS-MEMORY-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/project-state-2026-12-16/10-Z50-EXPERIMENTS-MEMORY-RU.md)).
