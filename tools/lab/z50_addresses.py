"""Z50 C2.60 menu addresses identified from native code and scatter data.

These are static contracts. Runtime use must first reach InitTask normally.
"""
from pathlib import Path
import hashlib
import json
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x10020000
INIT_CHECKPOINT = 0x100531bc
OPEN_MENU = 0x10208d02
MENU_OBJECT = 0xc1833138
MENU_EVENT = 0x1038449a
CURRENT_PAGE = 0x1041e094
PAGE_GETTER = 0x1041468a
UI_GET = 0x1041e0f4
UI_SET = 0x1041e100
UNICODE_TEXT = 0x104136b4
UNICODE_STYLE = 117
TEXT_SLOTS = 0xc201d9c8
TEXT_STYLES = 0xc1823580
QUALITY_PAGE = 0xd6
QUALITY_OBJECT = 0xc1839ba8
QUALITY_INIT = 0x104288c4
QUALITY_METADATA_ROM = 0x11d89384
QUALITY_ROWS = 0x111878d0
QUALITY_EVENTS = 0x111a8f9c
QUALITY_SET_HIGH = 0x10429cc0
QUALITY_SET_NORMAL = 0x10429cca


def audit():
    data = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    assert hashlib.sha256(data).hexdigest() == '57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1'
    def raw(address, size):
        return data[address - BASE:address - BASE + size]
    def words(address, count):
        return struct.unpack('<' + 'I' * count, raw(address, count * 4))
    def ram_source(address):
        assert 0xc1800000 <= address < 0xc1901a00
        return 0x11d0d614 + address - 0xc1800000
    assert raw(INIT_CHECKPOINT, 2) == bytes.fromhex('2046')
    assert raw(OPEN_MENU, 10) == bytes.fromhex('0163012120306af73aba')
    assert raw(MENU_EVENT, 14) == bytes.fromhex('2de9f041044699f0f8fd0746fe48')
    assert words(0x10413a20, 2) == (TEXT_SLOTS, TEXT_STYLES)
    assert raw(ram_source(TEXT_STYLES) + UNICODE_STYLE * 16, 16) == bytes.fromhex('0f240264000000000000000000000000')
    menu = words(ram_source(MENU_OBJECT), 30)
    assert menu[:14] == (0,) * 14
    assert menu[14:17] == (0x10384063, 0x103840ab, 0x1038424d)
    assert menu[29] == 4
    assert words(ram_source(QUALITY_OBJECT), 11) == (0x00d60002, 0xc183770c, 0, 0,
                                                   0x1067d8c8, 0, 0, 0, 0, 0, 0xc187bd70)
    assert words(0x1067d8c8, 1) == (QUALITY_INIT | 1,)
    metadata = words(QUALITY_METADATA_ROM, 6)
    assert metadata == (0x1008, 0x11289770, 0x11180668, QUALITY_ROWS, QUALITY_EVENTS, 0x20002)
    rows = [words(QUALITY_ROWS + i * 28, 7) for i in range(2)]
    assert [row[-1] for row in rows] == [0x16c6, 0x16c7]
    event_tables = words(QUALITY_EVENTS, 2)
    for table, setter in zip(event_tables, [QUALITY_SET_HIGH, QUALITY_SET_NORMAL]):
        entries = [words(table + index * 16, 4) for index in range(15)]
        assert any(entry[0] == 0x270 and entry[1] == setter | 1 for entry in entries)
    report = dict(static_contracts_passed=True, menu_rendered=False,
                  addresses={key: hex(value) for key, value in globals().items()
                             if key.isupper() and isinstance(value, int)},
                  quality_page_metadata=[hex(value) for value in metadata],
                  rows=[[hex(value) for value in row] for row in rows],
                  event_tables=[hex(value) for value in event_tables],
                  input_confirm_event='0x270: invokes native quality setter in both option tables',
                  native_quality_values=[1, 0], three_choice_menu_implemented=False)
    (ROOT / 'reports/z50-menu-address-audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
