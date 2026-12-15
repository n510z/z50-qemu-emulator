# SPDX-License-Identifier: GPL-3.0-or-later
"""S76: S75 + one-shot snapshot of the dual IMP job at release (0x10110c30), read over USB.

S75 with b = 738: real LV picture during 4K record, resizer full frames, but the dual IMP job
ends at record start (service callbacks back to idle, IMP1 registers 0) and no MOV is written.
Release 0x10110c30 is reached from the IMP service: 0x100e1718 (run: error 0x100e17e4 path or
success 0x100e1868 path), 0x100e14aa (abort) and 0x100e1f4e. The hook (prologue push.w /
mov r6,r0 / movs r0,#0xe8, PC-independent, relocated) records ONCE, only while the S73 override
is armed (OVR+0 'OVRT'), the job is dual ([0xc180afec] != 0) and OVR+0x38 == 0:
  SNAP+0x00 caller lr, +0x04 r0, +0x08 sp, +0x0c [0xc180afec]
  SNAP+0x20  0x180 bytes of stack from sp-0x80 (dead frame of wait loop 0x100e1512: status
             word at old sp+4 = sp-0x2c when called right after it)
  SNAP+0x1a0 IMP0 0x20380000..+0x400 (word reads), SNAP+0x5a0 IMP1 0x203c0000..+0x400
  SNAP+0x9a0 IMP service 0xc180afc0..+0x60
then sets OVR+0x38 = 1. SNAP = 0xd0396100 (inside the 0xd0395e00 scratch used on camera).
Everything else is S75. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
from video_profiles_lab import assemble, constant

S75 = (b.ROOT/'output/open-gate-s75/EG1630UH.BIN',
       '84ec8ea0ec260d49e72a5c476e42dcf4d654c6b14f682cfd50dae41a9cbdc1de')
HOOK_AT = 0x10110c30
HOOK_OLD = bytes.fromhex('2de9f0470646e820')   # push.w {r4-r10,lr}; mov r6,r0; movs r0,#0xe8
RESUME = 0x10110c38
SNAP = 0xd0396100
DUAL_FLAG = 0xc180afec
IMP_SERVICE = 0xc180afc0
SNAP_LEN = 0xa00


def copy_words(src, dst, length, label):
    return (f"{constant('r1', src)}{constant('r2', dst)}movs r0,#0;"
            f"{label}:ldr r12,[r1,r0];str r12,[r2,r0];adds r0,#4;"
            f"{constant('lr', length)}cmp r0,lr;blo {label};")


def hook_code(at):
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {constant('r3', s73.OVR)}
        ldr r1,[r3];{constant('r2', s73.OVR_MAGIC)}cmp r1,r2;bne done;
        ldr r1,[r3,#0x38];cmp r1,#0;bne done;
        {constant('r2', DUAL_FLAG)}ldr r1,[r2];cmp r1,#0;beq done;
        {constant('r2', SNAP)}
        ldr r1,[sp,#20];str r1,[r2];
        str r0,[r2,#4];
        add r1,sp,#24;str r1,[r2,#8];
        {constant('r3', DUAL_FLAG)}ldr r1,[r3];str r1,[r2,#0xc];
        add r1,sp,#24;subs r1,#0x80;adds r2,#0x20;movs r0,#0;
        stk:ldr r12,[r1,r0];str r12,[r2,r0];adds r0,#4;cmp r0,#0x180;blo stk;
        {copy_words(0x20380000, SNAP+0x1a0, 0x400, 'imp0')}
        {copy_words(0x203c0000, SNAP+0x5a0, 0x400, 'imp1')}
        {copy_words(IMP_SERVICE, SNAP+0x9a0, 0x60, 'svc')}
        {constant('r3', s73.OVR)}movs r1,#1;str r1,[r3,#0x38];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        push.w {{r4,r5,r6,r7,r8,r9,r10,lr}};
        mov r6,r0;movs r0,#0xe8;
        {constant('r12', RESUME | 1)}bx r12;''', at)


def build():
    path, expected = S75
    source = path.read_bytes()
    if b.sha(source) != expected or binascii.crc_hqx(source, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    if source[HOOK_AT-b.BASE:HOOK_AT-b.BASE+8] != HOOK_OLD:
        raise ValueError('Unexpected IMP release prologue')
    body = source[:-2]
    append_at = (b.BASE + len(body) + 3) & ~3
    hook = dbg.pad4(hook_code(append_at))
    append = bytes(append_at - b.BASE - len(body)) + hook
    edits = [b.Edit(HOOK_AT-b.BASE, HOOK_OLD, bytes.fromhex('dff800f0') + struct.pack('<I', append_at | 1),
                    'IMP release entry -> dual-job snapshot hook')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=expected, base=b.BASE,
                                  capacity=len(body) + len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    changed = [i for i, (x, y) in enumerate(zip(body, image[:len(body)])) if x != y]
    if not set(changed) <= set(range(HOOK_AT-b.BASE, HOOK_AT-b.BASE+8)):
        raise ValueError('Unexpected body difference')
    base_manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    report.update({k: base_manifest[k] for k in ('debug_layout', 'word_ranges', 'ram_ranges', 'gate_setting',
                                                 'magic', 'override', 'source_path', 'source_sha256')})
    report['debug_layout'] = dict(report['debug_layout'], s76_snapshot_hook=hex(append_at))
    report.update(step='S76', artifact_type='standalone decoded EG module', base='S75 EG1630UH',
                  base_sha256=expected, sha256=b.sha(image), size=len(image),
                  changed_offsets=sorted(set(base_manifest['changed_offsets']) | {hex(i + b.BASE) for i in changed}),
                  snapshot=dict(address=hex(SNAP), length=SNAP_LEN, armed_by='OVR magic + OVR+0x38 == 0',
                                done_flag=hex(s73.OVR + 0x38), dual_flag=hex(DUAL_FLAG)),
                  camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'hook': report['debug_layout']['s76_snapshot_hook']}))


if __name__ == '__main__':
    main()
