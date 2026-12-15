"""S79: S78 plus a bounded pre-activation register snapshot, no geometry change."""
import argparse,binascii,json,struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
from video_profiles_lab import assemble,constant

SOURCE=b.ROOT/'output/open-gate-s78/EG1630UK.BIN'
EXPECTED='83c15f23eb842340c3c55a8aa9ba4b08f29f0dd3f5f0fd717b6db847e24e03b1'
ENTRY=0x10110d8e
HOOK=0x10110d90
OLD=bytes.fromhex('01210279dc3b9204')
RESUME=HOOK+8
SNAP=0xd03960c0
MAGIC=0x31524550
OFFSETS=(0x20,0x24,0x28,0x218,0x21c,0x220,0x224)


def hook_code(at):
    reads=''
    for unit in (0,1):
        reads+=constant('r1',0x20380000+unit*0x40000)
        for n,offset in enumerate(OFFSETS):
            reads+=f'ldr r2,[r1,#{offset}];str r2,[r3,#{8+unit*28+n*4}];'
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        ldrb r1,[r0,#4];cmp r1,#0;bne done;
        {constant('r3',s73.OVR)}ldr r1,[r3];
        {constant('r2',s73.OVR_MAGIC)}cmp r1,r2;bne done;
        ldr r1,[r3,#0xc];cmp r1,#1;bne done;
        ldr r1,[r3,#0x30];cmp r1,#0;bne done;
        {constant('r2',0xc180afec)}ldr r1,[r2];cmp r1,#0;beq done;
        movs r1,#1;str r1,[r3,#0x30];
        {constant('r3',SNAP)}movs r1,#0;str r1,[r3];
        ldr r1,[sp,#20];str r1,[r3,#4];
        {reads}
        {constant('r1',MAGIC)}str r1,[r3];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        movs r1,#1;ldrb r2,[r0,#4];subs r3,#0xdc;lsls r2,r2,#18;
        {constant('r12',RESUME|1)}bx r12;''',at)


def build():
    source=SOURCE.read_bytes()
    if b.sha(source)!=EXPECTED or binascii.crc_hqx(source,0):raise ValueError('Require exact S78')
    if source[HOOK-b.BASE:RESUME-b.BASE]!=OLD:raise ValueError('Activation prologue mismatch')
    body=source[:-2];at=(b.BASE+len(body)+3)&~3
    append=bytes(at-b.BASE-len(body))+dbg.pad4(hook_code(at))
    edit=b.Edit(HOOK-b.BASE,OLD,bytes.fromhex('dff800f0')+struct.pack('<I',at|1),'One pre-activation diagnostic snapshot')
    image,patch=b.apply_patch(source,[edit],append,expected_sha256=EXPECTED,base=b.BASE,capacity=len(body)+len(append))
    changed={i for i in range(len(body)) if source[i]!=image[i]}
    if not changed<=set(range(HOOK-b.BASE,RESUME-b.BASE)) or binascii.crc_hqx(image,0):raise ValueError('Unexpected output')
    previous=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    report=dict(previous);report.update(patch)
    report.update(step='S79',base='S78 EG1630UK',source_path=str(SOURCE),source_sha256=EXPECTED,
        base_sha256=EXPECTED,sha256=b.sha(image),size=len(image),camera_verified=False,
        debug_layout=dict(previous['debug_layout'],s79_prestart_hook=hex(at)),
        changed_offsets=sorted(set(previous['changed_offsets'])|{hex(b.BASE+i) for i in changed}),
        prestart=dict(address=hex(SNAP),length=64,magic=hex(MAGIC),flag=hex(s73.OVR+0x30),
                      offsets=[hex(x) for x in OFFSETS],gate='OVRT, patch count 1, dual nonzero, unit 0, flag 0',
                      layout='magic, caller LR, 7 IMP0 words, 7 IMP1 words',atomic=False),
        open_gate_verified=False)
    return image,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()):p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists():p.error('Refusing overwrite')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(file=str(out),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':main()
