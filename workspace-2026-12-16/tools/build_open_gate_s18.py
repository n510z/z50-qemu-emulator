# SPDX-License-Identifier: GPL-3.0-or-later
"""S18: S17 plus photo-LV 3A statistics record for 1080p recording type 3.

emulator/pipeline_consistency_lab.py reproduces every hardware failure so far
as a stage conflict: S14/S14A/S14B packet vs ISP row, S16-r1 packet full size
1864x1242 vs statistics 5600x1058. S17 still has the statistics conflict in
1080p recording. The only caller of the statistics selector 0x10174ebc is at
0x10175078 with r8 = capture state (same object as [obj+0x138] used by the
S15/S16 hooks; the function itself reads [0x1402] earlier). Under the S15/S16
condition the wrapper passes mode 0 instead of state[0], so the selector picks
the native photo-LV record for the same fps code (1864x1242 with its own grid),
not edited dimensions. All three index users (0x101cedd8/de4/df2) then see one
consistent native index. Encoder and MOV remain 1920x1080.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble, constant
from z30_extensions.assembly import jump

SOURCE = b.ROOT/'output/open-gate-s17/EG1630SJ.BIN'
SOURCE_SHA = '81fb83ba23fe2e7aad71a7431ab96f77498763ed3a0dacb5652abc3caa0acce0'
SITE, RESUME = 0x10175074, 0x1017507c
SELECTOR = 0x10174ebc
# strd r7,sb,[sp]; bl 0x10174ebc  (8 bytes, word-aligned site)
PREFIX = bytes.fromhex('cde90079fff720ff')
# Zero tail of the S16-r1 ISP hook slot (S16 code ends at 0x11e133b4).
HOOK, CAPACITY = 0x11e133c0, 0x78


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S17 decoded EG')
    if source[SITE-b.BASE:RESUME-b.BASE] != PREFIX:
        raise ValueError('Statistics selector call site changed')
    if source[HOOK-b.BASE:HOOK-b.BASE+CAPACITY] != bytes(CAPACITY):
        raise ValueError('Reserved padding is occupied')
    # Stack arguments must stay at [sp] for the callee: no push before the call.
    code = assemble(f'''
        strd r7,sb,[sp];
        ldrb.w r12,[r8];cmp.w r12,#1;bne call;
        ldrb.w r12,[r8,#0x491];cmp.w r12,#1;bne call;
        ldrb.w r12,[r8,#0x492];cmp.w r12,#1;bls call;
        ldrb.w r12,[r8,#0x490];cmp.w r12,#2;bne call;
        add.w r12,r8,#0x1000;ldrb.w r12,[r12,#0x402];cmp.w r12,#3;bne call;
        movs r0,#0;
        call:{constant('r12', SELECTOR | 1)}blx r12;
    ''', HOOK)
    code += jump(HOOK+len(code), RESUME, 10 if (HOOK+len(code)) % 4 else 8)
    if len(code) > CAPACITY:
        raise ValueError('Statistics hook exceeds reserved space')
    edits = [b.Edit(SITE-b.BASE, PREFIX, jump(SITE, HOOK, 8), 'Statistics selector call -> guarded wrapper'),
             b.Edit(HOOK-b.BASE, bytes(CAPACITY), code.ljust(CAPACITY, b'\0'),
                    'FHD record type 3: photo-LV statistics record (mode 0 for selector)')]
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
    report.update(step='S18', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  hook=hex(HOOK), site=hex(SITE), resume=hex(RESUME), hook_bytes=len(code),
                  inherited='S17: S13 menu/rates + record type 3 + full-area packets + ISP row 0; preview stock',
                  statistics='photo-LV record for the same fps code (1864x1242), FHD record type 3 only',
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False,
                  recording_started=None, movie_written=False,
                  remaining_unmodeled=['sensor timing/readout and IRQ',
                                       'second/third statistics tables (0x101cede4/df2) follow the photo index',
                                       'encoder/MOV still 1920x1080; 1388x926 -> 1920x1080 scaling unverified',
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
