# Карта ограничений Z50 C2.60

Сначала проверять всю цепочку: свойство меню → конфигурация рекордера → запись режима → время/число файлов → проверка старта → параметры кодировщика → RTOS/сенсор/кодировщик/SD.

**Разные пространства значений:** меню HIGH=1, NORMAL=0; рекордер HIGH=0, NORMAL=1. FPS и resolution также преобразуются штатной функцией.

| Узел | Адрес | Значение |
|---|---|---|
| quality_callback | `0x1014cdb6` | menu property 0x151c: 1=high,0=normal |
| recorder_config | `0x10255532` | native resolution=0 is 4K; quality=0 is high |
| recorder_force_high | `0x102556f0` | 4K quality forced to native 0 |
| start_gate | `0x1026cb6e` | ordinary duration and additional state predicates |
| start_time_branch | `0x1026cbe4` | unsigned lower-than branch after subtracting 1000 ms |
| start_limit | `0x1026cea8` | uint32: maximum recordable_ms minus 999 |
| duration_reader | `0x1026ee8e` | milliseconds; minimum of table/card-dependent capacity |
| file_count_reader | `0x1026ee52` | per-recording file budget |
| mode_index | `0x103542dc` | index into 30 x 28-byte records |
| mode_copy | `0x103543c4` | native row copy; S8 jumps to appended hook |
| encoder_parameters | `0x10276bec` | builds parameter block; not encoding/completion |
| mode_table | `0x106459cc` | +20 maximum bits/sec; +24 average bits/sec |
| duration_table | `0x11382fb4` | 3 resolutions x 7 fps x 2 qualities, uint32 ms |
| file_count_table | `0x11383104` | same indexing, uint32 count |

## Связанные ограничения

| Образ | Верхняя граница старта, мс | Строки времени выше неё |
|---|---:|---:|
| z50-eg-stock | 1799000 | 0 |
| EG1630D1 | 1799000 | 0 |
| EG1630D2 | 1799000 | 16 |
| EG1630S0 | 1799000 | 0 |
| EG1630S1 | 1799000 | 16 |
| EG1630S2 | 1799000 | 16 |
| EG1630S3 | 1799000 | 16 |
| EG1630S4 | 1799000 | 24 |
| EG1630S5 | 7500000 | 0 |
| EG1630S6 | 7500000 | 0 |
| EG1630S7 | 7500000 | 0 |
| EG1630S8 | 7500000 | 0 |
| EG1630S9 | 7500000 | 0 |
| EG1630SA | 7500000 | 0 |
| EG1630SB | 7500000 | 0 |
| EG1630SC | 7500000 | 0 |
| EG1630SD | 7500000 | 0 |
| EG1630SE | 7500000 | 0 |

## Формула и пример

```c
// Восстановлено по исполняемым инструкциям; не исходник Nikon.
uint32_t delta = recordable_ms - 1000; // unsigned underflow rejects <1000
if (delta >= start_limit_word) reject_start();
// stock: start_limit_word=1798001 -> [1000, 1799000] ms
// S5..S9: start_limit_word=7499001 -> [1000, 7500000] ms
```

S4 уже имеет таблицы Z30 на 125 минут, но старую проверку старта. S5 меняет ещё и проверку. Поэтому одной найденной константы недостаточно.

Подробные значения каждой строки, её адрес, Z30-регионы, хеши образов, кандидаты ссылок и вызовов находятся в соседнем JSON. Совпадение числа не разрешает автоматически менять все совпадения.

Полная цепочка запуска записи не покрыта. Для S7/S8 отсутствие отказа в проверенных функциях не отменяет отказ на камере.
