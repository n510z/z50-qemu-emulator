# Z50: проверка цепочки записи

Исполняется ARM-код прошивки. `gate_passed` означает только прохождение проверки старта; работа кодировщика, матрицы и запись MOV не доказаны.

| Образ | Отказ в коде | Дальнейшая запись неизвестна | Ошибка эмуляции |
|---|---:|---:|---:|
| c2-i4 | 0 | 20 | 0 |
| c2-i4-p666 | 0 | 20 | 0 |
| c2-wide-p666 | 0 | 20 | 0 |
| c2-w4-p666 | 0 | 20 | 0 |

Пользователь подтвердил запись S5 дольше 30 минут и отказ 4K NORMAL на S7 и на S8 (SHA-256 a5c5a819251ee87a…). Эти наблюдения независимы от стенда.

## HIGH → NORMAL: что меняется

В 1080p NORMAL отличается от HIGH байтом 12 конфигурации рекордера (native quality 0→1); остальное прошивка берёт из таблиц. «Как 1080p» — 4K меняет те же байты. «Не меняется» — путь после рекордера байт в байт как у HIGH, отличается только битрейт в строке.

| Образ | 4K режим | Байты конфигурации | Байты кодировщика | native HIGH→NORMAL | Мбит/с HIGH→NORMAL | Как 1080p |
|---|---|---|---|---|---|---|
| c2-i4 | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-i4 | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-i4 | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-i4-p666 | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-i4-p666 | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-i4-p666 | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-wide-p666 | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-wide-p666 | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-wide-p666 | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-w4-p666 | 4k30 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 2, 0]→[0, 2, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-w4-p666 | 4k25 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 3, 0]→[0, 3, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |
| c2-w4-p666 | 4k24 | не меняется | [9, 10, 11, 12, 13, 14, 15] | [0, 4, 0]→[0, 4, 0] | [180.0, 150.0]→[144.0, 120.0] | нет |

## Сценарии

| Образ | Режим | Качество | Битрейт макс/средн | Время, мс | Файлов | Результат |
|---|---|---|---|---|---|---|
| c2-i4 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-i4 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-i4 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-i4 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-i4 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-i4 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-i4 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4-p666 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4-p666 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4-p666 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-i4-p666 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4-p666 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-i4-p666 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-i4-p666 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-i4-p666 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-i4-p666 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-wide-p666 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-wide-p666 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-wide-p666 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-wide-p666 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-wide-p666 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-wide-p666 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-wide-p666 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-wide-p666 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-wide-p666 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 4k30 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 4k30 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 4k25 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 4k25 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 4k24 | HIGH (1) | 180.0/150.0 | 6101000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 4k24 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 1080p60 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 1080p60 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-w4-p666 | 1080p50 | HIGH (1) | 84.0/70.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 1080p50 | NORMAL (0) | 28.0/24.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-w4-p666 | 1080p30 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-w4-p666 | 1080p30 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-w4-p666 | 1080p25 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-w4-p666 | 1080p25 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-w4-p666 | 1080p24 | HIGH (1) | 48.0/40.0 | 7500000 | 7 | unknown_after_start_gate |
| c2-w4-p666 | 1080p24 | NORMAL (0) | 14.0/12.0 | 7500000 | 4 | unknown_after_start_gate |
| c2-w4-p666 | 1080p120 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 1080p120 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 1080p100 | HIGH (1) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
| c2-w4-p666 | 1080p100 | NORMAL (0) | 144.0/120.0 | 7500000 | 8 | unknown_after_start_gate |
