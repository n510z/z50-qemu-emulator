"""S133 experiment: S132 LCD transform, program scale once and reset on ISP T1 transition.

S132 hardware2026-11-11: record file closes, LCD stutters; after EndMovieRecord
T1 returns1400, but LCD remains600x480 at6/5. No subsequent source-writer call
can be assumed. Reset follows the real native T1 writer, preserves its MMIO,
and acts only on our complete LCD signature once T1 leaves S131 record mode.
Smoothness and playback still require hardware validation.
"""
import argparse
import json
import struct
from pathlib import Path
import build_open_gate_s132 as old
from video_profiles_lab import assemble, constant

b=old.b
SOURCE=old.SOURCE
EXPECTED=old.EXPECTED
T1_HOOK=0x10115578
T1_OLD=bytes.fromhex('2de9f04701280c46')
T1_RESUME=T1_HOOK+8
OUT_NAME='EG1630W5.BIN'


def transition(at, original):
    C=constant
    return assemble(f'''
        push {{r4,r5,r6,lr}};
        {C('r12',original|1)}blx r12;mov r4,r0;
        {C('r1',0x20069e70)}ldr r2,[r1];{C('r3',0x0d2015e0)}cmp r2,r3;beq done;
        {C('r1',0x20144000)}
        ldr.w r2,[r1,#0x200];{C('r3',0x300004)}cmp r2,r3;bne done;
        ldr.w r2,[r1,#0x204];{C('r3',(480<<16)|600)}cmp r2,r3;bne done;
        ldr.w r2,[r1,#0x240];cmp.w r2,#768;bne done;
        ldr.w r2,[r1,#0x250];cmp.w r2,#768;bne done;
        ldr.w r2,[r1,#0x400];cmp r2,#1;bne done;
        ldr.w r2,[r1,#0x404];movw r3,#0x506;cmp r2,r3;bne done;
        ldr.w r2,[r1,#0x408];movw r3,#0x101;cmp r2,r3;bne done;
        movs r2,#0;str.w r2,[r1,#0x400];
        str.w r3,[r1,#0x404];str.w r3,[r1,#0x408];
        {C('r2',(480<<16)|720)}str.w r2,[r1,#0x204];
        done:mov r0,r4;pop {{r4,r5,r6,pc}};
    ''',at)


def build():
    source=SOURCE.read_bytes()
    if b.sha(source)!=EXPECTED:raise ValueError('Exact S131 required')
    if source[T1_HOOK-b.BASE:T1_RESUME-b.BASE]!=T1_OLD:raise ValueError('T1 prologue')
    start=b.BASE+len(source)-2
    pad=bytes((-start)%4);start+=len(pad)
    lcd_original=start+0x300;t1_wrapper=start+0x340;t1_original=start+0x480
    payload=bytearray(0x4a0)
    def put(at,code,limit):
        if len(code)>limit:raise ValueError('Payload overlap')
        payload[at-start:at-start+len(code)]=code
    put(start,old.wrapper(start,lcd_original,once=True),0x300)
    put(lcd_original,old.PROLOGUE+assemble(f'{constant("r12",old.RESUME|1)}bx r12;',lcd_original+10),0x40)
    put(t1_wrapper,transition(t1_wrapper,t1_original),0x140)
    put(t1_original,T1_OLD+assemble(f'{constant("r12",T1_RESUME|1)}bx r12;',t1_original+8),0x20)
    edits=[b.Edit(old.HOOK-b.BASE,old.PROLOGUE,bytes.fromhex('00bfdff800f0')+struct.pack('<I',start|1),'LCD source: configure scaler only on transition'),
           b.Edit(T1_HOOK-b.BASE,T1_OLD,bytes.fromhex('dff800f0')+struct.pack('<I',t1_wrapper|1),'T1 writer: restore owned LCD state when leaving record geometry')]
    image,patch,changed=old.s127.apply(source,EXPECTED,edits,pad+payload)
    old.s127.check_width(image,3216)
    report=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf-8'))
    report.update(patch)
    report.update(step='S133',source_path=str(SOURCE.resolve()),source_sha256=EXPECTED,base_sha256=EXPECTED,
        sha256=b.sha(image),size=len(image),appended_bytes=len(image)-len(source),camera_verified=False,open_gate_verified=False,
        changed_offsets=sorted(set(report['changed_offsets'])|{hex(b.BASE+i) for i in changed}),
        lcd_patch=dict(source_hook=hex(old.HOOK),t1_hook=hex(T1_HOOK),source_stub=hex(start),transition_stub=hex(t1_wrapper),
                       source=[600,480],scale=[6,5],file=[3216,2160],scale_once=True),
        limitations=['Experimental repair for S132 stutter and persistent scale; hardware result unknown.',
                     'No new normal4K/OG menu; no125minute camera verification.'],
        edits=[dict(address=hex(e.offset+b.BASE),bytes=len(e.expected),note=e.name) for e in edits])
    return image,report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=b.ROOT/'output/open-gate-s133-experimental'/OUT_NAME)
    a=p.parse_args();out=a.output.resolve()
    if out.exists() or out.with_suffix('.json').exists():p.error('Refusing overwrite')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(image);out.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(dict(path=str(out),sha256=report['sha256'],bytes=len(image),camera_verified=False)))
