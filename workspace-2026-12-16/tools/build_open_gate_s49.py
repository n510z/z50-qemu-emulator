# SPDX-License-Identifier: GPL-3.0-or-later
"""S49: S45 + sensor readout window rewrite in the serial command stream (open gate 4K).

Hardware S48-diag (2026-11-01, reports/s48-diag-camera): full channel-8 setup
frames. Register 0x0000 (24-halfword transaction: 0x81, 0x00, 0x00, 21 data
bytes) carries, as little-endian 16-bit fields at data offset +10/+12:
  photo LV : 106 / 1132          4K (types 4/8): 308 / 3174
3174 is exactly the 16:9 band height that S45 showed as the only real rows.
Hypothesis: +10 = first sensor row, +12 = row count; the band is centred, so
full height starts at 308 - (3728 - 3174) / 2 = 31.

Hook 0x1006990c (FIFO filler, same 8 PC-independent bytes as S47/S48): at the
start of a channel-8 transaction whose buffer is register 0x0000 with
(308, 3174), copy the 24 halfwords to RAM scratch 0xd0395e00 (unused pool 0x1f,
used by S36-S48 on camera), write (31, 3728) into the copy and point
[ctx+0x28] at it; otherwise pass through untouched. The original buffer is
never written (it may lie in the read-only EG image). Everything else = S45
(TG mode 21, RAW 5600x3728, ISP 3/2 Z6 filter). Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble, constant
import build_diag_s47 as s47

SOURCE = b.ROOT/'output/open-gate-s45/EG1630TI.BIN'
SOURCE_SHA = '76feed2f046f26cb1f7045fe9387a1dfcc14136c1b350e8ccad73a06ddbc4aa2'
SCRATCH = 0xd0395e00
WORDS = 24                                   # 0x81, reg hi, reg lo, 21 data bytes
OLD_START, OLD_ROWS, NEW_START, NEW_ROWS = 308, 3174, 31, 3728
FIELD = 3 + 10                               # halfword index of data byte +10


def trampoline(at):
    # buf halfword i holds byte i in its low 8 bits.
    match = ''.join(f'ldrh r3,[r2,#{2*i}];cmp r3,#{v};bne tdone;' for i, v in
                    ((0, 0x81), (1, 0), (2, 0), (FIELD, OLD_START & 0xff), (FIELD+1, OLD_START >> 8),
                     (FIELD+2, OLD_ROWS & 0xff), (FIELD+3, OLD_ROWS >> 8)))
    copy = ''.join(f'ldrh r3,[r2,#{2*i}];strh r3,[r4,#{2*i}];' for i in range(WORDS))
    patch = ''.join(f'movs r3,#{v};strh r3,[r4,#{2*i}];' for i, v in
                    ((FIELD, NEW_START & 0xff), (FIELD+1, NEW_START >> 8),
                     (FIELD+2, NEW_ROWS & 0xff), (FIELD+3, NEW_ROWS >> 8)))
    return assemble(f'''
        push {{r0,r1,r2,r3,r4,lr}};
        ldr r1,[r0,#0x30];cmp r1,#0;bne tdone;
        ldr r1,[r0,#0x1c];{constant('r2', s47.SIO_DATA)}cmp r1,r2;bne tdone;
        ldr r1,[r0,#0x2c];cmp r1,#{WORDS};bne tdone;
        ldr r2,[r0,#0x28];cmp r2,#0;beq tdone;tst r2,#1;bne tdone;
        {match}
        {constant('r4', SCRATCH)}{copy}{patch}
        str r4,[r0,#0x28];
        tdone:pop {{r0,r1,r2,r3,r4,lr}};
        push {{r4,r5,r6,lr}};ldrd r2,r1,[r0,#0x2c];movs r5,#0;
        {constant('r12', s47.SIO_RESUME | 1)}bx r12;''', at)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S45 decoded EG')
    if source[s47.SIO_HOOK-b.BASE:s47.SIO_HOOK-b.BASE+8] != s47.SIO_PROLOGUE:
        raise ValueError('0x1006990c prologue changed')
    at = b.BASE + len(source) - 2
    at = (at + 3) & ~3
    append = bytes(at - (b.BASE + len(source) - 2)) + trampoline(at)
    append = append.ljust((len(append)+3) & ~3, b'\0')
    hook = bytes.fromhex('dff800f0') + (at | 1).to_bytes(4, 'little')
    edits = [b.Edit(s47.SIO_HOOK-b.BASE, s47.SIO_PROLOGUE, hook, 'sensor serial FIFO filler hook -> window rewrite')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=SOURCE_SHA, base=b.BASE,
                                  capacity=len(source)-2+len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = set(range(edits[0].offset, edits[0].offset+8))
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:len(source)-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S49', artifact_type='standalone decoded EG module', source='S45', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), trampoline=hex(at), appended_bytes=len(append),
                  changed_offsets=[hex(s47.SIO_HOOK+i) for i in range(8)],
                  rule=f'ch8 reg 0x0000 (24 hw) window ({OLD_START},{OLD_ROWS}) -> ({NEW_START},{NEW_ROWS}) in a RAM copy',
                  camera_verified=False, open_gate_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
