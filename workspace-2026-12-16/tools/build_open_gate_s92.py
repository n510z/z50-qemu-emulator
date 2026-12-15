"""S92: S91-r1 plus ISP interrupt journal and an optional, USB-armed frame-end substitute.

At resizer width != 4000 ISP status bit 6 stops at record start, FUN_100c7cce never counts a frame end,
so FrontEnd records never finish and the movie cannot close. Hook at FUN_100c7cce entry (msg 0x41082800):
  always  tag 5 journal {status (enabled bits), 0x20068140, frames queued c261de14}
  only when PRM1 armed and P+0x7e0 != 0: if status & P+0x7e0 and queued >= P+0x7e4, set status bit 6 in
  the dispatcher's local copy (no register write) and count P+0x7e8. Unarmed and in photo mode it does nothing.
This is a diagnostic workaround, not a proof that the frame-end hardware finished.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s91 as s91

s90=s91.s90
b=s91.b
s84=s91.s84
SOURCE=b.ROOT/'output/open-gate-s91-r1/EG1630UZ.BIN'
EXPECTED='e56286d5ebd7a271d01a79bcad1fbef084f068a5cd4b5f613f4fbeed310bfbf8'
ENTRY=0x100c7cce
MESSAGE=0x41082800
QUEUED=0xc261de14
BUSY=0x20068140
TRIGGER,THRESHOLD,HITS=0x7e0,0x7e4,0x7e8


def stub(at,log,src):
    literal=s91.word(src,0x100c80cc)
    return s90.assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {s90.constant('r2',MESSAGE)}cmp r0,r2;bne done;
        ldr r1,[r1];{s90.constant('r3',QUEUED)}ldr r3,[r3];{s90.constant('r2',BUSY)}ldr r2,[r2];
        mov.w r0,#{5<<28};ldr.w r12,[sp,#20];bl #{log:#x};
        ldr r0,[sp,#4];{s90.constant('r1',s84.P)}ldr r2,[r1];{s90.constant('r3',s84.P_MAGIC)}cmp r2,r3;bne done;
        ldr.w r2,[r1,#{TRIGGER}];cmp r2,#0;beq done;
        ldr r3,[r0];tst r3,r2;beq done;
        {s90.constant('r12',QUEUED)}ldr.w r12,[r12];ldr.w r2,[r1,#{THRESHOLD}];cmp r12,r2;blo done;
        orr r3,r3,#0x40;str r3,[r0];
        ldr.w r2,[r1,#{HITS}];adds r2,#1;str.w r2,[r1,#{HITS}];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        push.w {{r4,r5,r6,r7,r8,lr}};{s90.constant('r2',literal)}mov r4,r1;cmn r0,r2;
        {s91.back(ENTRY+10)}''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S91-r1 required')
    if src[ENTRY-b.BASE:ENTRY-b.BASE+12].hex()!='2de9f041fe4a0c46d04251d1':raise ValueError('Unexpected FUN_100c7cce entry')
    old=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    log=int(old['frame_journal']['stubs']['log'],16)
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=s90.dbg.pad4(stub(at,log,src))
    app=bytes(at-b.BASE-body)+code
    image,patch=b.apply_patch(src,[s84.hook_bytes(src,ENTRY,10,at)],app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(old);report.update(patch)
    report.update(step='S92',base='S91-r1 EG1630UZ',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  camera_verified=False,open_gate_verified=False,changed_offsets=sorted(set(old['changed_offsets'])|set(changed)),
                  isp_journal=dict(stub=hex(at),trigger=hex(s84.P+TRIGGER),threshold=hex(s84.P+THRESHOLD),hits=hex(s84.P+HITS)))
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
