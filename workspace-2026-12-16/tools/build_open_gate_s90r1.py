"""S90-r1 also traces native drain/wait before per-file finalization.

Preserves the original S90 build. No waits, calls or completion flags are removed.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s90 as s90

b=s90.b
SOURCE=b.ROOT/'output/open-gate-s90/EG1630UX.BIN'
EXPECTED='d7d895e9e4fc642ec70cea79befacbf4c8d488749d3f6bfefdae76ebbd1adceb'
DRAIN=0x10256f88
STAGES={25:'before encoder drain',26:'after encoder drain',
        27:'before recorder cleanup',28:'after recorder cleanup',
        29:'before OS call 0x80560100',30:'after OS call 0x80560100',
        31:'before finalized-file count',32:'after finalized-file count'}


def drain_code(at):
    return s90.assemble(f'''
        push {{r4,lr}};
        {s90.mark(25,start=True)}{s90.invoke(0x1026e27d)}{s90.mark(26)}
        {s90.mark(27)}{s90.invoke(0x102558a3)}{s90.mark(28)}
        {s90.constant('r0',0xc288fc28)}
        {s90.mark(29)}{s90.invoke(0x101c3cd1)}{s90.mark(30)}
        {s90.mark(31)}{s90.invoke(0x1026e07b)}{s90.mark(32)}
        {s90.constant('r1',0xc288ff38)}str r0,[r1,#0x14];pop {{r4,pc}};
    ''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S90 required')
    if src[DRAIN-b.BASE:DRAIN-b.BASE+10].hex()!='10b517f077f9fef788fc':
        raise ValueError('Drain entry instructions changed')
    for at,value in ((0x102570cc,0xc288fbd0),(0x102570d0,0xc288ff38)):
        if struct.unpack_from('<I',src,at-b.BASE)[0]!=value:raise ValueError('Drain literal changed')
    at=(b.BASE+len(src)-2+3)&~3
    app=bytes(at-b.BASE-(len(src)-2))+s90.dbg.pad4(drain_code(at))
    image,patch=b.apply_patch(src,[s90.s84.hook_bytes(src,DRAIN,10,at)],app,
                            expected_sha256=EXPECTED,base=b.BASE,capacity=len(src)-2+len(app))
    old=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    report=dict(old);report.update(patch)
    changed=[hex(b.BASE+i) for i in range(len(src)-2) if src[i]!=image[i]]
    report.update(step='S90-r1',base='S90 EG1630UX',source_path=str(SOURCE),source_sha256=EXPECTED,
                  sha256=b.sha(image),size=len(image),camera_verified=False,open_gate_verified=False,
                  changed_offsets=sorted(set(old['changed_offsets'])|set(changed)))
    report['finish_trace']=dict(old['finish_trace'],drain=hex(at),bytes=0x230,
                                stages={**old['finish_trace']['stages'],**{str(k):v for k,v in STAGES.items()}})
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
