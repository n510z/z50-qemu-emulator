"""S132 experimental LCD-only crop/stretch on exact S131; camera validation required.

Native Z50 display source writer10266c76 is wrapped, not either ISP/IMP input.
For measured S131 recording geometry only, use source600x480/stride768 and
the native display scaler6/5 horizontally. The incoming descriptor is copied.
No persistent RAM flag: restoration recognizes our complete MMIO signature.
This stage does not add selectable normal4K/OG modes or prove125min recording.
"""
import argparse
import binascii
import json
from pathlib import Path
import struct

import build_z50 as b
import build_open_gate_s127 as s127
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s131/EG1630W3.BIN'
EXPECTED = '3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7'
HOOK, RESUME = 0x10266c76, 0x10266c80
PROLOGUE = bytes.fromhex('2de9f047002706460c46')
SCALER = 0x10266ee0
OUT_NAME = 'EG1630W4.BIN'


def wrapper(at, original, once=False):
    C = constant
    return assemble(f'''
        push {{r4,r5,r6,r7,r8,lr}};sub sp,#40;
        mov r4,r0;mov r5,r1;movs r7,#0;
        ldr r2,[r4,#4];cmp.w r2,#0x4000;bne native;
        {C('r8',0x20144000)}
        ldr.w r2,[r8,#0x200];{C('r3',0x300004)}cmp r2,r3;bne candidate;
        ldr.w r2,[r8,#0x204];{C('r3',(480<<16)|600)}cmp r2,r3;bne candidate;
        ldr.w r2,[r8,#0x240];cmp.w r2,#768;bne candidate;
        ldr.w r2,[r8,#0x250];cmp.w r2,#768;bne candidate;
        ldr.w r2,[r8,#0x400];cmp r2,#1;bne candidate;
        ldr.w r2,[r8,#0x404];movw r3,#0x506;cmp r2,r3;bne candidate;
        ldr.w r2,[r8,#0x408];movw r3,#0x101;cmp r2,r3;bne candidate;
        movs r7,#2;
        candidate:
        ldrb r2,[r5];cmp r2,#4;bne native;
        ldrh r2,[r5,#8];cmp.w r2,#720;bne native;
        ldrh r2,[r5,#10];cmp.w r2,#480;bne native;
        ldrh r2,[r5,#12];cmp.w r2,#768;bne native;
        ldrh r2,[r5,#14];cmp.w r2,#768;bne native;
        ldr r2,[r5,#16];cmp r2,#0;bne native;
        {C('r2',0x20069e70)}ldr r2,[r2];{C('r3',0x0d2015e0)}cmp r2,r3;bne native;
        {C('r2',0x20069e7c)}ldr r2,[r2];{C('r3',0x0fa00000)}cmp r2,r3;bne native;
        movw r0,#0x158e;movs r1,#0;movs r2,#0;movs r3,#0;
        {C('r12',0x10172413)}blx r12;cmp r0,#1;bne native;
        cmp r7,#2;beq crop;
        ldr.w r2,[r8,#0x400];cmp r2,#0;bne native;
        ldr.w r2,[r8,#0x404];movw r3,#0x101;cmp r2,r3;bne native;
        ldr.w r2,[r8,#0x408];cmp r2,r3;bne native;
        crop:
        mov r0,r5;mov r1,sp;movs r2,#7;
        copy:ldr r3,[r0],#4;str r3,[r1],#4;subs r2,#1;bne copy;
        movw r2,#600;strh.w r2,[sp,#8];
        {'cmp r7,#2;ite eq;moveq r7,#3;movne r7,#1;' if once else 'movs r7,#1;'}
        mov r1,sp;b invoke;
        native:mov r1,r5;
        invoke:mov r0,r4;{C('r12',original|1)}blx r12;mov r6,r0;
        cmp r6,#0;bne done;cmp r7,#0;beq done;
        {'cmp r7,#3;beq done;' if once else ''}
        cmp r7,#1;bne reset;
        {C('r2',0x00050601)}b parameters;
        reset:{C('r2',0x00010100)}
        parameters:str r2,[sp,#32];movw r2,#0x101;str r2,[sp,#36];
        mov r0,r4;add r1,sp,#32;{C('r12',SCALER|1)}blx r12;
        done:mov r0,r6;add sp,#40;pop {{r4,r5,r6,r7,r8,pc}};
    ''', at)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Exact S131 required')
    if source[HOOK-b.BASE:RESUME-b.BASE] != PROLOGUE:
        raise ValueError('Unexpected original instructions')
    append_at = b.BASE + len(source) - 2
    pad = bytes((-append_at) % 4)
    stub_at = append_at + len(pad)
    original = stub_at + 0x300
    code = wrapper(stub_at, original)
    if len(code) > 0x300:
        raise ValueError('Wrapper exceeds reserved space')
    # Replay only position-independent original instructions. Use an absolute
    # register branch; no out-of-range Thumb BL to the original function.
    trampoline = PROLOGUE + assemble(f'{constant("r12",RESUME|1)}bx r12;', original+len(PROLOGUE))
    payload = pad + code.ljust(0x300, b'\0') + trampoline
    hook = bytes.fromhex('00bfdff800f0') + struct.pack('<I', stub_at|1)
    edit = b.Edit(HOOK-b.BASE, PROLOGUE, hook, 'LCD source writer wrapper; replay original prologue')
    image, patch, changed = s127.apply(source, EXPECTED, [edit], payload)
    s127.check_width(image, 3216)
    report = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf-8'))
    report.update(patch)
    report.update(step='S132', source_path=str(SOURCE.resolve()), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image),
                  appended_bytes=len(image)-len(source), camera_verified=False,
                  open_gate_verified=False,
                  changed_offsets=sorted(set(report['changed_offsets'])|{hex(b.BASE+i) for i in changed}),
                  lcd_patch=dict(hook=hex(HOOK), stub=hex(stub_at), original=hex(original),
                                 source=[600,480], output_expected=[720,480], horizontal=[6,5],
                                 trigger='movie setting158e=1 + LCD offset4000 + NV12 720x480 stride768 + T1=d2015e0 T2=fa00000 + known scaler state'),
                  limitations=['Experimental screen-only stage; not yet camera verified.',
                               'Menu normal4K/OpenGate switching is not implemented.',
                               '125-minute record and playback are not validated by this build.',
                               'Crops about one percent of the useful screen width; file stays3216x2160.'],
                  edits=[dict(address=hex(HOOK),bytes=10,note=edit.name)])
    return image, report


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=b.ROOT/'output/open-gate-s132-experimental'/OUT_NAME)
    a=p.parse_args();out=a.output.resolve()
    if out.exists() or out.with_suffix('.json').exists():p.error('Refusing overwrite')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(image);out.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(dict(path=str(out),sha256=report['sha256'],bytes=len(image),camera_verified=False)))
