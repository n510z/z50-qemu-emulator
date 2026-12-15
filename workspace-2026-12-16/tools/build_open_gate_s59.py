# SPDX-License-Identifier: GPL-3.0-or-later
"""S59/S60: real 3:2 frame width for open-gate 4K (no pasp), built on S54.

S54 (camera-verified) delivers the open-gate field of view (sensor 5600x3728,
resizer 13/8 -> 2268 rows, ISP crop 3976x2236) but the last ISP stage scales it
to a hard-coded 3840x2160, so S57 needed pasp 56:65. Every 4K-movie site of that
size in EG (static scan of movw #0xf00/#0x870 and data tables, 2026-11-01):

  0x101230e4  ISP config: [r5+0x170]==2 and [r5+0x88] -> desc+0x44/+0x46 = 3840x2160,
              desc+0x40 = 1 (final-resize flag); other sizes take +0x44 from a table
  0x100abdca  state[0x491]==2 and desc+0x40: desc+0x1e/+0x20 = desc+0x44/+0x46,
              desc+0x22/+0x24 = 3840/2160, +0x26 = 0x80; stack copy with
              +0x1a/+0x1c (stride) +0x1e/+0x22 = 3840
  0x100b0188  state[0]==1 && state[0x491]==2: 0x68-byte buffer descriptor copy,
  0x100b16a0  +0x1a/+0x1c/+0x1e/+0x22 = 3840, +0x20/+0x24 = 2160
  0x10293602  H.264 constructor caller: size code 0 -> 3840x2160 (lr, r3)
  0x10297662  movie service size 2 -> width at +0xa0 (height 0x1029768a +0xa2)
  0x102977b0  movie service size 2 -> +0xb2/+0xb4 (after thumbnail 160x120)
  0x106459cc  video mode table rows 0..5 (4K 30/25/24 HIGH/NORMAL): width +0

Left unchanged (not movie-chain, or role unknown): HDMI output modes
0x1036baf8/bc54/e71a/e88a/e9ec/eb62/ec44 and 0x1038dabc, bound checks
0x1036d64a/0x1036dbba (<= 3840 still true), UI/transfer 0x10546418, tables
0x1063a766, 0x1065e300, 0x1136b1b4/c0 and 0x11dc1c3e (3840,2160,2304 + 3984).

Variants (W = 3328 = 26*128, 208 macroblocks; FOV aspect 5566/3633 = 1.532,
3328/2160 = 1.541):
  probe (S59)  ISP width fields +0x44/+0x1e/+0x22 = W; strides +0x1a/+0x1c stay
               3840; encoder/MOV/table unchanged. If the last scaler obeys the
               descriptor, the MOV stays 3840x2160 with an undistorted 3:2
               picture in the left W columns and stale data on the right.
  full (S60)   every listed movie-chain width (strides too) = W, encoder width W,
               movie service and mode table = W: coded 3328x2160, square pixels.
Both unverified on hardware. Photo path: no listed site is reached in photo mode
(gates state[0]==1 / movie size 2), checked by emulator/photo_safety_probe.py.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble

SOURCE = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
SOURCE_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'
WIDTH, STOCK_W = 3328, 3840
TABLE, ROW, ROWS_4K = 0x106459cc, 28, range(6)
SIZE_TABLE_4K = (0x1136b1b4, 0x1136b1c0)

# address -> (stock bytes, description); stock bytes are verified before patching.
STOCK = {
    0x101230e4: ('40f60070', 'ISP final size desc+0x44 (movw r0)'),
    0x100abdca: ('40f60076', 'ISP 4K desc/stack width register r6'),
    0x100abe1c: ('adf82650adf82850adf81a60adf81c60', 'stack copy +0x26/+0x28/+0x1a/+0x1c'),
    0x100b0188: ('40f60070', 'buffer descriptor A width register r0'),
    0x100b01a0: ('adf87650adf87850adf86a00adf86c00', 'descriptor A +0x26/+0x28/+0x1a/+0x1c'),
    0x100b16a0: ('40f60070', 'buffer descriptor B width register r0'),
    0x100b16b8: ('adf8c670adf8c870adf8ba00adf8bc00', 'descriptor B +0x26/+0x28/+0x1a/+0x1c'),
    0x10293602: ('40f6007e', 'H.264 constructor width (lr)'),
    0x10297662: ('40f60072', 'movie service width +0xa0'),
    0x102977b0: ('40f60073', 'movie service width +0xb2'),
}


def movw(reg, value, at):
    return assemble(f'movw {reg},#{value}', at)


def keep_stride(at, base_off, keep_reg, value_reg='r0'):
    """16 bytes: value_reg = 3840; r2 = sp+base_off; +0x26/+0x28 = keep_reg; +0x1a/+0x1c = 3840."""
    code = assemble(f'movw {value_reg},#{STOCK_W};add r2,sp,#{base_off:#x};'
                    f'strh {keep_reg},[r2,#{0x26-0x18}];strh {keep_reg},[r2,#{0x28-0x18}];'
                    f'strh {value_reg},[r2,#{0x1a-0x18}];strh {value_reg},[r2,#{0x1c-0x18}]', at)
    code += b'\x00\xbf' * ((16-len(code))//2)
    if len(code) != 16:
        raise ValueError(f'Stride block at {at:#x} is {len(code)} bytes')
    return code


def edits_for(source, variant):
    for at, (old, _) in STOCK.items():
        if source[at-b.BASE:at-b.BASE+len(old)//2] != bytes.fromhex(old):
            raise ValueError(f'Unexpected stock bytes at {at:#x}')
    for i in ROWS_4K:
        if struct.unpack_from('<2H', source, TABLE-b.BASE+i*ROW) != (STOCK_W, 2160):
            raise ValueError(f'Mode table row {i} is not 3840x2160')
    e = lambda at, new: b.Edit(at-b.BASE, bytes.fromhex(STOCK[at][0])[:len(new)], new, STOCK[at][1])
    out = [e(0x101230e4, movw('r0', WIDTH, 0x101230e4)),
           e(0x100abdca, movw('r6', WIDTH, 0x100abdca)),
           e(0x100b0188, movw('r0', WIDTH, 0x100b0188)),
           e(0x100b16a0, movw('r0', WIDTH, 0x100b16a0))]
    if variant == 'table':
        # S61: the central size table read via 0x101e6118(code)/0x101e6122(code): rows
        # (1280,720),(1920,1080),(3840,2160) at 0x1136b1ac/0x1136b1b8. Code 2 feeds
        # 0x100abef8 -> 0x100e5344 (ISP 4K setup), 0x100b17c0, 0x10122ec0, encoder input
        # 0x101271f8/0x10127b9c/0x10127482. S60 changed only copies -> camera got a crop.
        for at in SIZE_TABLE_4K:
            if struct.unpack_from('<2H', source, at-b.BASE) != (STOCK_W, 2160):
                raise ValueError(f'Size table entry {at:#x} is not 3840x2160')
            out.append(b.Edit(at-b.BASE, struct.pack('<H', STOCK_W), struct.pack('<H', WIDTH),
                              f'central size table {at:#x} width'))
        variant = 'full'
    if variant == 'probe':
        # Stride words keep 3840: sp+0x18 is the stack descriptor in 0x100abd9e's frame.
        out += [e(0x100abe1c, keep_stride(0x100abe1c, 0x18, 'r5', 'r3')),
                e(0x100b01a0, keep_stride(0x100b01a0, 0x68, 'r5')),
                e(0x100b16b8, keep_stride(0x100b16b8, 0xb8, 'r7'))]
    else:
        out += [e(0x10293602, movw('lr', WIDTH, 0x10293602)),
                e(0x10297662, movw('r2', WIDTH, 0x10297662)),
                e(0x102977b0, movw('r3', WIDTH, 0x102977b0))]
        out += [b.Edit(TABLE-b.BASE+i*ROW, struct.pack('<H', STOCK_W), struct.pack('<H', WIDTH),
                       f'video mode table row {i} width') for i in ROWS_4K]
    for edit in out:
        if len(edit.replacement) != len(edit.expected):
            raise ValueError(f'Size changed at {edit.offset+b.BASE:#x}')
    return out


def build(source, variant):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S54 decoded EG')
    edits = edits_for(source, variant)
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE,
                                  capacity=len(source)-2)
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))} | {len(source)-2, len(source)-1}
    changed = [i for i in range(len(source)) if source[i] != image[i]]
    if len(image) != len(source) or not set(changed) <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Unexpected binary difference or CRC')
    report.update(step={'probe': 'S59', 'full': 'S60', 'table': 'S61'}[variant], variant=variant,
                  artifact_type='standalone decoded EG module', source='S54', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), width=WIDTH, height=2160,
                  edits=[dict(address=hex(e.offset+b.BASE), old=e.expected.hex(), new=e.replacement.hex(),
                              note=e.name) for e in edits],
                  changed_offsets=[hex(i+b.BASE) for i in changed if i < len(source)-2],
                  unchanged_candidates=['0x1063a766', '0x1065e300', '0x1136b1b4', '0x1136b1c0', '0x11dc1c3e'],
                  pasp=None, camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant', choices=('probe', 'full', 'table'), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(SOURCE.read_bytes(), a.variant); report['source_path'] = str(SOURCE.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
