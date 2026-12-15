"""S105: S103 with the coded frame size selectable over USB: one build for 3840x2160 + pasp, 3280x2160 and trials of other sizes.

The 4K movie size is fixed in seven width and seven height movw sites of 4 bytes, too short for ldr.w pc. Each becomes a b.w to
an 8-byte island in the dead body of 0x100bc20a (moved to appended code by S85, 152 bytes free), then to a stub that returns the
stock value, or P+0xbe0 (width) / P+0xbe4 (height) when PRM1 is armed and the word is not 0. Stubs keep APSR and every register
but the target; b.w leaves lr alone, which matters in leaf function 0x102975c4. The mode record copy takes the same size for 3840
records, and the pasp getter returns no box while a width is set. T1, T2, buffers and quarter tables stay the live parameters of
S84-S89. Unarmed behaviour equals S103. Only size values already recorded are known to work; a larger size is an experiment.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
import build_open_gate_s103 as s103

s84=s103.s84
b=s103.b
assemble,constant=s84.assemble,s84.constant
SOURCE=b.ROOT/'output/open-gate-s103/EG1630VB.BIN'
EXPECTED='b1ef82ba76feec04842819f5bddfb6b53db4297ff10a2a2c6399ec4cc0f00135'
WIDTH,HEIGHT=0xbe0,0xbe4
SITES=((0x101230e4,'r0',WIDTH),(0x100abdca,'r6',WIDTH),(0x100b0188,'r0',WIDTH),(0x100b16a0,'r0',WIDTH),(0x10293602,'lr',WIDTH),(0x10297662,'r2',WIDTH),(0x102977b0,'r3',WIDTH),
       (0x101230ec,'r1',HEIGHT),(0x100abdd0,'r8',HEIGHT),(0x100b018c,'r1',HEIGHT),(0x100b16a4,'r1',HEIGHT),(0x10293606,'r3',HEIGHT),(0x1029768a,'r2',HEIGHT),(0x102977b4,'r2',HEIGHT))
STOCK={WIDTH:3840,HEIGHT:2160}
ISLAND=0x100bc214
ISLAND_END=0x100bc2ac
MODE_LIT=0x103543c8
PASP_LIT=0x102ce694


def branch(at,target):
    o=target-(at+4)
    if not -(1<<24)<=o<(1<<24) or o&1:raise ValueError('Branch range')
    s=int(o<0);o&=(1<<25)-1
    i1,i2,imm10,imm11=o>>23&1,o>>22&1,o>>12&0x3ff,o>>1&0x7ff
    j1,j2=(~(i1^s))&1,(~(i2^s))&1
    return struct.pack('<2H',0xf000|s<<10|imm10,0x9000|j1<<13|j2<<11|imm11)


STORE={'r0':'str r0,[sp];','r1':'str r0,[sp,#4];','r2':'str r0,[sp,#8];','r3':'str r0,[sp,#0xc];','r6':'mov r6,r0;','r8':'mov r8,r0;','lr':'mov lr,r0;'}


def site_stub(at,reg,field,resume):
    return assemble(f'''
        push {{r0,r1,r2,r3,r4}};mrs r1,apsr;
        {constant('r2',s84.P)}ldr r3,[r2];{constant('r0',s84.P_MAGIC)}cmp r3,r0;bne stock;
        {constant('r3',field)}ldr r0,[r2,r3];cmp r0,#0;bne have;
        stock:movw r0,#{STOCK[field]};
        have:msr apsr_nzcvq,r1;{STORE[reg]}
        {constant('r1',resume|1)}str r1,[sp,#0x10];pop {{r0,r1,r2,r3,pc}};''',at)


def mode_stub(at,old):
    return assemble(f'''
        push {{r4,lr}};mov r4,r1;
        {constant('r12',old)}blx r12;
        {constant('r1',s84.P)}ldr r2,[r1];{constant('r3',s84.P_MAGIC)}cmp r2,r3;bne done;
        ldrh r3,[r4];{constant('r12',3840)}cmp r3,r12;bne done;
        {constant('r3',WIDTH)}ldr r2,[r1,r3];cmp r2,#0;beq height;strh r2,[r4];
        height:{constant('r3',HEIGHT)}ldr r2,[r1,r3];cmp r2,#0;beq done;strh r2,[r4,#2];
        done:pop {{r4,pc}};''',at)


def pasp_stub(at,old):
    return assemble(f'''
        {constant('r2',s84.P)}ldr r3,[r2];{constant('r12',s84.P_MAGIC)}cmp r3,r12;bne keep;
        {constant('r3',WIDTH)}ldr r3,[r2,r3];cmp r3,#0;beq keep;
        movs r2,#0;str r2,[r0];str r2,[r1];bx lr;
        keep:{constant('r12',old)}bx r12;''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S103 required')
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    for at,reg,field in SITES:
        x=next(md.disasm(src[at-b.BASE:at-b.BASE+4],at))
        if x.mnemonic!='movw' or x.op_str!=f'{reg}, #{STOCK[field]:#x}':raise ValueError(f'Unexpected site {at:#x}: {x.op_str}')
    if src[0x100bc20a-b.BASE:0x100bc20c-b.BASE]!=bytes.fromhex('00bf'):raise ValueError('S85 hook missing')
    old_mode=struct.unpack_from('<I',src,MODE_LIT-b.BASE)[0];old_pasp=struct.unpack_from('<I',src,PASP_LIT-b.BASE)[0]
    if not old_mode&1 or not old_pasp&1:raise ValueError('Literal is not code')
    if ISLAND+8*len(SITES)>ISLAND_END:raise ValueError('Island full')
    body=len(src)-2;at=(b.BASE+body+3)&~3;blob=b'';edits=[];stubs=[]
    for i,(site,reg,field) in enumerate(SITES):
        here=at+len(blob);code=site_stub(here,reg,field,site+4)
        while len(code)%4:code+=b'\0'
        blob+=code;stubs.append(here);island=ISLAND+8*i
        edits.append(b.Edit(site-b.BASE,src[site-b.BASE:site-b.BASE+4],branch(site,island),f'site {site:#x} -> island'))
        edits.append(b.Edit(island-b.BASE,src[island-b.BASE:island-b.BASE+8],bytes.fromhex('dff800f0')+struct.pack('<I',here|1),f'island {island:#x}'))
    mode_at=at+len(blob);code=mode_stub(mode_at,old_mode)
    while len(code)%4:code+=b'\0'
    blob+=code;pasp_at=at+len(blob);code=pasp_stub(pasp_at,old_pasp)
    while len(code)%4:code+=b'\0'
    blob+=code
    edits.append(b.Edit(MODE_LIT-b.BASE,struct.pack('<I',old_mode),struct.pack('<I',mode_at|1),'mode record size'))
    edits.append(b.Edit(PASP_LIT-b.BASE,struct.pack('<I',old_pasp),struct.pack('<I',pasp_at|1),'pasp gate'))
    app=bytes(at-b.BASE-body)+blob
    image,patch=b.apply_patch(src,edits,app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S105',base='S103 EG1630VB',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),camera_verified=False,
                  open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),size_stubs=[hex(x) for x in stubs])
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
