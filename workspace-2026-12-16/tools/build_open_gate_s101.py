"""S101: S100 plus two USB-armed overrides: fields of the struct behind 0x2006b348.. and the 4K movie bitrate.

Struct: 0x1011643a(unit, r1 struct) writes 0x2006b348.. Live stock against chain differs in 0x2006b370 (+0x1a) 600 / 0,
0x2006b374.. (+0x1c..) 0x42 / 0x40, 0x2006b398 (+0x44, +0x46) 0 / 0x4b000. Firmware rewrites these registers, so a poke does
not hold. With PRM1 armed and count P+0xa10 in 1..8, the struct is copied to P+0xb00 (0x80 bytes) and entries at P+0xa14
{u16 offset, u16 size 1/2/4, u32 value} are applied to the copy (hits P+0xa0c).

Bitrate: the mode record copy 0x103543c4 (literal 0x103543c8, already hooked) keeps working; with PRM1 armed and P+0xa00 != 0,
a record of width 3840 gets +0x14 max = P+0xa00 and +0x18 avg = P+0xa04 (hits P+0xa08). Frame size and rate are not overridden:
they are fixed in 4-byte movw sites, and the sensor timing does not follow the record.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s100 as s100

s84=s100.s84
b=s100.b
assemble,constant=s84.assemble,s84.constant
SOURCE=b.ROOT/'output/open-gate-s100/EG1630V8.BIN'
EXPECTED='3a53b1740d9bd4af4620f3584ee97a6783a49ac03b7c01ec0eb0275f9c41dc86'
STRUCT_FN=0x1011643a
STRUCT_LEN=10
STRUCT_RESUME=0x10116444
REG_BASE=0x2006b000
MODE_LIT=0x103543c8
BITRATE,BITRATE_HITS,STRUCT_HITS,COUNT,ENTRIES,COPY=0xa00,0xa08,0xa0c,0xa10,0xa14,0xb00
MAX_ENTRIES=8


def struct_stub(at):
    return assemble(f'''
        push {{r0,r2,r3,r4,r5,r6}};
        {constant('r4',s84.P)}ldr r0,[r4];{constant('r2',s84.P_MAGIC)}cmp r0,r2;bne off;
        {constant('r0',COUNT)}ldr r5,[r4,r0];cmp r5,#0;beq off;cmp r5,#{MAX_ENTRIES};bhi off;
        {constant('r2',s84.P+COPY)}movs r0,#0;
        copy:ldrb r3,[r1,r0];strb r3,[r2,r0];adds r0,#1;cmp r0,#0x80;blo copy;
        mov r1,r2;
        {constant('r0',ENTRIES)}adds r4,r4,r0;
        apply:ldrh r0,[r4];ldrh r3,[r4,#2];ldr r6,[r4,#4];
        cmp r3,#1;bne two;strb r6,[r1,r0];b next;
        two:cmp r3,#2;bne four;strh r6,[r1,r0];b next;
        four:str r6,[r1,r0];
        next:adds r4,#8;subs r5,#1;bne apply;
        {constant('r4',s84.P)}{constant('r0',STRUCT_HITS)}ldr r3,[r4,r0];adds r3,#1;str r3,[r4,r0];
        off:pop {{r0,r2,r3,r4,r5,r6}};
        push.w {{r4,r5,r6,r7,r8,lr}};
        {constant('r5',REG_BASE)}movs r7,#0;ldr r0,[r1];
        {constant('r12',STRUCT_RESUME|1)}bx r12;''',at)


def mode_stub(at,old):
    return assemble(f'''
        push {{r4,lr}};mov r4,r1;
        {constant('r12',old)}blx r12;
        {constant('r1',s84.P)}ldr r2,[r1];{constant('r3',s84.P_MAGIC)}cmp r2,r3;bne done;
        {constant('r3',BITRATE)}ldr r2,[r1,r3];cmp r2,#0;beq done;
        ldrh r3,[r4];{constant('r12',3840)}cmp r3,r12;bne done;
        str r2,[r4,#0x14];
        {constant('r3',BITRATE+4)}ldr r2,[r1,r3];str r2,[r4,#0x18];
        {constant('r3',BITRATE_HITS)}ldr r2,[r1,r3];adds r2,#1;str r2,[r1,r3];
        done:pop {{r4,pc}};''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S100 required')
    if src[STRUCT_FN-b.BASE:STRUCT_FN-b.BASE+STRUCT_LEN]!=bytes.fromhex('2de9f041664d00270868'):raise ValueError('Struct function changed')
    if struct.unpack_from('<I',src,0x1011643e+4-(0x1011643e+4)%4+0x198-b.BASE)[0]!=REG_BASE:raise ValueError('Register base changed')
    old=struct.unpack_from('<I',src,MODE_LIT-b.BASE)[0]
    if not old&1:raise ValueError('Mode hook changed')
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=struct_stub(at)
    while len(code)%4:code+=b'\0'
    mode_at=at+len(code)
    mode=mode_stub(mode_at,old)
    while len(mode)%4:mode+=b'\0'
    app=bytes(at-b.BASE-body)+code+mode
    edits=[s84.hook_bytes(src,STRUCT_FN,STRUCT_LEN,at),
           b.Edit(MODE_LIT-b.BASE,struct.pack('<I',old),struct.pack('<I',mode_at|1),'mode record copy -> bitrate override')]
    image,patch=b.apply_patch(src,edits,app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S101',base='S100 EG1630V8',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  camera_verified=False,open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),
                  overrides=dict(struct_stub=hex(at),mode_stub=hex(mode_at)))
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
