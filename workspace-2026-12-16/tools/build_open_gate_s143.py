# SPDX-License-Identifier: GPL-3.0-or-later
"""S143 = exact S139 + clip still without the right band: the preview pictures of an Open Gate clip are
made from the coded 3216 columns only, centred with black side bars.

Camera, S131..S139 (owner): the still a player shows before Play has a band of vertical lines on the
right. File DSC_0161.MOV (S131): both pictures in udta/NCDT are made from the whole 3840x2160 record
buffer; NCVW (3840x2160 JPEG) and NCTH (160x120) show the scene in the left 3216 columns and the
unwritten buffer columns 3216..3839 on the right.

Chain at file close (static, stock C2.60):
  0x1013c858 case 2: 0x10127526 -> output JPEG buffers, sizes from 0x10127440:
                     +0x1c NCVW = movie size (table, 3840x2160), +0x30 640x360, +0x44 1920x1080,
                     +0x58 NCTH 160x120; job 0xc2380db0 -> 0x1020d3ec
  0x10209e02 -> 0x100b2f40(frame descriptor, job): copy buffer from pool 0x2e (0x10127b68, movie size)
     0x100aa5da: four resizer jobs (0x1012c058 kind 0xd, setup 0x1012a2d6):
        1. frame -> 3840x2160 copy        (mode byte 0xc232cf08 = 2, fit 0xc232cf04 = 0)
        2. copy -> 1920x1080, 3. -> 640x360, 4. -> 160x120 with fit = 1 (stock letterbox, black bars)
     0x100b2e1e: JPEG of the copy -> NCVW, of the 160x120 -> NCTH (and the two middle sizes)
  0x101491b4 case 3 -> 0x10256a2a -> MovieRecordApplicationService -> 0x1027cc5a writes NCDT.
Frame descriptor (0x101300ca / 0x10127e50 read it): +0 type, +1 format, +2/+4/+6/+8 strides,
+0xa width, +0xc height, +0xe x, +0x10 y, +0x14 Y address, +0x18 C address (0x1c bytes).
Fit (0x10127c8e, param 11): scale chosen to fit the source into the output with its aspect kept,
start phase moved by half the unused output, so the rest of the output is filled black (stock
160x120 thumbnails have 15 black rows top and bottom: proven on camera files).

S143: the first job only, and only when ACT == 'OGT1' (Open Gate active) and the frame is 3840x2160
at x 0: a stack copy of the frame descriptor with width 3216 is passed and fit = 1. The resizer then
copies 3216x2160 at 1:1 into the middle of the 3840x2160 buffer (312 black columns each side);
the other jobs, the JPEG sizes and the MOV are stock. Stock 4K, 1080p and photo take the stock path.
Hook: 12 bytes at 0x100aa5fc (ldr r2; strb.w cf08; movs r0,#0xd; bl 0x1012c058) -> ldr.w pc to an
appended stub that does the same, with the copy around the call. The descriptor values are copied by
0x1012a2d6 synchronously inside 0x1012c058, the job pointer is restored right after it.
Not camera-verified. Unknown: whether the resizer accepts a negative horizontal start (stock uses it
vertically only); a refused job ends in the stock 3 s timeout and the clip has no pictures.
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
import build_open_gate_s128 as s128  # noqa: E402
import build_open_gate_s135 as s135  # noqa: E402
import build_open_gate_s136 as s136  # noqa: E402
from video_profiles_lab import assemble, constant as C  # noqa: E402

OUT_NAME = 'EG1630WD.BIN'
SOURCE = (b.ROOT/'output/open-gate-s139/EG1630WC.BIN',
          'b045c0346f781a6417c54372e0c3d68b2e8e53c3af7663b2ba1ec76c12fc2d0c')
RESIZE = 0x100aa5da                                          # four resizer jobs of the clip pictures
SITE = 0x100aa5fc
SITE_OLD = bytes.fromhex('204a84f820000d2081f028fd')        # ldr r2,[pc,#0x80]; strb.w r0,[r4,#0x20]; movs r0,#0xd; bl 0x1012c058
RESUME = 0x100aa608                                          # cmp r0,#0
JOB, DONE = 0x1012c058, 0x100aa5cb                           # post resizer job; its completion callback
JOB_ARGS = 0xc232cee8                                        # r4: +0 source, +8 output, +0x1c fit, +0x20 mode
DESCRIPTOR = 0x1c


def stub(at, width=s128.WIDTH, any_x=False):
    """Entered from SITE with the registers of 0x100aa5da: r0 = 2, r4 = JOB_ARGS, r7 = frame descriptor.

    any_x (S144): the frame may start at any x up to 3840 - width (camera: x 128); S143 required x 0.
    """
    x_check = f'cmp r3,#{3840 - width};bhi post;' if any_x else 'cmp r3,#0;bne post;'
    return assemble(f'''
        strb r0,[r4,#0x20];
        sub sp,#{DESCRIPTOR + 4};
        {C('r3', s135.ACT)}ldr r3,[r3];{C('r2', s136.MAGIC)}cmp r3,r2;bne post;
        ldrh r3,[r7,#0xa];movw r2,#3840;cmp r3,r2;bne post;
        ldrh r3,[r7,#0xc];movw r2,#2160;cmp r3,r2;bne post;
        ldrh r3,[r7,#0xe];{x_check}
        movs r3,#0;
        copy:ldr r2,[r7,r3];str r2,[sp,r3];adds r3,#4;cmp r3,#{DESCRIPTOR};bne copy;
        movw r3,#{width};strh r3,[sp,#0xa];
        mov r3,sp;str r3,[r4];
        movs r3,#1;strb r3,[r4,#0x1c];
        post:
        subw r1,r4,#0x8f8;movs r0,#0xd;{C('r2', DONE)}
        {C('r12', JOB | 1)}blx r12;
        str r7,[r4];movs r1,#0;strb r1,[r4,#0x1c];
        add sp,#{DESCRIPTOR + 4};
        {C('r12', RESUME | 1)}bx r12;''', at)


def site(target):
    return assemble('ldr.w pc,[pc,#0]', SITE) + struct.pack('<I', target | 1) + bytes.fromhex('00bf00bf')  # 2 x nop


def build(any_x=False):
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S139 (EG1630WC.BIN)')
    s127.check_width(source, s128.WIDTH)
    if source[SITE - b.BASE:SITE - b.BASE + len(SITE_OLD)] != SITE_OLD:
        raise ValueError('0x100aa5da is not the stock one')

    start = b.BASE + len(source) - 2
    lead = bytes(-start % 4)
    start += len(lead)
    code = stub(start, any_x=any_x)
    new_site = site(start)
    if len(new_site) != len(SITE_OLD) or SITE % 4:
        raise ValueError('site layout')
    edits = [b.Edit(SITE - b.BASE, SITE_OLD, new_site, 'clip pictures: first resizer job -> S143 stub')]
    image, patch, changed = s127.apply(source, SOURCE[1], edits, lead + code + bytes(-len(code) % 4))
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S143', base='S139 EG1630WC + clip pictures from the coded 3216 columns, centred (fit)',
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],
        sha256=b.sha(image), size=len(image), appended_bytes=len(image) - len(source),
        camera_verified=False, open_gate_verified=False,
        clip_still=dict(site=hex(SITE), stub=hex(start), width=s128.WIDTH, gate=f'ACT {s135.ACT:#x} == OGT1, frame 3840x2160 x 0',
                        evidence=['C:/Users/user/Desktop/test/s131/DSC_0161.MOV NCVW 3840x2160, NCTH 160x120 (band from column 3216)',
                                  'stock 4K NCTH: 15 black rows top and bottom (fit letterbox)']),
        open_items=['Camera: Open Gate clip still shows the scene with black side bars, no lines',
                    'Camera: stock 4K and 1080p clip stills unchanged'],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/open-gate-s143'/OUT_NAME).resolve()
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
