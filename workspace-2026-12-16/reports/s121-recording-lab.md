# Z50: проверка цепочки записи

Исполняется ARM-код прошивки. `gate_passed` означает только прохождение проверки старта; работа кодировщика, матрицы и запись MOV не доказаны.

| Образ | Отказ в коде | Дальнейшая запись неизвестна | Ошибка эмуляции |
|---|---:|---:|---:|
| z50-eg-stock | 0 | 20 | 0 |
| EG1630D1 | 0 | 20 | 0 |
| EG1630D2 | 16 | 4 | 0 |
| EG1630S0 | 0 | 20 | 0 |
| EG1630S1 | 16 | 4 | 0 |
| EG1630S2 | 16 | 4 | 0 |
| EG1630S3 | 16 | 4 | 0 |
| EG1630S4 | 20 | 0 | 0 |
| EG1630S5 | 0 | 20 | 0 |
| EG1630S6 | 0 | 20 | 0 |
| EG1630S7 | 0 | 20 | 0 |
| EG1630S8 | 0 | 20 | 0 |
| EG1630S9 | 0 | 20 | 0 |
| EG1630SA | 0 | 20 | 0 |
| EG1630SB | 0 | 20 | 0 |
| EG1630SC | 0 | 20 | 0 |
| EG1630SD | 0 | 20 | 0 |
| EG1630SE | 0 | 20 | 0 |
| EG1630VS | 0 | 20 | 0 |

Пользователь подтвердил запись S5 дольше 30 минут и отказ 4K NORMAL на S7 и на S8 (SHA-256 a5c5a819251ee87a…). Эти наблюдения независимы от стенда.

## HIGH → NORMAL: что меняется

В 1080p NORMAL отличается от HIGH байтом 12 конфигурации рекордера (native quality 0→1); остальное прошивка берёт из таблиц. «Как 1080p» — 4K меняет те же байты. «Не меняется» — путь после рекордера байт в байт как у HIGH, отличается только битрейт в строке.

| Образ | 4K режим | Байты конфигурации | Байты кодировщика | native HIGH→NORMAL | Мбит/с HIGH→NORMAL | Как 1080p |
|---|---|---|---|---|---|---|
| z50-eg-stock | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| z50-eg-stock | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| z50-eg-stock | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630D1 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630D1 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630D1 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630D2 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630D2 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630D2 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S0 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S0 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S0 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S1 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S1 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S1 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S2 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S2 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S2 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S3 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S3 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S3 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S4 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S4 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S4 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S5 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S5 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S5 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [144.0, 120.0]→[144.0, 120.0] | нет |
| EG1630S6 | 4k30 | [12] | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 1] | [180.0, 150.0]→[144.0, 120.0] | да |
| EG1630S6 | 4k25 | [12] | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 1] | [180.0, 150.0]→[144.0, 120.0] | да |
| EG1630S6 | 4k24 | [12] | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 1] | [180.0, 150.0]→[144.0, 120.0] | да |
| EG1630S7 | 4k30 | [12] | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 1] | [180.0, 150.0]→[144.0, 120.0] | да |
| EG1630S7 | 4k25 | [12] | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 1] | [180.0, 150.0]→[144.0, 120.0] | да |
| EG1630S7 | 4k24 | [12] | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 1] | [180.0, 150.0]→[144.0, 120.0] | да |
| EG1630S8 | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630S8 | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630S8 | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630S9 | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[180.0, 150.0] | нет |
| EG1630S9 | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[180.0, 150.0] | нет |
| EG1630S9 | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[180.0, 150.0] | нет |
| EG1630SA | 4k30 | не меняется | не меняется | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[180.0, 150.0] | нет |
| EG1630SA | 4k25 | не меняется | не меняется | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[180.0, 150.0] | нет |
| EG1630SA | 4k24 | не меняется | не меняется | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[180.0, 150.0] | нет |
| EG1630SB | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SB | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SB | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SC | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SC | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SC | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SD | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SD | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SD | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SE | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SE | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630SE | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630VS | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630VS | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| EG1630VS | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |

## Сценарии

| Образ | Режим | Качество | Битрейт макс/средн | Время, мс | Файлов | Результат |
|---|---|---|---|---|---|---|
| z50-eg-stock | 4k30 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 4k30 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 4k25 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 4k25 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 4k24 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 4k24 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 1080p60 | HIGH (1) | 56.0/48.0 | 1799000 | 4 | unknown_after_start_gate |
| z50-eg-stock | 1080p60 | NORMAL (0) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| z50-eg-stock | 1080p50 | HIGH (1) | 56.0/48.0 | 1799000 | 4 | unknown_after_start_gate |
| z50-eg-stock | 1080p50 | NORMAL (0) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| z50-eg-stock | 1080p30 | HIGH (1) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| z50-eg-stock | 1080p30 | NORMAL (0) | 14.0/12.0 | 1799000 | 1 | unknown_after_start_gate |
| z50-eg-stock | 1080p25 | HIGH (1) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| z50-eg-stock | 1080p25 | NORMAL (0) | 14.0/12.0 | 1799000 | 1 | unknown_after_start_gate |
| z50-eg-stock | 1080p24 | HIGH (1) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| z50-eg-stock | 1080p24 | NORMAL (0) | 14.0/12.0 | 1799000 | 1 | unknown_after_start_gate |
| z50-eg-stock | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| z50-eg-stock | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D1 | 4k30 | HIGH (1) | 144.0/120.0 | 1200000 | 8 | unknown_after_start_gate |
| EG1630D1 | 4k30 | NORMAL (0) | 144.0/120.0 | 1200000 | 8 | unknown_after_start_gate |
| EG1630D1 | 4k25 | HIGH (1) | 144.0/120.0 | 1200000 | 8 | unknown_after_start_gate |
| EG1630D1 | 4k25 | NORMAL (0) | 144.0/120.0 | 1200000 | 8 | unknown_after_start_gate |
| EG1630D1 | 4k24 | HIGH (1) | 144.0/120.0 | 1200000 | 8 | unknown_after_start_gate |
| EG1630D1 | 4k24 | NORMAL (0) | 144.0/120.0 | 1200000 | 8 | unknown_after_start_gate |
| EG1630D1 | 1080p60 | HIGH (1) | 56.0/48.0 | 1200000 | 4 | unknown_after_start_gate |
| EG1630D1 | 1080p60 | NORMAL (0) | 28.0/24.0 | 1200000 | 2 | unknown_after_start_gate |
| EG1630D1 | 1080p50 | HIGH (1) | 56.0/48.0 | 1200000 | 4 | unknown_after_start_gate |
| EG1630D1 | 1080p50 | NORMAL (0) | 28.0/24.0 | 1200000 | 2 | unknown_after_start_gate |
| EG1630D1 | 1080p30 | HIGH (1) | 28.0/24.0 | 1200000 | 2 | unknown_after_start_gate |
| EG1630D1 | 1080p30 | NORMAL (0) | 14.0/12.0 | 1200000 | 1 | unknown_after_start_gate |
| EG1630D1 | 1080p25 | HIGH (1) | 28.0/24.0 | 1200000 | 2 | unknown_after_start_gate |
| EG1630D1 | 1080p25 | NORMAL (0) | 14.0/12.0 | 1200000 | 1 | unknown_after_start_gate |
| EG1630D1 | 1080p24 | HIGH (1) | 28.0/24.0 | 1200000 | 2 | unknown_after_start_gate |
| EG1630D1 | 1080p24 | NORMAL (0) | 14.0/12.0 | 1200000 | 1 | unknown_after_start_gate |
| EG1630D1 | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D1 | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D1 | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D1 | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D2 | 4k30 | HIGH (1) | 144.0/120.0 | 1830000 | 8 | native_start_rejected |
| EG1630D2 | 4k30 | NORMAL (0) | 144.0/120.0 | 1830000 | 8 | native_start_rejected |
| EG1630D2 | 4k25 | HIGH (1) | 144.0/120.0 | 1830000 | 8 | native_start_rejected |
| EG1630D2 | 4k25 | NORMAL (0) | 144.0/120.0 | 1830000 | 8 | native_start_rejected |
| EG1630D2 | 4k24 | HIGH (1) | 144.0/120.0 | 1830000 | 8 | native_start_rejected |
| EG1630D2 | 4k24 | NORMAL (0) | 144.0/120.0 | 1830000 | 8 | native_start_rejected |
| EG1630D2 | 1080p60 | HIGH (1) | 56.0/48.0 | 1830000 | 4 | native_start_rejected |
| EG1630D2 | 1080p60 | NORMAL (0) | 28.0/24.0 | 1830000 | 2 | native_start_rejected |
| EG1630D2 | 1080p50 | HIGH (1) | 56.0/48.0 | 1830000 | 4 | native_start_rejected |
| EG1630D2 | 1080p50 | NORMAL (0) | 28.0/24.0 | 1830000 | 2 | native_start_rejected |
| EG1630D2 | 1080p30 | HIGH (1) | 28.0/24.0 | 1830000 | 2 | native_start_rejected |
| EG1630D2 | 1080p30 | NORMAL (0) | 14.0/12.0 | 1830000 | 1 | native_start_rejected |
| EG1630D2 | 1080p25 | HIGH (1) | 28.0/24.0 | 1830000 | 2 | native_start_rejected |
| EG1630D2 | 1080p25 | NORMAL (0) | 14.0/12.0 | 1830000 | 1 | native_start_rejected |
| EG1630D2 | 1080p24 | HIGH (1) | 28.0/24.0 | 1830000 | 2 | native_start_rejected |
| EG1630D2 | 1080p24 | NORMAL (0) | 14.0/12.0 | 1830000 | 1 | native_start_rejected |
| EG1630D2 | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D2 | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D2 | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630D2 | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 4k30 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 4k30 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 4k25 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 4k25 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 4k24 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 4k24 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 1080p60 | HIGH (1) | 56.0/48.0 | 1799000 | 4 | unknown_after_start_gate |
| EG1630S0 | 1080p60 | NORMAL (0) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| EG1630S0 | 1080p50 | HIGH (1) | 56.0/48.0 | 1799000 | 4 | unknown_after_start_gate |
| EG1630S0 | 1080p50 | NORMAL (0) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| EG1630S0 | 1080p30 | HIGH (1) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| EG1630S0 | 1080p30 | NORMAL (0) | 14.0/12.0 | 1799000 | 1 | unknown_after_start_gate |
| EG1630S0 | 1080p25 | HIGH (1) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| EG1630S0 | 1080p25 | NORMAL (0) | 14.0/12.0 | 1799000 | 1 | unknown_after_start_gate |
| EG1630S0 | 1080p24 | HIGH (1) | 28.0/24.0 | 1799000 | 2 | unknown_after_start_gate |
| EG1630S0 | 1080p24 | NORMAL (0) | 14.0/12.0 | 1799000 | 1 | unknown_after_start_gate |
| EG1630S0 | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S0 | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S1 | 4k30 | HIGH (1) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S1 | 4k30 | NORMAL (0) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S1 | 4k25 | HIGH (1) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S1 | 4k25 | NORMAL (0) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S1 | 4k24 | HIGH (1) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S1 | 4k24 | NORMAL (0) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S1 | 1080p60 | HIGH (1) | 56.0/48.0 | 3600000 | 4 | native_start_rejected |
| EG1630S1 | 1080p60 | NORMAL (0) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S1 | 1080p50 | HIGH (1) | 56.0/48.0 | 3600000 | 4 | native_start_rejected |
| EG1630S1 | 1080p50 | NORMAL (0) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S1 | 1080p30 | HIGH (1) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S1 | 1080p30 | NORMAL (0) | 14.0/12.0 | 3600000 | 1 | native_start_rejected |
| EG1630S1 | 1080p25 | HIGH (1) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S1 | 1080p25 | NORMAL (0) | 14.0/12.0 | 3600000 | 1 | native_start_rejected |
| EG1630S1 | 1080p24 | HIGH (1) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S1 | 1080p24 | NORMAL (0) | 14.0/12.0 | 3600000 | 1 | native_start_rejected |
| EG1630S1 | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S1 | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S1 | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S1 | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S2 | 4k30 | HIGH (1) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S2 | 4k30 | NORMAL (0) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S2 | 4k25 | HIGH (1) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S2 | 4k25 | NORMAL (0) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S2 | 4k24 | HIGH (1) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S2 | 4k24 | NORMAL (0) | 144.0/120.0 | 3600000 | 8 | native_start_rejected |
| EG1630S2 | 1080p60 | HIGH (1) | 84.0/70.0 | 3600000 | 4 | native_start_rejected |
| EG1630S2 | 1080p60 | NORMAL (0) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S2 | 1080p50 | HIGH (1) | 84.0/70.0 | 3600000 | 4 | native_start_rejected |
| EG1630S2 | 1080p50 | NORMAL (0) | 28.0/24.0 | 3600000 | 2 | native_start_rejected |
| EG1630S2 | 1080p30 | HIGH (1) | 48.0/40.0 | 3600000 | 2 | native_start_rejected |
| EG1630S2 | 1080p30 | NORMAL (0) | 14.0/12.0 | 3600000 | 1 | native_start_rejected |
| EG1630S2 | 1080p25 | HIGH (1) | 48.0/40.0 | 3600000 | 2 | native_start_rejected |
| EG1630S2 | 1080p25 | NORMAL (0) | 14.0/12.0 | 3600000 | 1 | native_start_rejected |
| EG1630S2 | 1080p24 | HIGH (1) | 48.0/40.0 | 3600000 | 2 | native_start_rejected |
| EG1630S2 | 1080p24 | NORMAL (0) | 14.0/12.0 | 3600000 | 1 | native_start_rejected |
| EG1630S2 | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S2 | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S2 | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S2 | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S3 | 4k30 | HIGH (1) | 144.0/120.0 | 2100000 | 8 | native_start_rejected |
| EG1630S3 | 4k30 | NORMAL (0) | 144.0/120.0 | 2100000 | 8 | native_start_rejected |
| EG1630S3 | 4k25 | HIGH (1) | 144.0/120.0 | 2100000 | 8 | native_start_rejected |
| EG1630S3 | 4k25 | NORMAL (0) | 144.0/120.0 | 2100000 | 8 | native_start_rejected |
| EG1630S3 | 4k24 | HIGH (1) | 144.0/120.0 | 2100000 | 8 | native_start_rejected |
| EG1630S3 | 4k24 | NORMAL (0) | 144.0/120.0 | 2100000 | 8 | native_start_rejected |
| EG1630S3 | 1080p60 | HIGH (1) | 56.0/48.0 | 2100000 | 4 | native_start_rejected |
| EG1630S3 | 1080p60 | NORMAL (0) | 28.0/24.0 | 2100000 | 2 | native_start_rejected |
| EG1630S3 | 1080p50 | HIGH (1) | 56.0/48.0 | 2100000 | 4 | native_start_rejected |
| EG1630S3 | 1080p50 | NORMAL (0) | 28.0/24.0 | 2100000 | 2 | native_start_rejected |
| EG1630S3 | 1080p30 | HIGH (1) | 28.0/24.0 | 2100000 | 2 | native_start_rejected |
| EG1630S3 | 1080p30 | NORMAL (0) | 14.0/12.0 | 2100000 | 1 | native_start_rejected |
| EG1630S3 | 1080p25 | HIGH (1) | 28.0/24.0 | 2100000 | 2 | native_start_rejected |
| EG1630S3 | 1080p25 | NORMAL (0) | 14.0/12.0 | 2100000 | 1 | native_start_rejected |
| EG1630S3 | 1080p24 | HIGH (1) | 28.0/24.0 | 2100000 | 2 | native_start_rejected |
| EG1630S3 | 1080p24 | NORMAL (0) | 14.0/12.0 | 2100000 | 1 | native_start_rejected |
| EG1630S3 | 1080p120 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S3 | 1080p120 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S3 | 1080p100 | HIGH (1) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S3 | 1080p100 | NORMAL (0) | 144.0/120.0 | 1799000 | 8 | unknown_after_start_gate |
| EG1630S4 | 4k30 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 4k25 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 4k24 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 1080p60 | HIGH (1) | 56.0/48.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | native_start_rejected |
| EG1630S4 | 1080p50 | HIGH (1) | 56.0/48.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | native_start_rejected |
| EG1630S4 | 1080p30 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | native_start_rejected |
| EG1630S4 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | native_start_rejected |
| EG1630S4 | 1080p25 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | native_start_rejected |
| EG1630S4 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | native_start_rejected |
| EG1630S4 | 1080p24 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | native_start_rejected |
| EG1630S4 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | native_start_rejected |
| EG1630S4 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S4 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | native_start_rejected |
| EG1630S5 | 4k30 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 4k25 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 4k24 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 1080p60 | HIGH (1) | 56.0/48.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S5 | 1080p50 | HIGH (1) | 56.0/48.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S5 | 1080p30 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S5 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S5 | 1080p25 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S5 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S5 | 1080p24 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S5 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S5 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S5 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S6 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S6 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S6 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 1080p60 | HIGH (1) | 56.0/48.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S6 | 1080p50 | HIGH (1) | 56.0/48.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S6 | 1080p30 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S6 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S6 | 1080p25 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S6 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S6 | 1080p24 | HIGH (1) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S6 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S6 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S6 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S7 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S7 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S7 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S7 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S7 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S7 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S7 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S7 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S7 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S7 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S7 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S7 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S8 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S8 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S8 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S8 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S8 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S8 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S8 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S8 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S8 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S8 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S8 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S8 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S9 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S9 | 4k30 | NORMAL (0) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S9 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S9 | 4k25 | NORMAL (0) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S9 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S9 | 4k24 | NORMAL (0) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630S9 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S9 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S9 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S9 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S9 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S9 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S9 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S9 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S9 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630S9 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630S9 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S9 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S9 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630S9 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SA | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SA | 4k30 | NORMAL (0) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SA | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SA | 4k25 | NORMAL (0) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SA | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SA | 4k24 | NORMAL (0) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SA | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SA | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SA | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SA | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SA | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SA | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SA | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SA | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SA | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SA | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SA | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SA | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SA | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SA | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SB | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SB | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SB | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SB | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SB | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SB | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SB | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SB | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SB | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SB | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SB | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SB | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SC | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SC | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SC | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SC | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SC | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SC | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SC | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SC | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SC | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SC | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SC | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SC | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SD | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SD | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SD | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SD | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SD | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SD | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SD | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SD | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SD | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SD | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SD | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SD | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SE | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SE | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630SE | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SE | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SE | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SE | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SE | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SE | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SE | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630SE | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630SE | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630SE | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630VS | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630VS | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| EG1630VS | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630VS | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630VS | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630VS | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630VS | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630VS | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630VS | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| EG1630VS | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| EG1630VS | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| EG1630VS | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
