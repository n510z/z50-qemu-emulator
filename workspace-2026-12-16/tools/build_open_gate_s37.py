# SPDX-License-Identifier: GPL-3.0-or-later
"""S37: S35 + RAW-window writer hook that turns the 4K mode-13 window into mode 21's.

Hardware S36-diag (2026-10-31, reports/s36-diag-camera): every call of the RAW
writer 0x101159d8 comes from 0x100c7b00 (dispatcher 0x100e3fbe, caller
0x100c7aea) with r1 = 0xc18faf82 (sensor context 0xc18faf34 + 0x4e) and
r2 = 0xc296ebe0. S34/S35-diag: the RAW block receives x0 56, y0 186,
5600x3174 (sensor mode 13) while the TG already runs mode 21 (y0 190, 3728
rows). r1 layout (QEMU, reports/diag-s36-native.json): byte 0 = x0,
halfword 1 = y0, halfwords 2/3 = width/rows (size argument of 0x1020673c);
r2 halfword 1 = y0 again ([0x20068814]).

The hook (same site/displacement as S36, verified transparent in QEMU) checks
*r1 == (56, 186, 5600, 3174) — mode 13's RAW window, used only by the 4K
movie request — and then calls the original writer with stack copies where
y0 = 190 and rows = 3728 (mode 21's TG values) and, when r2 halfword 1 is 186,
r2 y0 = 190. Anything else is passed through unchanged. The sensor context
itself is never modified. No logging, no card I/O. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble, constant
import build_diag_s36 as s36

SOURCE = b.ROOT/'output/open-gate-s35/EG1630T6.BIN'
SOURCE_SHA = 'f0938ac8e516563e21d4f55f0f9d11c26ad1afd05dc50b39a8f1991556577e5f'
MODE13 = (56, 186, 5600, 3174)
MODE21_Y0, MODE21_ROWS = 190, 3728


def trampoline(at):
    copy = lambda src, dst: ''.join(f'ldrh r3,[{src},#{o}];strh r3,[sp,#{dst+o}];' for o in range(0, 16, 2))  # noqa: E731
    x0, y0, w, rows = MODE13
    return assemble(f'''
        push {{r0,r1,r2,r3,r4,r5,r12,lr}};sub sp,#32;
        ldrb r3,[r1];cmp r3,#{x0};bne pass;
        ldrh r3,[r1,#2];cmp r3,#{y0};bne pass;
        ldrh r3,[r1,#4];movw r4,#{w};cmp r3,r4;bne pass;
        ldrh r3,[r1,#6];movw r4,#{rows};cmp r3,r4;bne pass;
        {copy('r1', 0)}
        movs r3,#{MODE21_Y0};strh r3,[sp,#2];movw r3,#{MODE21_ROWS};strh r3,[sp,#6];
        mov r1,sp;
        ldr r2,[sp,#40];tst r2,#1;bne r2keep;ldrh r3,[r2,#2];cmp r3,#{y0};bne r2keep;
        mov r5,r2;{copy('r5', 16)}movs r3,#{MODE21_Y0};strh r3,[sp,#18];add r2,sp,#16;
        r2keep:ldr r0,[sp,#32];
        bl callorig;
        str r0,[sp,#32];add sp,#32;pop {{r0,r1,r2,r3,r4,r5,r12,pc}};
        pass:add sp,#32;pop {{r0,r1,r2,r3,r4,r5,r12,lr}};
        callorig:push {{r4,r5,r6,lr}};mov r4,r2;{constant('r2',s36.RAW_BLOCK)}ldrh r3,[r1,#2];
        {constant('r12',s36.RESUME|1)}bx r12;''', at)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S35 decoded EG')
    if source[s36.HOOK-b.BASE:s36.HOOK-b.BASE+8] != s36.HOOK_PROLOGUE:
        raise ValueError('0x101159d8 prologue changed')
    at = b.BASE + len(source) - 2
    at = (at + 3) & ~3
    pad = at - (b.BASE + len(source) - 2)
    code = trampoline(at)
    append = bytes(pad) + code
    append = append.ljust((len(append)+3) & ~3, b'\0')
    hook = bytes.fromhex('dff800f0') + (at | 1).to_bytes(4, 'little')
    edits = [b.Edit(s36.HOOK-b.BASE, s36.HOOK_PROLOGUE, hook, 'RAW-window writer hook -> S37 trampoline')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=SOURCE_SHA, base=b.BASE,
                                  capacity=len(source)-2+len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = set(range(edits[0].offset, edits[0].offset+8))
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:len(source)-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S37', artifact_type='standalone decoded EG module', source='S35', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(s36.HOOK+i) for i in range(8)],
                  trampoline=hex(at), appended_bytes=len(append),
                  rule=f'*r1 == {MODE13} -> y0 {MODE21_Y0}, rows {MODE21_ROWS}; r2.y0 186 -> 190; else passthrough',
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
