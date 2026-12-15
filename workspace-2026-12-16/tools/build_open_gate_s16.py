# SPDX-License-Identifier: GPL-3.0-or-later
"""S16: S15 plus guarded native photo-LV ISP row selection for FHD type 3.

The ISP chooses its geometry from shared capture state, independently of the
six packets patched by S15. Select its existing row 0 only for the same bounded
movie condition. This is still not complete open-gate video firmware.
"""
import argparse
import binascii
import json
from pathlib import Path
import struct

import build_z50 as b
import build_safe as safe
from video_profiles_lab import assemble, constant
from z30_extensions.assembly import jump

SOURCE = b.ROOT/'output/open-gate-s15/EG1630SF.BIN'
SOURCE_SHA = 'd4cff55b4d5f0dc6c8034e42eca3df5673cda9d949306fb555f5d58886e45450'
SITE, RESUME = 0x100d2ae0, 0x100d2ae8
HOOK, CAPACITY = safe.APPEND+0x320, 0xe0
PREFIX = bytes.fromhex('744bdff8d4b1e43b')


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S15 decoded EG')
    if source[SITE-b.BASE:RESUME-b.BASE] != PREFIX:
        raise ValueError('ISP row selection continuation changed')
    if source[HOOK-b.BASE:HOOK-b.BASE+CAPACITY] != bytes(CAPACITY):
        raise ValueError('Reserved S15 padding is occupied')
    # Displaced literal loads at 0x100d2ae0/ae2 are PC-relative, so resolve them
    # against the exact input instead of copying their original encodings.
    r3, r11 = (struct.unpack_from('<I', source, a-b.BASE)[0] for a in (0x100d2cb4, 0x100d2cb8))
    code = assemble(f'''
        ldr r3,[r0,#0x138];
        ldrb r12,[r3];cmp r12,#1;bne original;
        ldrb r12,[r3,#0x491];cmp r12,#1;bne original;
        ldrb r12,[r3,#0x492];cmp r12,#1;bls original;
        ldrb r12,[r3,#0x490];cmp r12,#2;bne original;
        add.w r12,r3,#0x1000;ldrb r12,[r12,#0x402];cmp r12,#3;bne original;
        movs r2,#0;
        original:{constant('r3', r3)}{constant('r11', r11)}subs r3,#0xe4;
    ''', HOOK)
    code += jump(HOOK+len(code), RESUME, 10)
    if len(code) > CAPACITY:
        raise ValueError('ISP hook exceeds reserved space')
    edits = [b.Edit(SITE-b.BASE, PREFIX, jump(SITE, HOOK, 8), 'Guard ISP row choice for FHD type 3'),
             b.Edit(HOOK-b.BASE, bytes(CAPACITY), code.ljust(CAPACITY, b'\0'),
                    'FHD type 3, area 2 -> existing photo-LV ISP row 0')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    allowed = {i for e in edits for i in range(e.offset, e.offset+len(e.expected))}
    for e in edits:
        restored[e.offset:e.offset+len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, size or CRC failed')
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S16-r1', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  hook=hex(HOOK), site=hex(SITE), resume=hex(RESUME),
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False,
                  recording_started=None, movie_written=False,
                  inherited='S15: S13 menu/rates + FHD type 3 + six full-area packets',
                  isp_selection='existing row 0, input 1398x932, crop/output 1388x926',
                  remaining_unmodeled=['sensor timing/readout and IRQ',
                                       'movie statistics still select 5600x1058',
                                       'encoder/MOV still 1920x1080; final scaling unverified',
                                       'RAW/pixel delivery and actual recording'])
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes())
    report['source_path'] = str(args.source.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
