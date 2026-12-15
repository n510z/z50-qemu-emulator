# SPDX-License-Identifier: GPL-3.0-or-later
"""S134 = exact S131 + in-camera playback of 3216x2160 + full-screen LCD while recording.

Two faults, both traced to native code that S131 does not change (docs/research/S134-RU.md):

1. Playback black screen (S131 camera report 2026-11-11, 1080p plays, 3216x2160 does not).
   FUN_104b428c(movie W, H, 0, panel rect, out) fits a movie that it ASSUMES to be 16:9 into the
   panel rect. It compares W*100/H with the panel ratio (LCD 720x480 = 150):
       movie >= panel -> height = (panel W / 16) * 9          (letterbox 720x405)
       movie <  panel -> width  = (panel H / 9) * 16 = 848    (never happens for 16:9 on this LCD)
   and then centres with unsigned arithmetic. 3248x2160 = 150 and 3296 = 152 took the letterbox
   branch (S122/S127 played); 3216x2160 = 148 is the first coded width below 3:2, so the rect became
   848 wide in a 720 panel -> left = (720 - 848)/2 as unsigned -> garbage rect -> black.
   Fix: in the "movie narrower than the panel" branch the 16:9 width is used only when it fits the
   rect, otherwise the whole rect is kept (720x480: the 3:2 clip fills the LCD).

2. LCD slideshow of S132/S133. The LCD video plane goes through FUN_1024b826 / FUN_1024d448, which
   natively accept a source rect and a scaler ratio in the request and VALIDATE them
   (FUN_1024b734: src W * num / den <= dst W). S132 wrote the scaler registers behind their back:
   the next requests carried src 720 while the registers read back 6/5 -> 864 > 720 -> request
   rejected -> the plane address stopped following the three-buffer ring (slideshow) and after the
   stop no request reached the register writer at all (S132: scale stayed, USB capture).
   Fix: no register is written by us. The request itself is completed before validation:
   src rect 0,0,600,480 + scaler {on, 6/5, 1/1}; the stock code validates, sets the plane, the
   stride, the size and the scaler inside its own update bracket. When the record geometry is gone,
   the request that follows is completed with src 720 + scaler off, again through stock code.

Condition for the crop: LCD (not EVF), NV12 plane, T1 = 3360/5600 and T2 = 4000 (S131 4K record
registers), destination 0,0,720,480, source 0,0,720,480 (or already ours), scaler off or ours.
HDMI/EVF outputs are not touched (they keep the band). File stays 3216x2160, no pasp.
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
from video_profiles_lab import assemble, constant  # noqa: E402

OUT_NAME = 'EG1630W6.BIN'
SOURCE = (b.ROOT/'output/open-gate-s131/EG1630W3.BIN',
          '3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7')

# playback fit
FIT = 0x104b428c
FIT_HOOK, FIT_RESUME = 0x104b4338, 0x104b4328
FIT_OLD = bytes.fromhex('4ff00906bcfbf6f64fea0617f0e7')      # mov r6,#9; udiv r6,ip,r6; lsl r7,r6,#4; b 4328

# LCD video plane requests
DISPLAY = 0xc1809e48                                         # +0 EVF flag, +0x1c display object, +0x28 globals
PLANE_A, PLANE_A_RESUME = 0x1024d448, 0x1024d450             # FUN_1024d448(request, apply)
PLANE_A_OLD = bytes.fromhex('7cb5264d04000e46')              # push {r2-r6,lr}; ldr r5,[pc]; movs r4,r0; mov r6,r1
PLANE_A_LITERAL = (0x1024d4e4, DISPLAY + 0x5c)
PLANE_B, PLANE_B_RESUME = 0x1024b826, 0x1024b830             # FUN_1024b826(layer request, apply): request at +4
PLANE_B_OLD = bytes.fromhex('2de9fc41ae4e05460f46')          # push.w {r2-r8,lr}; ldr r6,[pc]; mov r5,r0; mov r7,r1
PLANE_B_LITERAL = (0x1024bae4, DISPLAY)
VALIDATE, SCALE_COPY = 0x1024b734, 0x1024b7e4

T1_REG, T1_RECORD = 0x20069e70, 0x0d2015e0                   # out 3360 | in 5600 (S131 type 8)
T2_REG, T2_RECORD = 0x20069e7c, 0x0fa00000
FULL = (480 << 16) | 720                                     # x2 | y2 << 16
CROP = (480 << 16) | 600
SCALE_ON = 0x00050601                                        # enable, 6, 5, 0
SCALE_OFF = 0x00010100
PAYLOAD = 0x2e0


def fit_stub(at):
    """ip = rect height, r7 = rect width (aspect-corrected). Keep the rect when 16:9 would not fit.

    The .byte is the stock "udiv r6, ip, r6" (keystone has no Thumb udiv)."""
    return assemble(f'''
        mov.w r6,#9;.byte 0xbc,0xfb,0xf6,0xf6;lsl.w r6,r6,#4;
        cmp r6,r7;it ls;movls r7,r6;
        {constant('r6', FIT_RESUME | 1)}bx r6;
    ''', at)


def complete(at):
    """complete(r0 = request): fill the source rect and the scaler of an LCD video plane request.

    Requests below 0x40000000 (NULL, the read-only EG image) are never written."""
    C = constant
    return assemble(f'''
        push {{r0-r7,lr}};
        lsrs r1,r0,#30;beq out;
        ldrb r1,[r0];cmp r1,#4;bne out;
        {C('r7', DISPLAY)}
        ldrb r1,[r7];cmp r1,#0;bne out;
        ldr r6,[r7,#0x28];cmp r6,#0;beq out;
        ldr r1,[r0,#0xc];cmp r1,#1;ite eq;addeq.w r4,r0,#0x10;addne.w r4,r6,#0x240;
        ldr r1,[r0,#0x18];cmp r1,#1;ite eq;addeq.w r5,r0,#0x1c;addne.w r5,r6,#0x248;
        movs r3,#0;
        ldr r1,[r0,#0x24];cmp r1,#1;bne registers;
        ldr r1,[r0,#0x28];tst r1,#0xff;beq known;
        movs r3,#2;
        bic r1,r1,#0xff000000;{C('r2', SCALE_ON)}cmp r1,r2;bne known;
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
        {C('r1', T1_REG)}ldr r1,[r1];{C('r2', T1_RECORD)}cmp r1,r2;bne idle;
        {C('r1', T2_REG)}ldr r1,[r1];{C('r2', T2_RECORD)}cmp r1,r2;bne idle;
        cmp r3,#2;beq out;
        {C('r2', FULL)}
        ldr r1,[r5];cmp r1,#0;bne out;ldr r1,[r5,#4];cmp r1,r2;bne out;
        ldr r1,[r4];cmp r1,#0;bne out;
        {C('r6', CROP)}
        ldr r1,[r4,#4];cmp r1,r2;beq crop;cmp r1,r6;bne out;
        crop:
        movs r1,#1;str r1,[r0,#0xc];str r1,[r0,#0x24];
        movs r1,#0;str r1,[r0,#0x10];str r6,[r0,#0x14];
        {C('r1', SCALE_ON)}str r1,[r0,#0x28];movw r1,#0x101;strh r1,[r0,#0x2c];
        b out;
        idle:
        cmp r3,#1;bne source;
        movs r1,#1;str r1,[r0,#0x24];
        {C('r1', SCALE_OFF)}str r1,[r0,#0x28];movw r1,#0x101;strh r1,[r0,#0x2c];
        source:
        ldr r1,[r4];cmp r1,#0;bne out;
        ldr r1,[r4,#4];{C('r2', CROP)}cmp r1,r2;bne out;
        movs r1,#1;str r1,[r0,#0xc];
        movs r1,#0;str r1,[r0,#0x10];{C('r1', FULL)}str r1,[r0,#0x14];
        out:pop {{r0-r7,pc}};
    ''', at)


def plane_a_stub(at, routine):
    return assemble(f'''
        push {{r1,lr}};bl {routine:#x};pop.w {{r1,lr}};
        push {{r2,r3,r4,r5,r6,lr}};{constant('r5', PLANE_A_LITERAL[1])}mov r6,r1;
        {constant('r12', PLANE_A_RESUME | 1)}movs r4,r0;bx r12;
    ''', at)


def plane_b_stub(at, routine):
    return assemble(f'''
        push {{r1,lr}};adds r0,#4;bl {routine:#x};subs r0,#4;pop.w {{r1,lr}};
        push.w {{r2,r3,r4,r5,r6,r7,r8,lr}};{constant('r6', PLANE_B_LITERAL[1])}mov r5,r0;mov r7,r1;
        {constant('r12', PLANE_B_RESUME | 1)}bx r12;
    ''', at)


def jump(at, target):
    """Absolute jump; 8 bytes on a 4-aligned address, 10 (leading nop) otherwise."""
    body = bytes.fromhex('dff800f0') + struct.pack('<I', target | 1)
    return body if at % 4 == 0 else bytes.fromhex('00bf') + body


def layout(start):
    return dict(complete=start, fit=start + 0x220, plane_a=start + 0x250, plane_b=start + 0x290)


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S131 (EG1630W3.BIN)')
    for at, old in ((FIT_HOOK, FIT_OLD), (PLANE_A, PLANE_A_OLD), (PLANE_B, PLANE_B_OLD)):
        if source[at - b.BASE:at - b.BASE + len(old)] != old:
            raise ValueError(f'Unexpected instructions at {at:#x}')
    for at, value in (PLANE_A_LITERAL, PLANE_B_LITERAL):
        if struct.unpack_from('<I', source, at - b.BASE)[0] != value:
            raise ValueError(f'Unexpected literal at {at:#x}')
    start = b.BASE + len(source) - 2
    pad = bytes((-start) % 4)
    start += len(pad)
    where = layout(start)
    payload = bytearray(PAYLOAD)
    order = sorted(where.values()) + [start + PAYLOAD]
    code = dict(complete=complete(where['complete']), fit=fit_stub(where['fit']),
                plane_a=plane_a_stub(where['plane_a'], where['complete']),
                plane_b=plane_b_stub(where['plane_b'], where['complete']))
    for name, at in where.items():
        if at + len(code[name]) > order[order.index(at) + 1]:
            raise ValueError(f'{name} overlaps the next stub')
        payload[at - start:at - start + len(code[name])] = code[name]
    edits = []
    for at, old, name, note in ((FIT_HOOK, FIT_OLD, 'fit', 'playback fit: keep the panel rect when 16:9 does not fit'),
                                (PLANE_A, PLANE_A_OLD, 'plane_a', 'LCD plane request (apply path): complete before validation'),
                                (PLANE_B, PLANE_B_OLD, 'plane_b', 'LCD plane request (layer path): complete before validation')):
        new = jump(at, where[name])
        edits.append(b.Edit(at - b.BASE, old[:len(new)], new, note))
    image, patch, changed = s127.apply(source, SOURCE[1], edits, pad + bytes(payload))
    s127.check_width(image, 3216)
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S134',
        base='S131 EG1630W3 (3216x2160, camera-verified record) + playback fit + LCD plane request completion',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=len(image) - len(source),
        camera_verified=False,
        open_gate_verified=False,
        playback_fit=dict(function=hex(FIT), hook=hex(FIT_HOOK), stub=hex(where['fit']),
                          cause='W*100/H = 148 < LCD 150 -> 16:9 width 848 in a 720 rect, unsigned centring'),
        lcd_plane=dict(hooks=[hex(PLANE_A), hex(PLANE_B)], stubs={k: hex(v) for k, v in where.items()},
                       source=[600, 480], scale=[6, 5], destination=[720, 480],
                       trigger='LCD + NV12 + T1 0x0d2015e0 + T2 0x0fa00000 + dst 0,0,720,480 + scaler off/ours',
                       registers_written_by_patch=0),
        known_residuals=[
            'HDMI and EVF keep the right band while recording (other display paths, not touched)',
            'LCD shows buffer columns 10..3327 of the 12..3342 that reach the file (0.5 % of width hidden)',
            'File edge defects of S131 are unchanged (last ~25 columns darker, last row brighter)',
        ],
        open_items=[
            'Camera: 4K record, LCD full screen, no right band, smooth',
            'Camera: after stop preview normal; 1080p record and still photo unchanged',
            'Camera (USB unplugged): Play on a 3216x2160 clip and on a 1080p clip',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s134'/OUT_NAME)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          stubs=report['lcd_plane']['stubs'], camera_verified=False)))


if __name__ == '__main__':
    main()
