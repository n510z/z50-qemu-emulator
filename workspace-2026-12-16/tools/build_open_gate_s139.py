# SPDX-License-Identifier: GPL-3.0-or-later
"""S139 = exact S138 + LCD crop released when the frozen record frame leaves the screen.

Camera, S138 (owner 2026-11-12 + USB timelines reports/s137/stop-1, stop-fine-1): for 3-5 s after a
record stop the preview is cropped and stretched, then it is right again.
Cause: the S135 hold keeps the record crop (source 600 + scaler 6/5) while "the request carries the
plane address of the last record frame". The field it compared (request +0xa4) reads 0 on the camera
in the record and in the preview, so the comparison always held and only the 150-request limit
released the crop (counter 0xd0395ecc ran 0 -> 0x96 in 5.3 s; plane 600 -> 720 at that moment).
Measured at the stop: the LCD plane address stays on one buffer for ~0.5 s (frozen record frame,
0-2 requests), then follows the preview ring at 30 requests/s.

S139: on the first request after the record geometry is gone the Y plane address that is on the
screen (LCD controller register, read only) is remembered; the crop is kept while that register still
shows it and dropped on the first request after the screen left that buffer. One preview frame
(the request that replaces the frozen frame) is still shown with the crop. Limit 45 requests.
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
import build_open_gate_s135 as s135  # noqa: E402
from video_profiles_lab import assemble, constant as C  # noqa: E402

OUT_NAME = 'EG1630WC.BIN'
SOURCE = (b.ROOT/'output/open-gate-s138/EG1630WB.BIN',
          '167d1d194ba1a0cdaf46f41e38be48fa84f59b9b4429d99f2c71473e7913b110')
HOLD_LIMIT = 45
PLANE_Y = 0x20140210                                         # + display object [4] (LCD 0x4000): Y plane address


def complete(at):
    """S135 complete() with the hold keyed on the plane that is on the screen."""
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
        {C('r7', s135.LAST)}
        {C('r1', s134.T1_REG)}ldr r1,[r1];{C('r2', s134.T1_RECORD)}cmp r1,r2;bne idle;
        {C('r1', s134.T2_REG)}ldr r1,[r1];{C('r2', s134.T2_RECORD)}cmp r1,r2;bne idle;
        movs r1,#0;str r1,[r7,#4];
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
        {C('r6', s134.DISPLAY)}ldr r6,[r6,#0x1c];cmp r6,#0;beq release;
        ldr r6,[r6,#4];{C('r2', PLANE_Y)}ldr r6,[r6,r2];
        cmp r1,#0;it eq;streq r6,[r7];
        adds r1,#1;str r1,[r7,#4];
        ldr r1,[r7];cmp r6,r1;beq check;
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


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S138 (EG1630WB.BIN)')
    word = lambda at: struct.unpack_from('<I', source, at - b.BASE)[0]  # noqa: E731
    old = {name: (at, word(at) & ~1) for name, at in (('plane_a', s134.PLANE_A + 4), ('plane_b', s134.PLANE_B + 6))}
    # both old stubs must call the same routine and be byte-identical to the S134 generator output
    routines = set()
    for name, (at, stub) in old.items():
        make = s134.plane_a_stub if name == 'plane_a' else s134.plane_b_stub
        for routine in range(stub - 0x400, stub, 2):
            if source[stub - b.BASE:stub - b.BASE + len(make(stub, routine))] == make(stub, routine):
                routines.add(routine)
                break
        else:
            raise ValueError(f'{name} stub is not the S135 one')
    if len(routines) != 1:
        raise ValueError('plane stubs do not share complete()')

    start = b.BASE + len(source) - 2
    lead = bytes(-start % 4)
    start += len(lead)
    blob = bytearray()
    where = {}

    def put(name, data):
        where[name] = start + len(blob)
        blob.extend(data + bytes(-len(data) % 4))
        return where[name]

    put('complete', complete(start))
    put('plane_a', s134.plane_a_stub(start + len(blob), where['complete']))
    put('plane_b', s134.plane_b_stub(start + len(blob), where['complete']))
    edits = [b.Edit(at - b.BASE, source[at - b.BASE:at - b.BASE + 4], struct.pack('<I', where[name] | 1),
                    f'LCD plane request ({name}) -> hold keyed on the plane on the screen')
             for name, (at, _) in old.items()]
    image, patch, changed = s127.apply(source, SOURCE[1], edits, lead + bytes(blob))
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S139', base='S138 EG1630WB + LCD crop released when the frozen record frame leaves the screen',
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],
        sha256=b.sha(image), size=len(image), appended_bytes=len(image) - len(source),
        camera_verified=False, open_gate_verified=False,
        lcd_hold=dict(first_address=hex(s135.LAST), counter=hex(s135.COUNT), limit=HOLD_LIMIT,
                      plane_register='display object [4] + 0x20140210 (LCD 0x20144210)',
                      old_complete=hex(routines.pop()), stubs={k: hex(v) for k, v in where.items()},
                      evidence=['reports/s137/stop-1', 'reports/s137/stop-fine-1']),
        open_items=['Camera: after a record stop the preview is right within about half a second',
                    'Camera: no right band on the frozen last record frame'],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/open-gate-s139'/OUT_NAME).resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), camera_verified=False)))


if __name__ == '__main__':
    main()
