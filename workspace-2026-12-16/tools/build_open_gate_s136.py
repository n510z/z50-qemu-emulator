# SPDX-License-Identifier: GPL-3.0-or-later
"""S136 = exact S134 + S135 mode switch reworked after the S135P camera report (owner 2026-11-11).

Camera, S135P: six-row quality page and both modes work, preview 19/4 (two phases) works. Asked for:
stock 4K as the power-on default, the Open Gate choice in the frame size page instead of the quality
page, and no surprise switch of the preview after a record stop.

1. Polarity. RAM word 'OGT1' = Open Gate, anything else (RAM after power-on) = stock 16:9 4K.
   REQ/ACT words, the latch in the ch8 FIFO filler and every bypass wrapper are the S135 ones with
   the test reversed.
2. Menu. The quality page stays the S13 one (three rows). The frame size page 0x11d8936c gets two
   rows after the three 2160 rows: '3216x2160 30p OG' and '3216x2160 25p OG' (text slots 0x3d/0x3e,
   row ids 0x2350/0x2351). Their setters store REQ = 'OGT1' and run the stock 2160 30p / 25p setter
   (triple {2, 4|5, 0} through 0x1041e108). The three stock 2160 rows get setters that clear REQ first.
   Page init 0x10428768 is replaced by a copy that marks the Open Gate row when REQ says so.
3. Immediate switch. S135 applied a new choice only after the sensor request left 4K (lever), and,
   by the owner's report, at the next record stop. When the chosen mode differs from the active one
   the setter first sets the 1080p size of the same frame rate, then the 4K one: the stock size change
   restarts live view through request 6, where ACT latches REQ. Not camera-verified; if the camera
   merges the two changes the choice waits for the lever as in S135.
4. --no-preview leaves T2 type 4 at 9/2 (S135); default is the camera-proven 19/4 of S135P.
LCD hold at record stop: S135 code, unchanged.
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import build_open_gate_s134 as s134  # noqa: E402
from build_open_gate_s135 import *  # noqa: E402,F401,F403  constants, complete(), preview_record(), leave(), pad4()
from video_profiles_lab import assemble, constant as C  # noqa: E402

OUT_NAME = 'EG1630W9.BIN'
MAGIC = 0x3154474f                                           # 'OGT1' = Open Gate
KICK = 0xd0395ed0                                            # scratch triple of the intermediate size

# frame size page
SIZE_META = 0x11d8936c
SIZE_META_OLD = (0x1000, 0x112897e0, 0x11180608, 0x11187764, 0x111a8f68, 0x7000d)
SIZE_INIT_SLOT, SIZE_INIT = 0x1067d8b4, 0x10428768
SIZE_ROWS, EVENT_LEN = 13, 0x100
SIZE_KEYS, SIZE_IDS, SIZE_SET, SIZE_BUFFER = 0x106751f8, 0xc1834f78, 0x1041e108, 0xc202dd38
ROW_ENABLE, ROW_STATE, SIZE_KEY, TABLE_FIND = 0x1041cc78, 0x1042294c, 0x1041834c, 0x1048f6f0
ENABLES = ((0x4b, 0x1859), (0x4c, 0x185a), (0x4d, 0x185b), (0x49, 0x187c), (0x4a, 0x187d))
# stock rows 0..2: (row id, setter, rate code); 1080p row of the same rate = triple {1, rate, 0}
STOCK_4K = ((0x1846, 0x10429b8a, 4), (0x1847, 0x10429ba0, 5), (0x1848, 0x10429bb6, 6))
# new rows: (label, text slot, row id, stock row it stands for)
GATE_ROWS = (('3216x2160 30p OG', 0x3d, 0x2350, 0), ('3216x2160 25p OG', 0x3e, 0x2351, 1))
INSERT_AT = 3
ENSURE_RESUME = OLD_ENSURE + 10                              # noqa: F405  after push; movw r4; movt r4


def enter(latch=False):
    code = 'push {r0,r1,r2,r3};mrs r2,apsr;'
    if latch:
        code += (f"{C('r0', SENSOR_REQUEST)}ldrb r0,[r0];cmp r0,#{REQUEST_4K};beq keep;"   # noqa: F405
                 f"{C('r0', REQ)}ldr r1,[r0];str r1,[r0,#4];keep:")                        # noqa: F405
    return code + f"{C('r0', ACT)}ldr r0,[r0];{C('r1', MAGIC)}cmp r0,r1;bne normal;"       # noqa: F405


def ch8_stub(at):
    return assemble(f'''{enter(latch=True)}{leave(CH8[1])}
        normal:msr apsr_nzcvq,r2;pop {{r0,r1,r2,r3}};
        push {{r4,r5,r6,lr}};ldrd r2,r1,[r0,#0x2c];movs r5,#0;
        {C('r12', 0x10069914 | 1)}bx r12;''', at)            # noqa: F405


def raw_stub(at):
    return assemble(f'''{enter()}{leave(RAW[1])}
        normal:msr apsr_nzcvq,r2;pop {{r0,r1,r2,r3}};
        push {{r4,r5,r6,lr}};mov r4,r2;{C('r2', 0x20068500)}ldrh r3,[r1,#2];
        {C('r12', 0x101159e0 | 1)}bx r12;''', at)            # noqa: F405


def rect_stub(at):
    return assemble(f'''{enter()}{leave(RECT[1])}
        normal:msr apsr_nzcvq,r2;pop {{r0,r1,r2,r3}};
        ldrsh.w r0,[r4,#2];lsls r1,r0,#31;beq even;
        {C('r12', 0x10168368 | 1)}bx r12;
        even:{C('r12', 0x10168372 | 1)}bx r12;''', at)       # noqa: F405


def island_stub(at, old, site, reg):
    store = {'r0': 'movw r0,#3840;str r0,[sp];', 'r2': 'movw r0,#3840;str r0,[sp,#8];'}.get(reg, f'movw {reg},#3840;')
    return assemble(f'''{enter()}{leave(old & ~1)}
        normal:{store}{leave(site + 4)}''', at)              # noqa: F405


def lookup_stub(at, old, pairs):
    swap = ''.join(f"{C('r1', a)}cmp r0,r1;bne n{i};{C('r0', n)}b done;n{i}:" for i, (a, n) in enumerate(pairs))
    return assemble(f'''push {{r4,lr}};{C('r12', old)}blx r12;
        {C('r1', ACT)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;beq done;
        {swap}done:pop {{r4,pc}};''', at)                    # noqa: F405


def mode_row_stub(at):
    return assemble(f'''push {{r4,lr}};mov r4,r1;{C('r12', MODE_ROW[1])}blx r12;
        {C('r1', ACT)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;beq done;
        ldrh r1,[r4];movw r2,#3216;cmp r1,r2;bne done;movw r1,#3840;strh r1,[r4];
        done:pop {{r4,pc}};''', at)                          # noqa: F405


def column_stub(at):
    return assemble(f'''push {{r4,lr}};bl inner;
        {C('r1', ACT)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;bne done;
        cmp r0,#12;beq gate;cmp r0,#13;bne done;
        gate:adds r0,#8;
        done:pop {{r4,pc}};
        inner:push {{r4,lr}};ldrb r1,[r0];mov r4,r0;movw r0,#0xffff;
        {C('r12', COLUMN_RESUME | 1)}bx r12;''', at)         # noqa: F405


def labels_stub(at, texts):
    """labels(r0 = force): fill the two text slots; without force only while a slot is empty."""
    body = ''
    for i, ((_, slot, _, _), text) in enumerate(zip(GATE_ROWS, texts)):
        body += (f"{C('r5', TEXT_SLOT_TABLE + slot*12 + 4)}ldr r5,[r5];cmp r5,#0;beq s{i};"   # noqa: F405
                 f"cmp r4,#0;bne f{i};ldrb r1,[r5];cmp r1,#0;bne s{i};"
                 f"f{i}:{C('r0', text)}movs r1,#{slot};movs r2,#0;{C('r12', SET_TEXT | 1)}blx r12;s{i}:")  # noqa: F405
    return assemble(f'push {{r4,r5,r6,lr}};mov r4,r0;{body}pop {{r4,r5,r6,pc}};', at)


def ensure_stub(at, labels):
    """Early labels (S13 reader hook): ours first, then the S13 routine from its displaced prologue."""
    return assemble(f'''push {{r0-r4,lr}};movs r0,#0;bl {labels:#x};pop.w {{r0-r4,lr}};
        push {{r0-r4,lr}};movw r4,#0xdc84;movt r4,#0xc201;
        {C('r12', ENSURE_RESUME | 1)}bx r12;''', at)


def init_stub(at, labels):
    """Stock 0x10428768 with the Open Gate row marked when REQ = 'OGT1' and the size is 2160 30p / 25p."""
    enable = ''.join(f"movs r0,#{state};mov r1,r4;{C('r12', ROW_STATE | 1)}blx r12;mov r2,r0;"
                     f"movw r1,#{row};mov r0,r4;{C('r12', ROW_ENABLE | 1)}blx r12;" for state, row in ENABLES)
    gate = ''.join(f"movw r1,#{STOCK_4K[stock][0]};cmp r5,r1;bne g{i};movw r5,#{row};b select;g{i}:"
                   for i, (_, _, row, stock) in enumerate(GATE_ROWS))
    return assemble(f'''
        push {{r4,r5,r6,lr}};mov r4,r0;movs r0,#1;bl {labels:#x};
        {enable}
        movw r0,#0xb03;{C('r12', UI_GET | 1)}blx r12;uxtb r6,r0;
        movw r0,#0xb01;{C('r12', UI_GET | 1)}blx r12;uxtb r5,r0;
        movw r0,#0xb02;{C('r12', UI_GET | 1)}blx r12;mov r2,r6;mov r1,r5;uxtb r0,r0;
        {C('r12', SIZE_KEY | 1)}blx r12;
        movs r3,#0;mov r2,r0;{C('r0', SIZE_KEYS)}movs r1,#{SIZE_ROWS};{C('r12', TABLE_FIND | 1)}blx r12;
        {C('r1', SIZE_KEYS)}add.w r0,r1,r0,lsl #3;ldrh r5,[r0,#4];
        {C('r1', REQ)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;bne select;
        {gate}
        select:{C('r12', MODE_QUERY | 1)}blx r12;cmp r0,#1;beq current;
        mov r1,r5;mov r0,r4;{C('r12', SELECT_CURSOR | 1)}blx r12;
        current:mov r1,r5;mov r0,r4;movs r2,#1;{C('r12', SELECT_CURRENT | 1)}blx r12;
        pop {{r4,r5,r6,pc}};''', at)                         # noqa: F405


def setter_stub(at, gate, stock):
    """REQ, the 1080p size of the same rate when the active mode differs, then the stock 2160 setter."""
    _, target, rate = STOCK_4K[stock]
    differs = 'beq go' if gate else 'bne go'                 # gate row: ACT already gate; stock row: ACT not gate
    return assemble(f'''
        {C('r2', REQ)}{C('r3', MAGIC)}ldr r1,[r2,#4];{'str r3,[r2];' if gate else 'movs r0,#0;str r0,[r2];'}
        cmp r1,r3;{differs};
        push {{r4,lr}};{C('r1', KICK)}movs r0,#1;str r0,[r1];movs r0,#{rate};str r0,[r1,#4];movs r0,#0;str r0,[r1,#8];
        movs r2,#3;{C('r0', SIZE_IDS)}{C('r12', SIZE_SET | 1)}blx r12;pop.w {{r4,lr}};
        go:{C('r12', target | 1)}bx r12;''', at)             # noqa: F405


def build(preview=False):
    source = SOURCE[0].read_bytes()                          # noqa: F405
    stock = STOCK.read_bytes()                               # noqa: F405
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0) or b.sha(stock) != b.EG_SHA:   # noqa: F405
        raise ValueError('Requires exact saved S134 (EG1630W6.BIN) and the stock EG')
    word = lambda at, image=source: struct.unpack_from('<I', image, at - b.BASE)[0]  # noqa: E731
    for at, old in (CH8, RAW, RECT, T1_LOOKUP, T2_LOOKUP, MODE_ROW) + tuple(i[:2] for i in ISLANDS):   # noqa: F405
        if word(at) != old or source[at - 4 - b.BASE:at - b.BASE] != bytes.fromhex('dff800f0'):
            raise ValueError(f'hook literal {at:#x} is not {old:#x}')
    for image in (source, stock):
        if image[COLUMN - b.BASE:COLUMN - b.BASE + 10] != COLUMN_OLD:   # noqa: F405
            raise ValueError('sensor mode column function changed')
    if struct.unpack_from('<6I', source, SIZE_META - b.BASE) != SIZE_META_OLD or word(SIZE_INIT_SLOT) != SIZE_INIT | 1:
        raise ValueError('frame size page is not the stock one')
    if source[OLD_ENSURE - b.BASE:OLD_ENSURE - b.BASE + 10] != \
            assemble('push {r0-r4,lr};movw r4,#0xdc84;movt r4,#0xc201;', OLD_ENSURE):   # noqa: F405
        raise ValueError('S13 early label routine changed')
    rows = [source[SIZE_META_OLD[3] - b.BASE + 28*i:SIZE_META_OLD[3] - b.BASE + 28*i + 28] for i in range(SIZE_ROWS)]
    events = list(struct.unpack_from(f'<{SIZE_ROWS}I', source, SIZE_META_OLD[4] - b.BASE))
    tables = [bytearray(source[e - b.BASE:e - b.BASE + EVENT_LEN]) for e in events[:3]]
    for i, (row, setter, _) in enumerate(STOCK_4K):
        if struct.unpack_from('<7I', rows[i])[6] != row or \
                [k for k in range(EVENT_LEN//16) if struct.unpack_from('<I', tables[i], k*16 + 4)[0] == setter | 1] != list(HANDLERS):   # noqa: F405
            raise ValueError(f'frame size row {i} changed')

    start = b.BASE + len(source) - 2
    lead = bytes(-start % 4)
    start += len(lead)
    blob = bytearray()
    where = {}

    def put(name, data):
        where[name] = start + len(blob)
        blob.extend(pad4(data))                              # noqa: F405
        return where[name]

    def code(name, make, *args):
        return put(name, make(start + len(blob), *args))

    for name, (at, size) in RECORDS.items():                 # noqa: F405
        put('stock_' + name, stock[at - b.BASE:at - b.BASE + size])
    code('ch8', ch8_stub)
    code('raw', raw_stub)
    code('rect', rect_stub)
    for i, (_, old, site, reg) in enumerate(ISLANDS):        # noqa: F405
        code(f'island{i}', island_stub, old, site, reg)
    code('t1', lookup_stub, T1_LOOKUP[1], [(RECORDS[k][0], where['stock_' + k]) for k in ('t1_4', 't1_8')])   # noqa: F405
    code('t2', lookup_stub, T2_LOOKUP[1], [(RECORDS[k][0], where['stock_' + k]) for k in ('t2_4', 't2_8')])   # noqa: F405
    code('mode_row', mode_row_stub)
    code('column', column_stub)
    code('complete', complete)                               # noqa: F405
    code('plane_a', s134.plane_a_stub, where['complete'])
    code('plane_b', s134.plane_b_stub, where['complete'])
    # frame size page
    texts = [put(f'text{i}', label.encode('ascii') + b'\0') for i, (label, *_) in enumerate(GATE_ROWS)]
    code('labels', labels_stub, texts)
    code('ensure', ensure_stub, where['labels'])
    code('init', init_stub, where['labels'])
    new_events = []
    for i in range(3):                                       # stock 2160 rows: clear REQ first
        setter = code(f'stock_setter{i}', setter_stub, False, i)
        for index in HANDLERS:                               # noqa: F405
            struct.pack_into('<I', tables[i], index*16 + 4, setter | 1)
        new_events.append(put(f'stock_table{i}', bytes(tables[i])))
    new_events += events[3:]
    gate_rows = []
    for i, (_, slot, row, stock_row) in enumerate(GATE_ROWS):
        setter = code(f'gate_setter{i}', setter_stub, True, stock_row)
        t = bytearray(source[events[stock_row] - b.BASE:events[stock_row] - b.BASE + EVENT_LEN])
        for index in HANDLERS:                               # noqa: F405
            struct.pack_into('<I', t, index*16 + 4, setter | 1)
        new_events.insert(INSERT_AT + i, put(f'gate_table{i}', bytes(t)))
        gate_rows.append(struct.pack('<7I', slot, 0xffff, 0xffff, 1, 0x1200, 0xffff, row))
    put('rows', b''.join(rows[:INSERT_AT] + gate_rows + rows[INSERT_AT:]))
    put('events', struct.pack(f'<{len(new_events)}I', *new_events))

    edits = []

    def edit(at, new, note):
        edits.append(b.Edit(at - b.BASE, source[at - b.BASE:at - b.BASE + len(new)], new, note))

    def repoint(at, name, note):
        edit(at, struct.pack('<I', where[name] | 1), note)

    repoint(CH8[0], 'ch8', 'ch8 FIFO filler: latch the mode, stock prologue in normal 4K')            # noqa: F405
    repoint(RAW[0], 'raw', 'RAW rows stub bypassed in normal 4K')                                    # noqa: F405
    repoint(RECT[0], 'rect', 'LCD full-screen rect bypassed in normal 4K')                           # noqa: F405
    for i, (at, *_) in enumerate(ISLANDS):                                                           # noqa: F405
        repoint(at, f'island{i}', f'coded width island {i}: 3840 in normal 4K')
    repoint(T1_LOOKUP[0], 't1', 'T1 lookup: stock type 4/8 records in normal 4K')                    # noqa: F405
    repoint(T2_LOOKUP[0], 't2', 'T2 lookup: stock type 4/8 records in normal 4K')                    # noqa: F405
    repoint(MODE_ROW[0], 'mode_row', 'mode row copy: width 3840 in normal 4K')                       # noqa: F405
    edit(COLUMN, s134.jump(COLUMN, where['column']), 'sensor mode column: +8 (modes 20/21) in Open Gate')   # noqa: F405
    for row in range(3):
        edit(MODE_TABLE + 24*row + 12, bytes([12, 13]), f'sensor mode table row {row}: identity again')   # noqa: F405
    edit(s134.PLANE_A + 4, struct.pack('<I', where['plane_a'] | 1), 'LCD plane request (apply path) -> hold version')
    edit(s134.PLANE_B + 6, struct.pack('<I', where['plane_b'] | 1), 'LCD plane request (layer path) -> hold version')
    edit(SIZE_META + 12, struct.pack('<3I', where['rows'], where['events'], 0x70000 | len(new_events)),
         'frame size page: two Open Gate rows')
    repoint(SIZE_INIT_SLOT, 'init', 'frame size page init: labels, Open Gate row marked')
    edit(OLD_ENSURE, s134.jump(OLD_ENSURE, where['ensure']), 'early labels: Open Gate slots, then the S13 routine')   # noqa: F405
    if preview:
        at, size = RECORDS['t2_4']                           # noqa: F405
        old = source[at - b.BASE:at - b.BASE + size]
        new = preview_record(old)                            # noqa: F405
        edits.extend(b.Edit(at - b.BASE + i, old[i:i + 1], new[i:i + 1], f'T2 type 4 preview 19/4 +{i:#x}')
                     for i in range(size) if old[i] != new[i])

    image, patch, changed = s127.apply(source, SOURCE[1], edits, lead + bytes(blob))   # noqa: F405
    s127.check_width(image, 3216)
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))   # noqa: F405
    report.update(patch)
    report.update(
        step='S136' if preview else 'S136-no-preview',
        base='S134 EG1630W6 + 4K mode switch (default stock 4K) + Open Gate rows in the frame size page + LCD hold at stop'
             + (' + preview 19/4' if preview else ''),
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],   # noqa: F405
        sha256=b.sha(image), size=len(image), appended_bytes=len(image) - len(source),
        camera_verified=False, open_gate_verified=False,
        mode_switch=dict(request=hex(REQ), active=hex(ACT), gate_magic=hex(MAGIC), default='stock 4K',   # noqa: F405
                         latch=f'[{SENSOR_REQUEST:#x}] != {REQUEST_4K} in the ch8 FIFO filler',        # noqa: F405
                         kick='1080p of the same rate before the 2160 setter when REQ != ACT',
                         stubs={k: hex(v) for k, v in where.items() if not k.startswith('text')}),
        menu=[dict(position=INSERT_AT + i, label=label, slot=hex(slot), row_id=hex(row), stands_for=hex(STOCK_4K[stock_row][0]))
              for i, (label, slot, row, stock_row) in enumerate(GATE_ROWS)],
        lcd_hold=dict(last_address=hex(LAST), counter=hex(COUNT), limit=HOLD_LIMIT, preview_t1=hex(T1_PREVIEW)),   # noqa: F405
        preview=dict(step=f'{PREVIEW_NUM}/{PREVIEW_DEN}', taps=PREVIEW_TAPS) if preview else 'S107 9/2',     # noqa: F405
        known_residuals=[
            'the mode choice is kept in RAM: after power-on the camera is in stock 4K',
            'Open Gate exists for 30p and 25p only; 2160 24p is always stock',
            'thumbnail of an Open Gate clip (still shown before Play) keeps the right band',
            'HDMI and EVF keep the right band while recording Open Gate',
        ],
        open_items=[
            'Camera: frame size page shows 15 rows, the two Open Gate rows carry their labels',
            'Camera: choosing an Open Gate row switches the preview at once (1080p step), else after the lever',
            'Camera: Open Gate 25p records (never shot)',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--no-preview', action='store_true')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/open-gate-s136'/OUT_NAME).resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build(not a.no_preview)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), camera_verified=False)))


if __name__ == '__main__':
    main()
