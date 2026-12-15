# SPDX-License-Identifier: GPL-3.0-or-later
"""S135 = exact S134 + selectable 4K mode (Open Gate / stock 16:9) + LCD hold at record stop.

Camera, S134 (owner 2026-11-11): playback works, LCD fills the screen while recording. Left over:
a right band for about a second when the record stops, the preview shows less than the record frame,
and the owner wants the stock 4K modes next to Open Gate in the menu.

1. Mode switch. Two RAM words in the unused pool 0x1f (0xd0386e00..0xd0396e00, written by every
   build since S48): REQ (menu choice) and ACT (latched). Value 'N4K1' = stock 16:9 4K, anything
   else (RAM after power-on) = Open Gate, so a fresh boot behaves exactly like S134.
   ACT follows REQ only while the sensor request global 0xc18fae0c != 5 (not 4K movie), checked in
   the ch8 FIFO filler that runs every frame: the whole 4K setup always sees one consistent value.
   The choice therefore takes effect after leaving 4K movie view once (photo/video lever).
   With ACT = normal every baked Open Gate piece is bypassed and the stock data is served:
     sensor window stub (ch8 0x1006990c)      -> stock prologue
     RAW rows stub (0x101159d8)               -> stock prologue
     LCD full-screen rect stub (0x10168360)   -> stock instructions
     7 coded-width islands                    -> movw #3840
     T1 / T2 lookups (types 4 and 8)          -> stock record copies appended to the image
     mode row copy (0x103543c4 chain)         -> width 3216 -> 3840
     sensor mode column 0x1011b8e6            -> 12/13 (table 0x119a9f2e restored to identity;
                                                 Open Gate now adds 8 to the column: 20/21, the
                                                 same modes the S33 table edit selected)
   TG rows (S128 stub) pass by themselves: mode 13 programs 3174, the stub keys on 3728.
   Live-parameter and journal stubs are untouched (unarmed = stock, S99 control build).
   Player: 3840 class is stock, 3216 class is the S119 one; both stay.
2. Menu: the Movie quality page gets six rows (S13 technique): OpenGate High/Normal/Low and
   4K 16:9 High/Normal/Low. Every row has its own setter: REQ, then quality 0xb04 = 1/0/2 as S13.
   0xb04 keeps the camera-proven domain {0,1,2}; nothing new is stored in NVRAM.
3. LCD at record stop: S134 dropped the crop as soon as T1 left the record value, while the LCD
   still showed the last record frame. S135 keeps the crop while the request carries the plane
   address of the last record frame or T1 is not the 4K preview value yet (150 requests at most).
4. --preview: T2 type 4 (4K preview) step 9/2 -> 19/4, two phases, flat kernels (taps 10+9 = 19 =
   rows per cycle, the rule 9/2 and 5/3 obey). 782 * 19/4 = 3714 rows: the preview shows the
   record frame. Two phases never ran on the camera: separate experimental image.
Not camera-verified.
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
from video_profiles_lab import assemble, constant as C  # noqa: E402

OUT_NAME = {False: 'EG1630W7.BIN', True: 'EG1630W8.BIN'}
SOURCE = (b.ROOT/'output/open-gate-s134/EG1630W6.BIN',
          '33acca94133c4c0bcbdfd0d5bf5be78c0b47fa90b20c3773a1b68a6733336005')
STOCK = b.ROOT/'firmware/extracted/z50-eg-stock.bin'

REQ, ACT, LAST, COUNT = 0xd0395ec0, 0xd0395ec4, 0xd0395ec8, 0xd0395ecc
MAGIC = 0x314b344e                                           # 'N4K1'
SENSOR_REQUEST, REQUEST_4K = 0xc18fae0c, 5
HOLD_LIMIT = 150
T1_PREVIEW = 0x057815e0                                      # 4K preview, out 1400 | in 5600 (USB capture S131)

# literal words of existing hooks: (address, old stub)
CH8 = (0x10069910, 0x11e15779)
RAW = (0x101159dc, 0x11e13839)
RECT = (0x10168364, 0x11e15f15)
T1_LOOKUP = (0x10100f00, 0x11e14621)
T2_LOOKUP = (0x10100f28, 0x11e15f79)
MODE_ROW = (0x103543c8, 0x11e15e89)
ISLANDS = tuple((0x100bc218 + 8*i, 0x11e15b09 + 0x40*i, site, reg) for i, (site, reg) in enumerate(
    ((0x101230e4, 'r0'), (0x100abdca, 'r6'), (0x100b0188, 'r0'), (0x100b16a0, 'r0'),
     (0x10293602, 'lr'), (0x10297662, 'r2'), (0x102977b0, 'r3'))))
RECORDS = dict(t1_4=(0x1136cce4, 0x178), t1_8=(0x1136d14c, 0x178), t2_4=(0x1136df0c, 0x94), t2_8=(0x1136e0c8, 0x94))

COLUMN, COLUMN_RESUME = 0x1011b8e6, 0x1011b8f0               # sensor mode column of the request
COLUMN_OLD = bytes.fromhex('10b5017804464ff6ff70')           # push {r4,lr}; ldrb r1,[r0]; mov r4,r0; movw r0,#0xffff
MODE_TABLE = 0x119a9f2e

# quality page (build_video_v5 / build_safe S13)
METADATA, VTABLE = 0x11d89384, 0x1067d8c8
OLD_ROWS, OLD_EVENTS, OLD_INIT, OLD_ENSURE = 0x11e13518, 0x11e13578, 0x11e13438, 0x11e13178
STOCK_TABLE, TABLE_LEN, HANDLERS, SET_HIGH = 0x1118c5d4, 0xf0, (6, 7, 12), 0x10429cc0
UI_GET, UI_SET, MODE_QUERY = 0x1041e0f4, 0x1041e100, 0x1041dda8
SELECT_CURSOR, SELECT_CURRENT, SET_TEXT = 0x1041aa18, 0x1041cb70, 0x10413658
TEXT_SLOT_TABLE, QUALITY = 0xc201d9c8, 0xb04
# position: (label, slot, row id, quality value, normal)
MENU = (('OpenGate High 180', 0x3a, 0x16c6, 1, 0), ('OpenGate Normal 144', 0x3b, 0x16c7, 0, 0),
        ('OpenGate Low 72', 0x3c, 0x2350, 2, 0), ('4K 16:9 High 180', 0x3d, 0x2351, 1, 1),
        ('4K 16:9 Normal 144', 0x3e, 0x2352, 0, 1), ('4K 16:9 Low 72', 0x3f, 0x2353, 2, 1))

PREVIEW_NUM, PREVIEW_DEN = 19, 4
FLAT = {9: [14, 14, 14, 15, 14, 15, 14, 14, 14], 10: [13, 13, 13, 13, 12, 13, 13, 13, 13, 12]}
PREVIEW_TAPS = ([10, 9], [9, 10])


def pad4(code):
    return code + bytes(-len(code) % 4)


def leave(target):
    """Exit of a transparent wrapper entered with push {r0,r1,r2,r3}; mrs r2,apsr (r3 slot = pc)."""
    return f"{C('r1', target | 1)}str r1,[sp,#12];msr apsr_nzcvq,r2;pop {{r0,r1,r2,pc}};"


def enter(latch=False):
    code = 'push {r0,r1,r2,r3};mrs r2,apsr;'
    if latch:
        code += (f"{C('r0', SENSOR_REQUEST)}ldrb r0,[r0];cmp r0,#{REQUEST_4K};beq keep;"
                 f"{C('r0', REQ)}ldr r1,[r0];str r1,[r0,#4];keep:")
    return code + f"{C('r0', ACT)}ldr r0,[r0];{C('r1', MAGIC)}cmp r0,r1;beq normal;"


def ch8_stub(at):
    return assemble(f'''{enter(latch=True)}{leave(CH8[1])}
        normal:msr apsr_nzcvq,r2;pop {{r0,r1,r2,r3}};
        push {{r4,r5,r6,lr}};ldrd r2,r1,[r0,#0x2c];movs r5,#0;
        {C('r12', 0x10069914 | 1)}bx r12;''', at)


def raw_stub(at):
    return assemble(f'''{enter()}{leave(RAW[1])}
        normal:msr apsr_nzcvq,r2;pop {{r0,r1,r2,r3}};
        push {{r4,r5,r6,lr}};mov r4,r2;{C('r2', 0x20068500)}ldrh r3,[r1,#2];
        {C('r12', 0x101159e0 | 1)}bx r12;''', at)


def rect_stub(at):
    """Stock 0x10168360: ldrsh.w r0,[r4,#2]; lsls r1,r0,#31; beq 0x10168372 (r0, r1, r12 are free there: S106 stub)."""
    return assemble(f'''{enter()}{leave(RECT[1])}
        normal:msr apsr_nzcvq,r2;pop {{r0,r1,r2,r3}};
        ldrsh.w r0,[r4,#2];lsls r1,r0,#31;beq even;
        {C('r12', 0x10168368 | 1)}bx r12;
        even:{C('r12', 0x10168372 | 1)}bx r12;''', at)


def island_stub(at, old, site, reg):
    store = {'r0': 'movw r0,#3840;str r0,[sp];', 'r2': 'movw r0,#3840;str r0,[sp,#8];'}.get(reg, f'movw {reg},#3840;')
    return assemble(f'''{enter()}{leave(old & ~1)}
        normal:{store}{leave(site + 4)}''', at)


def lookup_stub(at, old, pairs):
    swap = ''.join(f"{C('r1', a)}cmp r0,r1;bne n{i};{C('r0', n)}b done;n{i}:" for i, (a, n) in enumerate(pairs))
    return assemble(f'''push {{r4,lr}};{C('r12', old)}blx r12;
        {C('r1', ACT)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;bne done;
        {swap}done:pop {{r4,pc}};''', at)


def mode_row_stub(at):
    return assemble(f'''push {{r4,lr}};mov r4,r1;{C('r12', MODE_ROW[1])}blx r12;
        {C('r1', ACT)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;bne done;
        ldrh r1,[r4];movw r2,#3216;cmp r1,r2;bne done;movw r1,#3840;strh r1,[r4];
        done:pop {{r4,pc}};''', at)


def column_stub(at):
    return assemble(f'''push {{r4,lr}};bl inner;
        {C('r1', ACT)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;beq done;
        cmp r0,#12;beq gate;cmp r0,#13;bne done;
        gate:adds r0,#8;
        done:pop {{r4,pc}};
        inner:push {{r4,lr}};ldrb r1,[r0];mov r4,r0;movw r0,#0xffff;
        {C('r12', COLUMN_RESUME | 1)}bx r12;''', at)


def complete(at):
    """S134 complete() + hold of the crop while the last record frame is still on the LCD."""
    return assemble(f'''
        push {{r0-r7,lr}};
        lsrs r1,r0,#30;beq out;
        ldrb r1,[r0];cmp r1,#4;bne out;
        {C('r7', s134.DISPLAY)}
        ldrb r1,[r7];cmp r1,#0;bne out;
        ldr r6,[r7,#0x28];cmp r6,#0;beq out;
        ldr r1,[r0,#0xc];cmp r1,#1;ite eq;addeq.w r4,r0,#0x10;addne.w r4,r6,#0x240;
        ldr r1,[r0,#0x18];cmp r1,#1;ite eq;addeq.w r5,r0,#0x1c;addne.w r5,r6,#0x248;
        movs r3,#0;
        ldr r1,[r0,#0x24];cmp r1,#1;bne registers;
        ldr r1,[r0,#0x28];tst r1,#0xff;beq known;
        movs r3,#2;
        bic r1,r1,#0xff000000;{C('r2', s134.SCALE_ON)}cmp r1,r2;bne known;
        ldrh r1,[r0,#0x2c];movw r2,#0x101;cmp r1,r2;bne known;
        movs r3,#1;b known;
        registers:
        ldr r1,[r7,#0x1c];cmp r1,#0;beq out;ldr r1,[r1,#4];{C('r2', 0x20140400)}add r1,r2;
        ldr r2,[r1];tst r2,#0xff;beq known;
        movs r3,#2;
        ldr r2,[r1,#4];movw r6,#0x1f1f;ands r2,r6;movw r6,#0x506;cmp r2,r6;bne known;
        ldr r2,[r1,#8];movw r6,#0x1f1f;ands r2,r6;movw r6,#0x101;cmp r2,r6;bne known;
        movs r3,#1;
        known:
        {C('r7', LAST)}
        {C('r1', s134.T1_REG)}ldr r1,[r1];{C('r2', s134.T1_RECORD)}cmp r1,r2;bne idle;
        {C('r1', s134.T2_REG)}ldr r1,[r1];{C('r2', s134.T2_RECORD)}cmp r1,r2;bne idle;
        ldr.w r1,[r0,#0xa4];str r1,[r7];movs r1,#0;str r1,[r7,#4];
        check:
        cmp r3,#2;beq out;
        {C('r2', s134.FULL)}
        ldr r1,[r5];cmp r1,#0;bne out;ldr r1,[r5,#4];cmp r1,r2;bne out;
        ldr r1,[r4];cmp r1,#0;bne out;
        {C('r6', s134.CROP)}
        ldr r1,[r4,#4];cmp r1,r2;beq crop;cmp r1,r6;bne out;
        crop:
        movs r1,#1;str r1,[r0,#0xc];str r1,[r0,#0x24];
        movs r1,#0;str r1,[r0,#0x10];str r6,[r0,#0x14];
        {C('r1', s134.SCALE_ON)}str r1,[r0,#0x28];movw r1,#0x101;strh r1,[r0,#0x2c];
        b out;
        idle:
        cmp r3,#1;bne source;
        ldr r1,[r7,#4];cmp r1,#{HOLD_LIMIT};bhs release;
        adds r1,#1;str r1,[r7,#4];
        ldr r1,[r7];ldr.w r6,[r0,#0xa4];cmp r6,r1;beq check;
        {C('r1', s134.T1_REG)}ldr r1,[r1];{C('r6', T1_PREVIEW)}cmp r1,r6;bne check;
        release:
        movs r1,#1;str r1,[r0,#0x24];
        {C('r1', s134.SCALE_OFF)}str r1,[r0,#0x28];movw r1,#0x101;strh r1,[r0,#0x2c];
        source:
        ldr r1,[r4];cmp r1,#0;bne out;
        ldr r1,[r4,#4];{C('r2', s134.CROP)}cmp r1,r2;bne out;
        movs r1,#1;str r1,[r0,#0xc];
        movs r1,#0;str r1,[r0,#0x10];{C('r1', s134.FULL)}str r1,[r0,#0x14];
        out:pop {{r0-r7,pc}};
    ''', at)


def labels_stub(at, texts):
    """labels(r0 = force): fill the six text slots.

    Without force (early call from the record reader, S13): the three S13 slots are refilled whenever they
    do not hold their label (camera-proven behaviour); the three new slots only while they are empty, so a
    stock page that happens to use them is never overwritten from live view."""
    body = ''
    for i, ((label, slot, _, _, _), text) in enumerate(zip(MENU, texts)):
        stale = (f"ldrb r1,[r5];cmp r1,#{ord(label[0])};bne f{i};ldrb r1,[r5,#9];cmp r1,#{ord(label[9])};beq s{i};"
                 if slot <= 0x3c else f"ldrb r1,[r5];cmp r1,#0;bne s{i};")
        body += (f"{C('r5', TEXT_SLOT_TABLE + slot*12 + 4)}ldr r5,[r5];cmp r5,#0;beq s{i};"
                 f"cmp r4,#0;bne f{i};{stale}"
                 f"f{i}:{C('r0', text)}movs r1,#{slot};movs r2,#0;{C('r12', SET_TEXT | 1)}blx r12;s{i}:")
    return assemble(f'push {{r4,r5,r6,lr}};mov r4,r0;{body}pop {{r4,r5,r6,pc}};', at)


def init_stub(at, labels, ids):
    return assemble(f'''
        push {{r4,r5,r6,lr}};mov r5,r0;movs r0,#1;bl {labels:#x};
        movw r0,#{QUALITY};{C('r12', UI_GET | 1)}blx r12;
        movs r4,#0;cmp r0,#0;it eq;moveq r4,#1;cmp r0,#2;it eq;moveq r4,#2;
        {C('r1', REQ)}ldr r1,[r1];{C('r2', MAGIC)}cmp r1,r2;it eq;addeq r4,#3;
        {C('r1', ids)}ldrh.w r4,[r1,r4,lsl #1];
        {C('r12', MODE_QUERY | 1)}blx r12;cmp r0,#1;beq current;
        mov r1,r4;mov r0,r5;{C('r12', SELECT_CURSOR | 1)}blx r12;
        current:mov r1,r4;mov r0,r5;movs r2,#1;{C('r12', SELECT_CURRENT | 1)}blx r12;
        pop {{r4,r5,r6,pc}};''', at)


def setter_stub(at, value, normal):
    return assemble(f'''{C('r2', REQ)}{C('r3', MAGIC if normal else 0)}str r3,[r2];
        movs r1,#{value};movw r0,#{QUALITY};{C('r12', UI_SET | 1)}bx r12;''', at)


def ensure_stub(at, labels):
    return assemble(f'push {{r0-r4,lr}};movs r0,#0;bl {labels:#x};pop {{r0-r4,pc}};', at)


def preview_record(old):
    """T2 type 4 with step 19/4: two phases per block, flat kernels, everything else as the 9/2 record."""
    r = bytearray(old)
    if r[4:8] != bytes([1, 1, 0, 4]) or r[0x78:0x80] != struct.pack('<4H', 2, 9, 1195, 2) or any(r[0x3c:0x44]):
        raise ValueError('T2 type 4 is not the S107 9/2 record')
    r[5] = len(PREVIEW_TAPS[0])
    for (taps_at, copy_at, coef_at), taps in zip(((0x1c, 0x24, 0x2c), (0x44, 0x4c, 0x54)), PREVIEW_TAPS):
        coef = [c for n in taps for c in FLAT[n]]
        if sum(taps) != 2*PREVIEW_NUM*len(taps)//PREVIEW_DEN or len(coef) > 24:
            raise ValueError('taps must cover the rows of one cycle')
        r[taps_at:taps_at + 8] = bytes(taps).ljust(8, b'\0')
        r[copy_at:copy_at + 8] = bytes(taps).ljust(8, b'\0')
        r[coef_at:coef_at + 24] = bytes(coef).ljust(24, b'\0')
    struct.pack_into('<H', r, 0x7a, PREVIEW_NUM)
    struct.pack_into('<H', r, 0x7e, PREVIEW_DEN)
    rows_out, rows_in = struct.unpack_from('<H', r, 0x6c)[0], struct.unpack_from('<H', r, 0x16)[0]
    if rows_out*PREVIEW_NUM/PREVIEW_DEN > rows_in:
        raise ValueError('preview reads past its input')
    return bytes(r)


def build(preview=False):
    source = SOURCE[0].read_bytes()
    stock = STOCK.read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0) or b.sha(stock) != b.EG_SHA:
        raise ValueError('Requires exact saved S134 (EG1630W6.BIN) and the stock EG')
    word = lambda at, image=source: struct.unpack_from('<I', image, at - b.BASE)[0]  # noqa: E731
    for at, old in (CH8, RAW, RECT, T1_LOOKUP, T2_LOOKUP, MODE_ROW) + tuple(i[:2] for i in ISLANDS):
        if word(at) != old or source[at - 4 - b.BASE:at - b.BASE] != bytes.fromhex('dff800f0'):
            raise ValueError(f'hook literal {at:#x} is not {old:#x}')
    for image in (source, stock):
        if image[COLUMN - b.BASE:COLUMN - b.BASE + 10] != COLUMN_OLD:
            raise ValueError('sensor mode column function changed')
    if any(stock[MODE_TABLE - b.BASE + 24*r:MODE_TABLE - b.BASE + 24*r + 24] != bytes(range(24)) for r in range(3)):
        raise ValueError('stock sensor mode table is not the identity')
    if struct.unpack_from('<6I', source, METADATA - b.BASE) != (0x1008, 0x11289770, 0x11180668, OLD_ROWS, OLD_EVENTS, 0x20003) \
            or word(VTABLE) != OLD_INIT | 1:
        raise ValueError('quality page is not the S13 one')
    table = bytearray(source[STOCK_TABLE - b.BASE:STOCK_TABLE - b.BASE + TABLE_LEN])
    if [i for i in range(TABLE_LEN//16) if struct.unpack_from('<I', table, i*16 + 4)[0] == SET_HIGH | 1] != list(HANDLERS):
        raise ValueError('quality event table changed')

    start = b.BASE + len(source) - 2
    lead = bytes(-start % 4)
    start += len(lead)
    blob = bytearray()
    where = {}

    def put(name, data):
        where[name] = start + len(blob)
        blob.extend(pad4(data))
        return where[name]

    def code(name, make, *args):
        return put(name, make(start + len(blob), *args))

    # stock records served in normal mode
    for name, (at, size) in RECORDS.items():
        put('stock_' + name, stock[at - b.BASE:at - b.BASE + size])
    code('ch8', ch8_stub)
    code('raw', raw_stub)
    code('rect', rect_stub)
    for i, (_, old, site, reg) in enumerate(ISLANDS):
        code(f'island{i}', island_stub, old, site, reg)
    code('t1', lookup_stub, T1_LOOKUP[1], [(RECORDS[k][0], where['stock_' + k]) for k in ('t1_4', 't1_8')])
    code('t2', lookup_stub, T2_LOOKUP[1], [(RECORDS[k][0], where['stock_' + k]) for k in ('t2_4', 't2_8')])
    code('mode_row', mode_row_stub)
    code('column', column_stub)
    code('complete', complete)
    code('plane_a', s134.plane_a_stub, where['complete'])
    code('plane_b', s134.plane_b_stub, where['complete'])
    # menu
    texts = [put(f'text{i}', label.encode('ascii') + b'\0') for i, (label, *_) in enumerate(MENU)]
    order = {(v, n): row for _, _, row, v, n in MENU}
    put('ids', struct.pack('<6H', *(order[(v, n)] for n in (0, 1) for v in (1, 0, 2))))
    code('labels', labels_stub, texts)
    code('init', init_stub, where['labels'], where['ids'])
    code('ensure', ensure_stub, where['labels'])
    tables = []
    for i, (_, _, _, value, normal) in enumerate(MENU):
        setter = code(f'setter{i}', setter_stub, value, normal)
        t = bytearray(table)
        for index in HANDLERS:
            struct.pack_into('<I', t, index*16 + 4, setter | 1)
        tables.append(put(f'table{i}', bytes(t)))
    put('rows', b''.join(struct.pack('<7I', slot, 0xffff, 0xffff, 1, 0x1200, 0xffff, row) for _, slot, row, _, _ in MENU))
    put('events', struct.pack('<6I', *tables))

    edits = []

    def edit(at, new, note):
        edits.append(b.Edit(at - b.BASE, source[at - b.BASE:at - b.BASE + len(new)], new, note))

    def repoint(at, name, note):
        edit(at, struct.pack('<I', where[name] | 1), note)

    repoint(CH8[0], 'ch8', 'ch8 FIFO filler: latch the mode, stock prologue in normal 4K')
    repoint(RAW[0], 'raw', 'RAW rows stub bypassed in normal 4K')
    repoint(RECT[0], 'rect', 'LCD full-screen rect bypassed in normal 4K')
    for i, (at, *_ ) in enumerate(ISLANDS):
        repoint(at, f'island{i}', f'coded width island {i}: 3840 in normal 4K')
    repoint(T1_LOOKUP[0], 't1', 'T1 lookup: stock type 4/8 records in normal 4K')
    repoint(T2_LOOKUP[0], 't2', 'T2 lookup: stock type 4/8 records in normal 4K')
    repoint(MODE_ROW[0], 'mode_row', 'mode row copy: width 3840 in normal 4K')
    edit(COLUMN, s134.jump(COLUMN, where['column']), 'sensor mode column: +8 (modes 20/21) in Open Gate')
    for row in range(3):
        edit(MODE_TABLE + 24*row + 12, bytes([12, 13]), f'sensor mode table row {row}: identity again')
    edit(s134.PLANE_A + 4, struct.pack('<I', where['plane_a'] | 1), 'LCD plane request (apply path) -> hold version')
    edit(s134.PLANE_B + 6, struct.pack('<I', where['plane_b'] | 1), 'LCD plane request (layer path) -> hold version')
    edit(METADATA + 12, struct.pack('<3I', where['rows'], where['events'], 0x20006), 'quality page: six rows')
    edit(VTABLE, struct.pack('<I', where['init'] | 1), 'quality page init: six labels, row by mode and quality')
    edit(OLD_ENSURE, s134.jump(OLD_ENSURE, where['ensure']), 'early labels -> six-slot version')
    if preview:
        at, size = RECORDS['t2_4']
        old = source[at - b.BASE:at - b.BASE + size]
        new = preview_record(old)
        edits.extend(b.Edit(at - b.BASE + i, old[i:i + 1], new[i:i + 1], f'T2 type 4 preview 19/4 +{i:#x}')
                     for i in range(size) if old[i] != new[i])

    image, patch, changed = s127.apply(source, SOURCE[1], edits, lead + bytes(blob))
    s127.check_width(image, 3216)
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S135P' if preview else 'S135',
        base='S134 EG1630W6 + 4K mode switch (Open Gate / stock 16:9) + six-row quality page + LCD hold at stop'
             + (' + preview 19/4' if preview else ''),
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],
        sha256=b.sha(image), size=len(image), appended_bytes=len(image) - len(source),
        camera_verified=False, open_gate_verified=False,
        mode_switch=dict(request=hex(REQ), active=hex(ACT), normal_magic=hex(MAGIC), default='Open Gate',
                         latch=f'[{SENSOR_REQUEST:#x}] != {REQUEST_4K} in the ch8 FIFO filler',
                         stubs={k: hex(v) for k, v in where.items() if not k.startswith(('text', 'table'))}),
        menu=[dict(position=i, label=label, slot=hex(slot), row_id=hex(row), quality=value, mode='4K 16:9' if normal else 'Open Gate')
              for i, (label, slot, row, value, normal) in enumerate(MENU)],
        lcd_hold=dict(last_address=hex(LAST), counter=hex(COUNT), limit=HOLD_LIMIT, preview_t1=hex(T1_PREVIEW)),
        preview=dict(step=f'{PREVIEW_NUM}/{PREVIEW_DEN}', taps=PREVIEW_TAPS, rows=782*PREVIEW_NUM/PREVIEW_DEN) if preview else 'S107 9/2',
        known_residuals=[
            'the mode choice is kept in RAM: after power-on the camera is in Open Gate',
            'a new choice applies after leaving 4K movie view once (photo/video lever)',
            'thumbnail of an Open Gate clip (still shown before Play) keeps the right band: it is made from the 3840 frame',
            'HDMI and EVF keep the right band while recording Open Gate',
        ],
        open_items=[
            'Camera: Open Gate rows record 3216x2160 as S134; 16:9 rows record stock 3840x2160',
            'Camera: no band on the LCD for the second after the record stops',
            'Camera: six labelled rows in Movie quality; photo and 1080p unchanged',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--preview', action='store_true')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/('output/open-gate-s135p' if a.preview else 'output/open-gate-s135')/OUT_NAME[a.preview]).resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build(a.preview)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), camera_verified=False)))


if __name__ == '__main__':
    main()
