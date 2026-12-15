"""S100: S96 plus FEE6, one live word write inside the RAW correction block 0x20068500..0x200685ff.

Stock 4K against the full-height chain (S99 vs S41 registers) differs in this block: mask 0x2606 -> 0x2e0e, +0x10 0 -> 0x258,
+0x7c/+0x80 0 -> 0x02580258, +0x84 0x10001000 -> 0x10131009, +0x88 0x10001000 -> 0x0ff50ff6, +0xac 0 -> 0x4000. FEE6 changes
them during a take, so one clip compares the row ripple before and after each change. Movie-gated like FEE5, reads the word
back. Nothing is written without the command.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s96 as s96

s84=s96.s84
b=s96.b
dbg=s84.dbg
SOURCE=s96.b.ROOT/'output/open-gate-s96/EG1630V4.BIN'
EXPECTED='77f613c78ad6868a4add633f4d8709d945729e4571ce663797d35a8ff9b47df5'
CODE=0xFEE6
BLOCK,BLOCK_LEN=0x20068500,0x100


def write_code(at):
    constant,assemble,call=s84.constant,s84.assemble,s84.call
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x20;mov r4,r1;ldr r5,[r4,#0x10];ldr r6,[r4,#0x14];
        movs r0,#0;str r0,[sp,#8];str r0,[sp,#0xc];str r0,[sp,#0x10];
        str r0,[sp,#0x14];str r0,[sp,#0x18];
        {dbg.gate_code(setting=s84.GATE_SETTING)}cmp r0,#1;bne gatefail;
        ands r0,r5,#3;cmp r0,#0;bne parmfail;
        {constant('r0',BLOCK)}subs r0,r5,r0;cmp r0,#{BLOCK_LEN};bhs parmfail;
        str r6,[r5];ldr r1,[r5];
        str r5,[sp,#0xc];str r1,[sp,#0x10];
        {constant('r0',dbg.OK)}str r0,[sp,#8];b send;
        gatefail:str r0,[sp,#0xc];{constant('r0',dbg.ERR_GATE)}str r0,[sp,#8];b send;
        parmfail:{constant('r0',dbg.ERR_PARAM)}str r0,[sp,#8];str r5,[sp,#0xc];
        send:mov r0,r4;{constant('r1',dbg.OK)}movs r2,#5;add r3,sp,#8;movs r6,#0;str r6,[sp];
        {call(dbg.SEND_RESP)}
        movs r0,#0;add sp,#0x20;pop {{r4,r5,r6,pc}};''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S96 required')
    old=struct.unpack_from('<I',src,s84.OP_FD_BEGIN-b.BASE)[0]
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=dbg.pad4(write_code(at)) if hasattr(dbg,'pad4') else write_code(at)
    while len(code)%4:code+=b'\0'
    disp_at=at+len(code)
    disp=s84.dispatch_code(disp_at,[(CODE,at)],old)
    while len(disp)%4:disp+=b'\0'
    app=bytes(at-b.BASE-body)+code+disp
    edit=b.Edit(s84.OP_FD_BEGIN-b.BASE,struct.pack('<I',old),struct.pack('<I',disp_at|1),'94FD begin -> FEE6 dispatcher')
    image,patch=b.apply_patch(src,[edit],app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S100',base='S96 EG1630V4',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  camera_verified=False,open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),
                  raw_block_write=dict(code=hex(CODE),stub=hex(at),dispatcher=hex(disp_at),block=hex(BLOCK),length=hex(BLOCK_LEN)))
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
