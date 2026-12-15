"""S91: S90-r1 plus a RAM journal of the per-frame completion path in CaptureService.

Why: at resizer width != 4000 frames in flight (c18c0650) grow from record start although BACKEND stage
queues keep moving. Journal shows message order and record mask per frame. No call skipped, no value changed.

Hooks (relocated prologues, then the original code continues):
  0x10142342 capture callback  tag 1 {msg, rec, rec[0] | mask<<24}; rec only for 0x41a0040 / 0x4190008
  0x10149754 set mask bit      tag 2 {rec, bits, rec[0] | mask<<24}
  0x1014903a clear mask bit    tag 3 {rec, bits, rec[0] | mask<<24}
  0x1014900a in-flight--       tag 4
Entry = {tag<<28 | lr&0x0fffffff, a, b, c}. J = 0xd0390000, 1280 entries (S48 proved this pool RAM unused).
Count P+0x7f0: only logged while PRM1 armed and count < CAP; the client holds it at CAP in preview.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s90 as s90
import build_open_gate_s90r1 as r1

b=s90.b
s84=s90.s84
SOURCE=b.ROOT/'output/open-gate-s90-r1/EG1630UX.BIN'
EXPECTED='a40f546c0258a5649296289f8b0ac392c06564f905d5fb4bc161c3b81dc9b058'
JOURNAL=0xd0390000
CAP=1280
COUNT=s84.P+0x7f0
MSG,SET,CLEAR,DEC=0x10142342,0x10149754,0x1014903a,0x1014900a
REC_MSGS=(0x41a0040,0x4190008)


def word(src,at):
    return struct.unpack_from('<I',src,at-b.BASE)[0]


def logger_plain(at):
    # S91-r1. r0 tag<<28, r1-r3 data, r12 caller lr. Plain counter: a two-core race can overwrite one entry.
    return s90.assemble(f'''
        push {{r4,r5,r6,lr}};
        {s90.constant('r4',s84.P)}ldr r5,[r4];{s90.constant('r6',s84.P_MAGIC)}cmp r5,r6;bne out;
        {s90.constant('r4',COUNT)}ldr r5,[r4];{s90.constant('r6',CAP)}cmp r5,r6;bhs out;
        adds r6,r5,#1;str r6,[r4];
        {s90.constant('r6',JOURNAL)}add.w r6,r6,r5,lsl #4;
        bic r12,r12,#0xf0000000;orr r0,r0,r12;
        str r0,[r6];str r1,[r6,#4];str r2,[r6,#8];str r3,[r6,#12];dmb sy;
        out:pop {{r4,r5,r6,pc}};''',at)


def logger(at):
    # S91 as flashed: camera dropped off USB the moment PRM1 armed this ldrex path (2026-11-04). Do not reuse.
    return s90.assemble(f'''
        push {{r4,r5,r6,lr}};
        {s90.constant('r4',s84.P)}ldr r5,[r4];{s90.constant('r6',s84.P_MAGIC)}cmp r5,r6;bne out;
        {s90.constant('r4',COUNT)}
        retry:ldrex r5,[r4];{s90.constant('r6',CAP)}cmp r5,r6;bhs full;
        adds r6,r5,#1;strex lr,r6,[r4];cmp.w lr,#0;bne retry;
        {s90.constant('r6',JOURNAL)}add.w r6,r6,r5,lsl #4;
        bic r12,r12,#0xf0000000;orr r0,r0,r12;
        str r0,[r6];str r1,[r6,#4];str r2,[r6,#8];str r3,[r6,#12];dmb sy;
        b out;
        full:clrex;
        out:pop {{r4,r5,r6,pc}};''',at)


def back(target):
    return s90.constant('r12',target|1)+'bx r12;'


def build_stubs(start,src,log_code=logger):
    """Assemble logger and stubs at fixed addresses; each stub ends by resuming the relocated original."""
    log=start
    code=s90.dbg.pad4(log_code(log))
    at=log+len(code)
    def call(tag):
        return f'mov.w r0,#{tag<<28};ldr.w r12,[sp,#20];bl #{log:#x};'
    msg=at
    r3=word(src,0x10142500);r8=word(src,0x101424f0)
    code_msg=s90.assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        movs r2,#0;movs r3,#0;
        {s90.constant('r12',REC_MSGS[0])}cmp r0,r12;bne other;mov r2,r1;b record;
        other:{s90.constant('r12',REC_MSGS[1])}cmp r0,r12;bne plain;cmp r1,#0;beq plain;ldr r2,[r1,#8];
        record:cmp r2,#0;beq plain;ldr r3,[r2];ldrb.w r12,[r2,#12];orr r3,r3,r12,lsl #24;
        plain:mov r1,r0;{call(1)}
        pop {{r0,r1,r2,r3,r12,lr}};
        push.w {{r4,r5,r6,r7,r8,sb,sl,fp,lr}};
        {s90.constant('r3',r3)}sub sp,#0x44;{s90.constant('r8',r8)}
        {back(MSG+12)}''',msg)
    code+=s90.dbg.pad4(code_msg);at=msg+len(s90.dbg.pad4(code_msg))
    def mask_stub(tag,at,tail):
        return s90.assemble(f'''
            push {{r0,r1,r2,r3,r12,lr}};
            mov r2,r1;mov r1,r0;ldr r3,[r0];ldrb.w r12,[r0,#12];orr r3,r3,r12,lsl #24;
            {call(tag)}
            pop {{r0,r1,r2,r3,r12,lr}};
            {tail}''',at)
    set_at=at
    c=s90.dbg.pad4(mask_stub(2,set_at,f'''push {{r4,r5,r6,lr}};mov r4,r0;{s90.constant('r0',word(src,0x1014981c))}
        mov r5,r1;{back(SET+8)}'''))
    code+=c;at+=len(c)
    clear_at=at
    c=s90.dbg.pad4(mask_stub(3,clear_at,f'''push {{r4,r5,r6,lr}};mov r5,r0;{s90.constant('r0',word(src,0x10149370))}
        mov r6,r1;movw r1,#0x3e8;{back(CLEAR+12)}'''))
    code+=c;at+=len(c)
    dec_at=at
    c=s90.dbg.pad4(s90.assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};movs r1,#0;movs r2,#0;movs r3,#0;
        {call(4)}
        pop {{r0,r1,r2,r3,r12,lr}};
        {s90.constant('r0',word(src,0x10149370))}movw r1,#0x3e8;push {{r4,lr}};
        {s90.constant('r12',0x10172f5a|1)}blx r12;{back(DEC+12)}''',dec_at))
    code+=c
    return code,dict(log=log,msg=msg,set=set_at,clear=clear_at,dec=dec_at)


def build(revision=False):
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S90-r1 required')
    checks={MSG:'2de9f04f6e4b91b0dff8a481',SET:'70b5044630480d4640f2e831',CLEAR:'70b50546cc480e4640f2e831',
            DEC:'d94840f2e83110b529f0a2ff'}
    for a,h in checks.items():
        if src[a-b.BASE:a-b.BASE+len(bytes.fromhex(h))].hex()!=h:raise ValueError(f'Unexpected entry {a:#x}')
    if word(src,0x10142500)!=0x419001b:raise ValueError('Callback literal changed')
    body=len(src)-2;start=(b.BASE+body+3)&~3
    code,addr=build_stubs(start,src,logger_plain if revision else logger)
    app=bytes(start-b.BASE-body)+code
    edits=[s84.hook_bytes(src,MSG,12,addr['msg']),s84.hook_bytes(src,SET,8,addr['set']),
           s84.hook_bytes(src,CLEAR,12,addr['clear']),s84.hook_bytes(src,DEC,12,addr['dec'])]
    image,patch=b.apply_patch(src,edits,app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    old=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(old);report.update(patch)
    report.update(step='S91-r1' if revision else 'S91',base='S90-r1 EG1630UX',source_path=str(SOURCE),source_sha256=EXPECTED,
                  sha256=b.sha(image),size=len(image),camera_verified=False,open_gate_verified=False,
                  changed_offsets=sorted(set(old['changed_offsets'])|set(changed)),
                  frame_journal=dict(base=hex(JOURNAL),entries=CAP,count=hex(COUNT),stubs={k:hex(v) for k,v in addr.items()},
                                     scope='RAM journal only; prologues relocated, no call skipped'))
    return image,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--revision',action='store_true');a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()) or out.exists() or out.with_suffix('.json').exists():p.error('New workspace output required')
    image,report=build(a.revision);out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(file=str(out),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':main()
