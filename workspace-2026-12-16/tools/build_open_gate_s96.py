"""S96: S93 plus a USB-armed patch table for sensor setup frames: one build for every sensor value we want to compare.

The ch8 FIFO filler hook 0x1006990c gets a new first stage. With PRM1 armed and count P+0x900 in 1..32, a transaction
starting (index 0, data register ch8, 0x81 frame, up to 64 halfwords, aligned buffer) whose register matches a table
entry {u16 register, u16 halfword index, u16 value, u16 reserved} at P+0x904 is copied to SCRATCH, patched, and sent
from the copy with the old window rewrite skipped, so a patched register 0 frame carries exactly the values asked for
(hits P+0x8fc). Any other frame goes to the old S50 hook unchanged. The original buffer may be read-only EG: never written.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s93 as s93
import build_diag_s47 as s47

s90=s93.s90
b=s93.b
s84=s93.s84
SOURCE=b.ROOT/'output/open-gate-s93/EG1630V1.BIN'
EXPECTED='5922db68068bbbfba2067301a83c9143a133ddb94363dd83cde9f3cf00cb97e9'
SCRATCH=0xd0395f00
WORDS=64
COUNT,TABLE,HITS=0x900,0x904,0x8fc
MAX_ENTRIES=32
LITERAL=s47.SIO_HOOK+4


def stub(at,old):
    return s90.assemble(f'''
        push {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        mov r7,r0;
        {s90.constant('r4',s84.P)}ldr r1,[r4];{s90.constant('r2',s84.P_MAGIC)}cmp r1,r2;bne oldpath;
        {s90.constant('r1',COUNT)}ldr r5,[r4,r1];cmp r5,#0;beq oldpath;cmp r5,#{MAX_ENTRIES};bhi oldpath;
        ldr r1,[r7,#0x30];cmp r1,#0;bne oldpath;
        ldr r1,[r7,#0x1c];{s90.constant('r2',s47.SIO_DATA)}cmp r1,r2;bne oldpath;
        ldr r6,[r7,#0x2c];cmp r6,#3;blo oldpath;cmp r6,#{WORDS};bhi oldpath;
        ldr r2,[r7,#0x28];cmp r2,#0;beq oldpath;tst r2,#1;bne oldpath;
        ldrh r3,[r2];cmp r3,#0x81;bne oldpath;
        ldrh r3,[r2,#2];lsls r3,r3,#8;ldrh r1,[r2,#4];orrs r3,r1;
        {s90.constant('r0',TABLE)}adds r4,r4,r0;
        movs r0,#0;
        find:ldrh r1,[r4];cmp r1,r3;beq found;adds r4,#8;adds r0,#1;cmp r0,r5;blo find;b oldpath;
        found:{s90.constant('r1',SCRATCH)}movs r0,#0;
        copy:ldrh r5,[r2,r0];strh r5,[r1,r0];adds r0,#2;cmp.w r0,r6,lsl #1;blo copy;
        {s90.constant('r4',s84.P)}{s90.constant('r0',COUNT)}ldr r5,[r4,r0];{s90.constant('r0',TABLE)}adds r4,r4,r0;
        apply:ldrh r0,[r4];cmp r0,r3;bne next;
        ldrh r0,[r4,#2];cmp r0,r6;bhs next;ldrh r2,[r4,#4];lsls r0,r0,#1;strh r2,[r1,r0];
        next:adds r4,#8;subs r5,#1;bne apply;
        str r1,[r7,#0x28];
        {s90.constant('r4',s84.P)}{s90.constant('r0',HITS)}ldr r1,[r4,r0];adds r1,#1;str r1,[r4,r0];
        pop {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        push {{r4,r5,r6,lr}};ldrd r2,r1,[r0,#0x2c];movs r5,#0;
        {s90.constant('r12',s47.SIO_RESUME|1)}bx r12;
        oldpath:pop {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        {s90.constant('r12',old)}bx r12;''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S93 required')
    old=struct.unpack_from('<I',src,LITERAL-b.BASE)[0]
    if src[s47.SIO_HOOK-b.BASE:s47.SIO_HOOK-b.BASE+4]!=bytes.fromhex('dff800f0') or not old&1:raise ValueError('Hook changed')
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=s90.dbg.pad4(stub(at,old))
    app=bytes(at-b.BASE-body)+code
    edit=b.Edit(LITERAL-b.BASE,src[LITERAL-b.BASE:LITERAL-b.BASE+4],struct.pack('<I',at|1),'sensor hook -> patch table')
    image,patch=b.apply_patch(src,[edit],app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S96',base='S93 EG1630V1',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  camera_verified=False,open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),
                  sensor_patch=dict(stub=hex(at),count=hex(s84.P+COUNT),table=hex(s84.P+TABLE),hits=hex(s84.P+HITS),scratch=hex(SCRATCH)))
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
