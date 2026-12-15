# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 video research build v5: three-row movie-quality menu.

Everything from v4 (4K 60/120/180 Mbit/s reader, per-mode recording caps) plus
a third row in the native movie-quality page (0xD6). The row is added with the
same technique WonderLantern Z50 (ha1vk) uses to add its SETUP row: copy the
page's rows and per-row event tables to appended space, append one row, repoint
the page metadata and bump its row count. Row labels are UTF-16 text slots:
stock helper 0x10418284 pairs UNICODE_TEXT with descriptor type 3, which the
row-draw function selects for row flag 0x2000 (ha1vk's 0x200 is the 8-bit path,
which truncates Cyrillic at the first ASCII character).

Value 2 is carried natively: quality callback 0xb04 -> 0x151c passes it through,
the mode index clamps it to the "high" row and the recorder treats it as high,
so only the v4 reader (4K) maps it to 180 Mbit/s. NOT verified here: that the
RTOS UI property layer accepts/persists 0xb04 = 2, and on-screen rendering.
NOT an installable update; no update container or signing key.
"""
import argparse
import json
import struct
import build_z50 as b
import build_video_v4 as v4
from video_profiles_lab import assemble, constant

SIZE = 0x800
MENU = v4.APPEND + 0x400
INIT = MENU
SETTER = MENU + 0xc0
ROWS = MENU + 0xe0
EVENTS = MENU + 0x140
TABLE = MENU + 0x150
TEXTS = MENU + 0x280

METADATA = 0x11d89384      # scatter source of RAM page metadata 0xc187bd70
STOCK_ROWS = 0x111878d0
STOCK_EVENTS = 0x111a8f9c
STOCK_TABLES = (0x1118c5d4, 0x1118c6c4)
VTABLE = 0x1067d8c8        # quality page vtable, entry 0 = init
QUALITY_INIT = 0x104288c4
SET_HIGH = 0x10429cc0
UI_GET = 0x1041e0f4
UI_SET = 0x1041e100
MODE_QUERY = 0x1041dda8
SELECT_CURSOR = 0x1041aa18
SELECT_CURRENT = 0x1041cb70
UNICODE_TEXT = 0x104136b4
UNICODE_STYLE = 117         # style stock passes to UNICODE_TEXT at 4 of its 6 calls
UNICODE_LIMIT = 24          # UNICODE_TEXT clamps the copied length to 24 units
QUALITY = 0xb04
ROW_IDS = {1: 0x16c6, 0: 0x16c7, 2: 0x2350}
SLOTS = {1: 0x3a, 0: 0x3b, 2: 0x3c}
TEXT_FLAG = 0x2000
SET_TEXT = 0x10413658       # 8-bit strncpy text slots (row type 2)
ASCII_FLAG = 0x200
ASCII_STYLE = 0             # style ha1vk uses for its English labels
ASCII_LIMIT = 50
LABELS = {0: 'Низкий — 4K 60 Мбит/с',
          1: 'Средний — 4K 120 Мбит/с',
          2: 'Высокий — 4K 180 Мбит/с'}
ROW_VALUES = (1, 0, 2)     # stock rows keep their positions, new row appended


def invoke(address):
    return v4.invoke(address)


def menu_payload(source, labels=LABELS, ascii_text=False):
    """ascii_text: 8-bit slots (flag 0x200, SET_TEXT style 0) as ha1vk ships on
    hardware; the UTF-16 path rendered as empty boxes on a real Z50 (v7)."""
    text_flag = ASCII_FLAG if ascii_text else TEXT_FLAG
    routine, style = (SET_TEXT, ASCII_STYLE) if ascii_text else (UNICODE_TEXT, UNICODE_STYLE)
    words = lambda address, count: struct.unpack_from(f'<{count}I', source, address - b.BASE)
    if words(METADATA, 6) != (0x1008, 0x11289770, 0x11180668, STOCK_ROWS, STOCK_EVENTS, 0x20002):
        raise ValueError('Unexpected quality page metadata')
    if words(STOCK_EVENTS, 2) != STOCK_TABLES or words(VTABLE, 1) != (QUALITY_INIT | 1,):
        raise ValueError('Unexpected quality page bindings')
    stock_rows = [list(words(STOCK_ROWS + i * 28, 7)) for i in range(2)]
    if [r[6] for r in stock_rows] != [ROW_IDS[1], ROW_IDS[0]] or any(r[4] != 0x1000 for r in stock_rows):
        raise ValueError('Unexpected quality rows')
    table = bytearray(source[STOCK_TABLES[0] - b.BASE:STOCK_TABLES[1] - b.BASE])
    handlers = [i for i in range(len(table) // 16) if words(STOCK_TABLES[0] + i * 16 + 4, 1)[0] == SET_HIGH | 1]
    if handlers != [6, 7, 12]:
        raise ValueError('Unexpected quality event table')

    out = bytearray(0x400)
    texts = {value: TEXTS + 0x40 * i for i, value in enumerate(ROW_VALUES)}
    fill = ''.join(f"{constant('r0', texts[v])}movs r1,#{SLOTS[v]};movs r2,#{style};"
                   f"{invoke(routine)}" for v in ROW_VALUES)
    # Stock init maps 0 -> 0x16c7, nonzero -> 0x16c6. Value 2 gets its own row.
    init = assemble(f'''
        push {{r4,r5,r6,lr}};mov r5,r0;{fill}
        movw r0,#{QUALITY};{invoke(UI_GET)}
        cmp r0,#2;beq v2;cmp r0,#0;beq v0;
        movw r4,#{ROW_IDS[1]};b select;
        v0:movw r4,#{ROW_IDS[0]};b select;
        v2:movw r4,#{ROW_IDS[2]};
        select:{invoke(MODE_QUERY)}cmp r0,#1;beq current;
        mov r1,r4;mov r0,r5;{invoke(SELECT_CURSOR)}
        current:mov r1,r4;mov r0,r5;movs r2,#1;{invoke(SELECT_CURRENT)}
        pop {{r4,r5,r6,pc}};''', INIT)
    assert len(init) <= SETTER - INIT
    out[:len(init)] = init
    setter = assemble(f"movs r1,#2;movw r0,#{QUALITY};{constant('r12', UI_SET | 1)}bx r12;", SETTER)
    assert len(setter) <= ROWS - SETTER
    out[SETTER - MENU:SETTER - MENU + len(setter)] = setter

    rows = []
    for value in ROW_VALUES:
        row = stock_rows[0 if value == 1 else 1][:] if value != 2 else \
            [0, 0xffff, 0xffff, 1, 0x1000, 0xffff, ROW_IDS[2]]
        row[0] = SLOTS[value]
        row[4] |= text_flag
        rows.append(row)
        struct.pack_into('<7I', out, ROWS - MENU + len(rows) * 28 - 28, *row)
    struct.pack_into('<3I', out, EVENTS - MENU, *STOCK_TABLES, TABLE)
    for index in handlers:
        struct.pack_into('<I', table, index * 16 + 4, SETTER | 1)
    out[TABLE - MENU:TABLE - MENU + len(table)] = table
    for value, address in texts.items():
        if ascii_text:
            raw = labels[value].encode('ascii') + b'\0'
            assert len(raw) <= ASCII_LIMIT, 'SET_TEXT copies at most 50 bytes'
        else:
            assert len(labels[value]) <= UNICODE_LIMIT, 'Label would be clipped by UNICODE_TEXT'
            raw = labels[value].encode('utf-16-le') + b'\0\0'
        out[address - MENU:address - MENU + len(raw)] = raw
    assert TABLE + len(table) <= TEXTS and max(texts.values()) + 0x40 <= MENU + 0x400

    edits = [
        b.Edit(METADATA + 12 - b.BASE, struct.pack('<3I', STOCK_ROWS, STOCK_EVENTS, 0x20002),
               struct.pack('<3I', ROWS, EVENTS, 0x20003), 'Quality page: relocated rows/events, 3 rows'),
        b.Edit(VTABLE - b.BASE, struct.pack('<I', QUALITY_INIT | 1), struct.pack('<I', INIT | 1),
               'Quality page init: labels and three-value row selection'),
    ]
    layout = dict(init=hex(INIT), setter=hex(SETTER), rows=hex(ROWS), events=hex(EVENTS),
                  event_table=hex(TABLE), texts={labels[v]: hex(a) for v, a in texts.items()},
                  rows_table=[dict(position=i, value=v, slot=hex(SLOTS[v]), row_id=hex(ROW_IDS[v]),
                                   label=labels[v]) for i, v in enumerate(ROW_VALUES)],
                  replaced_event_entries=handlers)
    return edits, bytes(out), layout


def build(source):
    edits, payload, caps, descriptor, default = v4.parts(source)
    menu_edits, menu, layout = menu_payload(source)
    edits += menu_edits
    image, report = b.apply_patch(source, edits, bytes(payload) + menu, expected_sha256=b.EG_SHA,
                                  base=b.BASE, capacity=len(source) - 2 + SIZE)
    v4.check_reverse(source, image, edits)
    report.update(
        artifact_type='integrated decoded EG research image (v5)',
        firmware='Z50 first generation C2.60',
        technique_reference='ha1vk/wonder-lantern-z50-firmware SETUP row relocation (0x11d8a6f8)',
        menu=layout, menu_rows=3, menu_static_contracts=True,
        ui_property_accepts_value_2_verified=False, menu_rendered=False,
        recording_caps=[dict(resolution=r, fps_id=f, seconds=caps[(r, f)][3],
                             minutes=round(caps[(r, f)][3] / 60, 1)) for (r, f) in caps],
        frame_index_capacity=v4.FRAME_CAPACITY, unlimited_recording=False,
        installability_verified=False, full_update_container=False, signing_key_recovered=False,
        full_camera_boot_verified=False, video_recorded=False,
        four_k_60_exists_in_hardware=False, reverse_patch_verified=True)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=b.Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        raise ValueError('Refusing to overwrite existing output')
    image, report = build((b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
