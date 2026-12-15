"""S106: S105 with the LCD window full screen in 4K movie mode, and a USB-selectable T2 record for the 4K preview.

Camera 2026-11-04 (S105): replacing the result (0,38,720,442) of FUN_101681f4 by (0,0,720,480) fills the LCD; during record it
shows the whole open gate; the preview stays a 16:9 picture because T2 type 4 step 4/1 reads 794*4 = 3176 of 3728 rows.
Window: hook literal 0x10168364 moves to a stub that replaces that exact result when setting 0x158e == 1 (movie) and
FUN_1034f752 (D0A0 value) <= 2 (4K sizes); other views, 1080p and photo keep theirs. Then the S103 stub runs, with its journal
capped to 32 entries: 64 ran past the end of P.
Preview: T2 lookup literal 0x10100f28 moves to a stub: with PRM1 armed and P+0x6e0 != 0, record 0x1136df0c becomes the copy at
P+0x640 (0x94 B), hits P+0x6e4. preview_record builds the copy. Step, a and b for a new preview step are unverified.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s105 as s105
import resizer_filter_model as model

s84=s105.s84
b=s105.b
dbg=s84.dbg
assemble,constant=s84.assemble,s84.constant
SOURCE=b.ROOT/'output/open-gate-s105/EG1630VD.BIN'
EXPECTED='1d855cfc98c3a11d5b6f56e0a14e580357c2fcb4639f5ea2ff4bd8c09b74b009'
RECT_LIT=0x10168364
T2_LIT=0x10100f28
SIZE_VALUE=0x1034f752
MOVIE_SETTING=0x158e
FROM=struct.unpack('<2I',struct.pack('<4h',0,38,720,442))
TO=struct.unpack('<2I',struct.pack('<4h',0,0,720,480))
T2_PREVIEW=0x1136df0c
COPY,ENABLE,HITS=0x640,0x6e0,0x6e4


def preview_record(old,num=9,den=2,c0=.5,a=2,b_value=1195):
    P,(b1,b2)=model.design(num,den,c0)
    r=bytearray(old);t1,t2=[len(p) for p in b1],[len(p) for p in b2]
    c1,c2=[c for p in b1 for c in p],[c for p in b2 for c in p]
    if len(c1)>16 or len(c2)>24:raise ValueError('Filter does not fit the record')
    r[0x05]=P
    for at,t in ((0x1c,t1),(0x24,t1),(0x44,t2),(0x4c,t2)):r[at:at+8]=bytes(t).ljust(8,b'\0')
    r[0x2c:0x3c]=bytes(c1).ljust(16,b'\0');r[0x54:0x6c]=bytes(c2).ljust(24,b'\0')
    r[0x78]=a;r[0x7a:0x7c]=num.to_bytes(2,'little');r[0x7c:0x7e]=b_value.to_bytes(2,'little');r[0x7e:0x80]=den.to_bytes(2,'little')
    return bytes(r)


def rect_stub(at,old):
    return assemble(f'''
        ldr r0,[r4];{constant('r1',FROM[0])}cmp r0,r1;bne go;
        ldr r0,[r4,#4];{constant('r1',FROM[1])}cmp r0,r1;bne go;
        {dbg.gate_code(setting=MOVIE_SETTING)}cmp r0,#1;bne go;
        {constant('r12',SIZE_VALUE|1)}blx r12;cmp r0,#2;bhi go;
        {constant('r0',TO[0])}str r0,[r4];{constant('r0',TO[1])}str r0,[r4,#4];
        go:{constant('r12',old)}bx r12;''',at)


def t2_stub(at,old):
    return assemble(f'''
        push {{r4,lr}};
        {constant('r12',old)}blx r12;
        {constant('r1',T2_PREVIEW)}cmp r0,r1;bne done;
        {constant('r1',s84.P)}ldr r2,[r1];{constant('r3',s84.P_MAGIC)}cmp r2,r3;bne done;
        {constant('r3',ENABLE)}ldr r2,[r1,r3];cmp r2,#0;beq done;
        {constant('r3',HITS)}ldr r2,[r1,r3];adds r2,#1;str r2,[r1,r3];
        {constant('r3',COPY)}adds r0,r1,r3;
        done:pop {{r4,pc}};''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S105 required')
    old_rect=struct.unpack_from('<I',src,RECT_LIT-b.BASE)[0];old_t2=struct.unpack_from('<I',src,T2_LIT-b.BASE)[0]
    if not old_rect&1 or not old_t2&1:raise ValueError('Literal is not code')
    stub=(old_rect&~1)-b.BASE
    hit=[i for i in range(stub,stub+0x90,2) if src[i:i+2]==bytes.fromhex('4029')]
    if len(hit)!=1:raise ValueError('Journal cap not found')
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=rect_stub(at,old_rect)
    while len(code)%4:code+=b'\0'
    t2_at=at+len(code);t2=t2_stub(t2_at,old_t2)
    while len(t2)%4:t2+=b'\0'
    app=bytes(at-b.BASE-body)+code+t2
    edits=[b.Edit(RECT_LIT-b.BASE,struct.pack('<I',old_rect),struct.pack('<I',at|1),'rectangle hook -> 4K movie full screen'),
           b.Edit(T2_LIT-b.BASE,struct.pack('<I',old_t2),struct.pack('<I',t2_at|1),'T2 lookup -> preview record'),
           b.Edit(hit[0],bytes.fromhex('4029'),bytes.fromhex('2029'),'journal cap 64 -> 32')]
    image,patch=b.apply_patch(src,edits,app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S106',base='S105 EG1630VD',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),camera_verified=False,
                  open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),rect_stub=hex(at),t2_stub=hex(t2_at))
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
