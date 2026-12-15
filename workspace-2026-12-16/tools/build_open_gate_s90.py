"""S90: S89 plus RAM breadcrumbs around native movie finalization calls.

No calls are skipped; no completion/status is forced. Main routine 0x10256f12
is relocated instruction-for-instruction with literal loads resolved. Metadata
wrapper 0x1045808e records mutex acquisition and metadata call separately.
P+0x500..0x7ff is inside the existing live-parameter allocation, previously unused.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s84 as s84
from video_profiles_lab import assemble, constant

SOURCE=b.ROOT/'output/open-gate-s89/EG1630UW.BIN'
EXPECTED='e46d90ff833b9226aba6cd9af32b786717185b9662d1bbae2d090c43e188a5be'
MAIN, META=0x10256f12,0x1045808e
TRACE=s84.P+0x500
MAGIC=0x304e4946  # FIN0
STAGES={1:'finish entry',2:'before file statistics',3:'after file statistics',
        4:'before metadata',5:'after metadata',6:'before timestamp',7:'after timestamp',
        8:'before MOVS finalization request',9:'after MOVS finalization request',
        10:'before storage release',11:'after storage release',12:'finish returned',
        20:'before metadata mutex',21:'after metadata mutex',22:'before metadata builder',
        23:'after metadata builder',24:'after metadata mutex release'}


def invoke(address):
    return constant('r12', address)+ 'blx r12;'


def mark(stage, start=False, finish=False):
    # Preserve r0-r3/r12/LR and APSR, maintain 8-byte stack alignment.
    # Header magic + active prevents unrelated still-image calls from logging.
    check=(constant('r0',s84.P)+'ldr r1,[r0];'+constant('r2',s84.P_MAGIC)+
           f'cmp r1,r2;bne skip_{stage};') if start else (
           constant('r0',TRACE)+'ldr r1,[r0];'+constant('r2',MAGIC)+
           f'cmp r1,r2;bne skip_{stage};ldr r1,[r0,#12];cmp r1,#1;bne skip_{stage};')
    init=(constant('r0',TRACE)+constant('r2',MAGIC)+'str r2,[r0];movs r1,#1;str r1,[r0,#12];') if start else ''
    end='movs r1,#0;str r1,[r0,#12];' if finish else ''
    return f'''push {{r0-r3,r12,lr}};mrs r3,apsr;push {{r2,r3}};
        {check}{init}movs r1,#{stage};str r1,[r0,#4];
        ldr r2,[sp,#8];str r2,[r0,#{0x20+stage*16}];
        add.w r2,sp,#32;str r2,[r0,#{0x24+stage*16}];
        ldr r2,[sp,#28];str r2,[r0,#{0x28+stage*16}];
        str r1,[r0,#{0x2c+stage*16}];dmb sy;{end}
        skip_{stage}:pop {{r2,r3}};msr apsr_nzcvq,r3;pop {{r0-r3,r12,lr}};'''


def main_code(at):
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x38;
        {mark(1,start=True)}
        {constant('r1',0xc2895a84)}movs r4,#0;movs r2,#0x24;add r0,sp,#0x10;
        str r4,[sp,#4];str r4,[sp];str r4,[sp,#8];{invoke(0x10172fb4)}
        {constant('r5',0xc288ff38)}ldrd r0,r6,[r5,#0x14];cmp r6,r0;bhs done;
        cmp r6,#10;bhs done;
        mov r0,r6;{mark(2)}{invoke(0x10255963)}{mark(3)}
        add r2,sp,#4;mov r3,sp;add r1,sp,#0x10;mov r0,r6;
        {mark(4)}{invoke(0x10257027)}{mark(5)}
        cmp r0,#0;bne meta_ok;str r4,[sp,#4];str r4,[sp];
        meta_ok:add r1,sp,#8;mov r0,r6;{mark(6)}{invoke(0x10256fa5)}{mark(7)}
        ldr r3,[sp];mov r0,r6;ldrd r2,r1,[sp,#4];
        {mark(8)}{invoke(0x1026e2a3)}{mark(9)}
        mov r0,r6;{mark(10)}{invoke(0x1026ebab)}{mark(11)}
        ldr r0,[r5,#0x18];adds r0,#1;str r0,[r5,#0x18];
        done:{mark(12,finish=True)}add sp,#0x38;pop {{r4,r5,r6,pc}};''',at)


def meta_code(at):
    return assemble(f'''
        push {{r4,r5,r6,lr}};mov r4,r1;mov r5,r0;
        {constant('r0',0xc284cc6c)}{mark(20)}{invoke(0x10172f45)}{mark(21)}
        mov r1,r4;mov r0,r5;{mark(22)}{invoke(0x1027cc5b)}{mark(23)}
        mov r4,r0;{constant('r0',0xc284cc6c)}{invoke(0x10172f3f)}{mark(24)}
        mov r0,r4;pop {{r4,r5,r6,pc}};''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Require exact S89 EG')
    # Disassembly and original PC-relative literal targets audited on selected bytes.
    checks={MAIN:'70b58eb0704900242422',META:'70b50c4605466a481af555ff'}
    for a,h in checks.items():
        if src[a-b.BASE:a-b.BASE+len(bytes.fromhex(h))].hex()!=h:raise ValueError(f'Unexpected entry {a:#x}')
    for a,v in ((0x102570d8,0xc2895a84),(0x102570d0,0xc288ff38),(0x10458240,0xc284cc6c)):
        if struct.unpack_from('<I',src,a-b.BASE)[0]!=v:raise ValueError(f'Unexpected literal {a:#x}')
    old=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body=src[:-2];at=(b.BASE+len(body)+3)&~3
    main=dbg.pad4(main_code(at));ma=at+len(main)
    app=bytes(at-b.BASE-len(body))+main+dbg.pad4(meta_code(ma))
    edits=[s84.hook_bytes(src,MAIN,10,at),s84.hook_bytes(src,META,12,ma)]
    image,patch=b.apply_patch(src,edits,app,expected_sha256=EXPECTED,base=b.BASE,capacity=len(body)+len(app))
    changed={b.BASE+i for i in range(len(body)) if src[i]!=image[i]}
    allowed=set(range(MAIN,MAIN+10))|set(range(META,META+12))
    if not changed<=allowed or binascii.crc_hqx(image,0):raise ValueError('Unexpected changes')
    report=dict(old);report.update(patch)
    report.update(step='S90',base='S89 EG1630UW',source_path=str(SOURCE),source_sha256=EXPECTED,
                  sha256=b.sha(image),size=len(image),camera_verified=False,open_gate_verified=False,
                  finish_trace=dict(base=hex(TRACE),magic=hex(MAGIC),main=hex(at),metadata=hex(ma),stages=STAGES,
                                    scope='RAM breadcrumbs only; finalization unchanged'),
                  changed_offsets=sorted(set(old['changed_offsets'])|{hex(a) for a in changed}))
    return image,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()) or out.exists() or out.with_suffix('.json').exists():p.error('New workspace output required')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(file=str(out),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':main()
