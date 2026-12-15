# SPDX-License-Identifier: GPL-3.0-or-later
"""S138 = exact S137 + application loader: the frame size page gets the row 'Apps: SNAKE.NKA'.

Choosing the row in movie mode (setting 0x158e == 1) starts a T-Kernel task (S27 recipe) that reads
A:\\SNAKE.NKA (format NKA1, tools/build_nka.py), checks the header and the CRC, relocates the image in
heap memory, cleans the cache and calls its entry with the service table (firewere fw/app_api.h).
Choosing the row again while the application runs sets its stop request.
The row handler changes no camera setting. Nothing runs at boot or in photo mode; without the file
the task ends at once (result -10 in RAM 0xd0395ee8).

Loader code: tools/nka/loader.c, compiled and linked at its final address (no .data / .bss).
RAM words 0xd0395ee0: run flag 'RUN1', stop request, last result, last log pointer.

--qemu-test appends a routine for emulator/diag_task_probe.py (not for the camera): it writes the
embedded HELLO.NKA as A:\\SNAKE.NKA and calls nka_spawn(); the application writes A:\\WDHELLO.BIN.

Proven in native QEMU: file read, the loader, the task, execution from heap memory (HELLO.NKA).
NOT camera-verified: the row handler result (page behaviour), drawing into the overlay, keys in the game.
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
import build_nka as nka  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import build_open_gate_s134 as s134  # noqa: E402
import build_open_gate_s136 as s136  # noqa: E402
from video_profiles_lab import assemble, constant as C  # noqa: E402

OUT_NAME = 'EG1630WB.BIN'
SOURCE = (b.ROOT/'output/open-gate-s137/EG1630WA.BIN',
          '593ed2fdcda4b7bbf39349f3c402759c8ea4e0feaeaefc625c85815b13155b4a')
STATE = 0xd0395ee0
APP_ROW = ('Apps: SNAKE.NKA', 0x3f, 0x2352)                  # label, text slot (S135 used it on the camera), row id
BZERO, PATH_SET, OPEN, WRITE, CLOSE = 0x10173018, 0x102e3642, 0x102e3646, 0x102924fa, 0x102e36d2


def pad4(data):
    return data + bytes(-len(data) % 4)


def label_stub(at, text):
    """label(r0 = force): fill the text slot; without force only while it is empty (S136 labels_stub)."""
    _, slot, _ = APP_ROW
    return assemble(f'''push {{r4,r5,r6,lr}};mov r4,r0;
        {C('r5', s136.TEXT_SLOT_TABLE + slot*12 + 4)}ldr r5,[r5];cmp r5,#0;beq skip;
        cmp r4,#0;bne fill;ldrb r1,[r5];cmp r1,#0;bne skip;
        fill:{C('r0', text)}movs r1,#{slot};movs r2,#0;{C('r12', s136.SET_TEXT | 1)}blx r12;
        skip:pop {{r4,r5,r6,pc}};''', at)


def init_stub(at, label, old):
    return assemble(f'''push {{r4,lr}};mov r4,r0;movs r0,#1;bl {label:#x};mov r0,r4;pop.w {{r4,lr}};
        {C('r12', old | 1)}bx r12;''', at)


def call(target):
    return f"movw r12,#{(target | 1) & 0xffff};movt r12,#{(target | 1) >> 16};blx r12;"


def qemu_stub(at, path, app, length, spawn):
    return assemble(f'''
        push {{r4,r5,r6,r7,lr}};sub sp,#0x74;
        mov r0,sp;movs r1,#0x30;{call(BZERO)}
        mov r0,sp;{C('r1', path)}{call(PATH_SET)}
        mov r0,sp;movw r1,#0x301;movs r2,#0;{call(OPEN)}
        ldr r0,[sp,#8];{C('r1', app)}{C('r2', length)}add r3,sp,#0x60;{call(WRITE)}
        mov r0,sp;{call(CLOSE)}
        {call(spawn)}
        add sp,#0x74;pop {{r4,r5,r6,r7,pc}};''', at)


def build(qemu_test=False):
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S137 (EG1630WA.BIN)')
    word = lambda at: struct.unpack_from('<I', source, at - b.BASE)[0]  # noqa: E731
    meta = struct.unpack_from('<6I', source, s136.SIZE_META - b.BASE)
    rows_at, events_at, count = meta[3], meta[4], meta[5] & 0xffff
    old_init = word(s136.SIZE_INIT_SLOT)
    jump_old = source[s136.OLD_ENSURE - b.BASE:s136.OLD_ENSURE - b.BASE + 8]
    old_ensure = struct.unpack('<I', jump_old[4:])[0]
    if count != 15 or meta[5] >> 16 != 7 or not old_init & 1 or jump_old != s134.jump(s136.OLD_ENSURE, old_ensure & ~1):
        raise ValueError('frame size page is not the S137 one')
    rows = source[rows_at - b.BASE:rows_at - b.BASE + 28*count]
    events = list(struct.unpack_from(f'<{count}I', source, events_at - b.BASE))
    template = bytearray(source[events[s136.INSERT_AT] - b.BASE:events[s136.INSERT_AT] - b.BASE + s136.EVENT_LEN])
    handlers = {struct.unpack_from('<I', template, k*16 + 4)[0] for k in s136.HANDLERS}   # noqa: F405
    if len(handlers) != 1:
        raise ValueError('Open Gate row event table changed')

    start = b.BASE + len(source) - 2
    lead = bytes(-start % 4)
    start += len(lead)
    blob = bytearray()
    where = {}

    def put(name, data):
        where[name] = start + len(blob)
        blob.extend(pad4(data))
        return where[name]

    code, symbols = nka.build_loader(start, STATE)
    put('loader', code)
    label, slot, row = APP_ROW
    put('text', label.encode('ascii') + b'\0')
    put('label', label_stub(start + len(blob), where['text']))
    put('init', init_stub(start + len(blob), where['label'], old_init & ~1))
    for index in s136.HANDLERS:
        struct.pack_into('<I', template, index*16 + 4, symbols['nka_menu'])
    put('app_table', bytes(template))
    put('rows', rows + struct.pack('<7I', slot, 0xffff, 0xffff, 1, 0x1200, 0xffff, row))
    put('events', struct.pack(f'<{count + 1}I', *events, where['app_table']))
    layout = None
    if qemu_test:
        app, _ = nka.build_app('hello')
        put('test_path', b'A:\\SNAKE.NKA\0')
        put('test_app', app)
        at = start + len(blob)
        stub = qemu_stub(at, where['test_path'], where['test_app'], len(app), symbols['nka_spawn'] & ~1)
        put('test', stub)
        layout = dict(logger=hex(at), logger_bytes=len(stub))

    edits = []

    def edit(at, new, note):
        edits.append(b.Edit(at - b.BASE, source[at - b.BASE:at - b.BASE + len(new)], new, note))

    edit(s136.SIZE_META + 12, struct.pack('<3I', where['rows'], where['events'], 0x70000 | (count + 1)),
         'frame size page: application row')
    # No early label for this slot: read at boot (S13 reader hook) the word 0xc201dcc0 stalled the QEMU boot
    # (output/diag-s138-loader-r0-early-label). S135 filled slot 0x3f at page init only and that worked on the camera.
    edit(s136.SIZE_INIT_SLOT, struct.pack('<I', where['init'] | 1), 'frame size page init: application label first')

    image, patch, changed = s127.apply(source, SOURCE[1], edits, lead + bytes(blob))
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S138-qemu-test' if qemu_test else 'S138',
        base='S137 EG1630WA + NKA1 application loader, row "Apps: SNAKE.NKA" in the frame size page',
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],
        sha256=b.sha(image), size=len(image), appended_bytes=len(image) - len(source),
        camera_verified=False, open_gate_verified=False,
        app_loader=dict(path='A:\\SNAKE.NKA', state=hex(STATE), gate='setting 0x158e == 1 (movie mode)',
                        symbols={k: hex(v) for k, v in symbols.items()}, stubs={k: hex(v) for k, v in where.items()},
                        row=dict(position=count, label=label, slot=hex(slot), row_id=hex(row)),
                        qemu='reports/s138/loader-probe.json'),
        open_items=['Camera: the row "Apps: SNAKE.NKA" is listed; choosing it does not disturb the page',
                    'Camera: with A:\\SNAKE.NKA the game is drawn and reacts to the keys (never run)',
                    'Camera: without the file nothing happens'],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    if layout:
        report.update(layout=layout, artifact_type='QEMU experiment, not for the camera')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--qemu-test', action='store_true')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    folder = 'diag-s138-loader' if a.qemu_test else 'open-gate-s138'
    out = (a.output or b.ROOT/'output'/folder/OUT_NAME).resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build(a.qemu_test)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), camera_verified=False)))


if __name__ == '__main__':
    main()

