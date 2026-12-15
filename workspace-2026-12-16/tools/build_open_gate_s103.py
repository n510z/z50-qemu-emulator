"""S103: S101 with the S102 picture chain as ROM bytes, plus a journal and live override of the display rectangle function.

Unarmed picture path equals S102: sensor window start 26 static, S34/S35/S38 back at stock. FUN_101681f4 fits a source into a
view and returns a rectangle (Z30 sibling: 720x480 view, stock (0,36,720,442)). Its last 8 bytes before the epilogue, 0x10168360,
move to a stub. With PRM1 armed it journals to P+0xc00, count P+0xbe8 (64 entries of 32 B): {kind r7, view W|H, source rect
l|t, r|b, result l|t, r|b, caller, 0} and, when P+0xbec != 0, replaces a result equal to {P+0xbec, P+0xbf0} by {P+0xbf4,
P+0xbf8}, hits P+0xbfc. Which caller drives the LCD is not known yet; nothing changes without USB arming.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s101 as s101
import build_open_gate_s102 as s102
import build_open_gate_s97 as s97

s84=s101.s84
b=s101.b
assemble,constant=s84.assemble,s84.constant
SOURCE=b.ROOT/'output/open-gate-s101/EG1630V9.BIN'
EXPECTED='c6446924aafb3d1868affee475a2c4c976360b7b3fb00d7788e608f63768eeff'
HOOK=0x10168360
RETURN=0x101681e6
COUNT,LOG=0xbe8,0xc00
MATCH_TL,MATCH_BR,NEW_TL,NEW_BR=0xbec,0xbf0,0xbf4,0xbf8
HITS=0xbfc
ENTRIES,ENTRY=64,32


def stub(at):
    return assemble(f'''
        ldrsh.w r0,[r4,#2];lsls r1,r0,#31;beq aligned;
        ldrh r1,[r4,#6];adds r0,#1;strh r0,[r4,#2];adds r1,#1;strh r1,[r4,#6];
        aligned:
        {constant('r0',s84.P)}ldr r1,[r0];{constant('r2',s84.P_MAGIC)}cmp r1,r2;bne done;
        {constant('r3',COUNT)}ldr r1,[r0,r3];cmp r1,#{ENTRIES};bhs nolog;
        lsls r2,r1,#5;{constant('r3',LOG)}adds r3,r3,r0;adds r2,r2,r3;
        str r7,[r2];ldr r3,[r6];str r3,[r2,#4];ldr r3,[r5];str r3,[r2,#8];ldr r3,[r5,#4];str r3,[r2,#0xc];
        ldr r3,[r4];str r3,[r2,#0x10];ldr r3,[r4,#4];str r3,[r2,#0x14];
        ldr r3,[sp,#0x6c];str r3,[r2,#0x18];
        adds r1,#1;{constant('r3',COUNT)}str r1,[r0,r3];
        nolog:
        {constant('r3',MATCH_TL)}ldr r1,[r0,r3];cmp r1,#0;beq done;ldr r2,[r4];cmp r1,r2;bne done;
        {constant('r3',MATCH_BR)}ldr r1,[r0,r3];ldr r2,[r4,#4];cmp r1,r2;bne done;
        {constant('r3',NEW_TL)}ldr r1,[r0,r3];str r1,[r4];
        {constant('r3',NEW_BR)}ldr r1,[r0,r3];str r1,[r4,#4];
        {constant('r3',HITS)}ldr r1,[r0,r3];adds r1,#1;str r1,[r0,r3];
        done:add sp,#0x4c;
        {constant('r12',RETURN|1)}bx r12;''',at)


def build():
    src=SOURCE.read_bytes();s13=s102.S13.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S101 required')
    if src[HOOK-b.BASE:HOOK-b.BASE+8]!=bytes.fromhex('b4f90200c10704d0'):raise ValueError('Hook site changed')
    if src[HOOK+0x12-b.BASE:HOOK+0x16-b.BASE]!=bytes.fromhex('13b037e7'):raise ValueError('Epilogue changed')
    if src[RETURN-b.BASE:RETURN-b.BASE+4]!=bytes.fromhex('bde8f08f'):raise ValueError('Common return changed')
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=stub(at)
    while len(code)%4:code+=b'\0'
    edits=[b.Edit(a-b.BASE,src[a-b.BASE:a-b.BASE+n],s13[a-b.BASE:a-b.BASE+n],name) for a,n,name in s102.REVERT]
    edits.append(b.Edit(s97.START_AT-b.BASE,bytes.fromhex('2023'),bytes((s97.START,0x23)),'sensor window start 32 -> 26'))
    edits.append(s84.hook_bytes(src,HOOK,8,at))
    app=bytes(at-b.BASE-body)+code
    image,patch=b.apply_patch(src,edits,app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S103',base='S101 EG1630V9',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  camera_verified=False,open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),rect_stub=hex(at))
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
