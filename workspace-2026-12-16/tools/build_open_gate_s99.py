"""S99: reference build, not open gate: S96 with the full-height chain back at stock bytes, USB debugger and FEE2 scan kept.

Gives stock 4K (mode 13, window 308/3174, T2 7/5) on the same flat wall plus a full register scan, to compare with the
full-height chain. Reverted to S13: RAW hook, sensor block tbb, capture size movw, T1/T2 input heights, T2 filter record, mode
table columns, statistics table. The S50 window rewrite stays in place but writes the stock 308/3174 values.
"""
import argparse
import binascii
import json
from pathlib import Path
import build_z50 as b

SOURCE=b.ROOT/'output/open-gate-s96/EG1630V4.BIN'
EXPECTED='77f613c78ad6868a4add633f4d8709d945729e4571ce663797d35a8ff9b47df5'
S13=b.ROOT/'output/install-safe/EG1630SD.BIN'
REVERT=((0x101159d8,8),(0x1011b6c5,1),(0x1017fc5a,2),(0x1136cce4,2),(0x1136d14c,2),(0x1136df22,2),(0x1136e0cd,1),(0x1136e0de,2),
        (0x1136e0e4,1),(0x1136e0e8,1),(0x1136e0ec,1),(0x1136e0f0,1),(0x1136e0f4,14),(0x1136e10d,4),(0x1136e115,4),(0x1136e11c,14),
        (0x1136e142,1),(0x1136e146,1),(0x119a9f3a,2),(0x119a9f52,2),(0x119a9f6a,2),(0x11d9c37c,2),(0x11d9c3b8,2))
WINDOW=((0x11e139ce,0x20,308&255),(0x11e139d2,0,308>>8),(0x11e139d6,0x90,3174&255),(0x11e139da,0xe,3174>>8))


def build():
    src=SOURCE.read_bytes();s13=S13.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S96 required')
    edits=[b.Edit(a-b.BASE,src[a-b.BASE:a-b.BASE+n],s13[a-b.BASE:a-b.BASE+n],f'stock bytes at {a:#x}') for a,n in REVERT]
    for a,old,new in WINDOW:
        if src[a-b.BASE:a-b.BASE+2]!=bytes((old,0x23)):raise ValueError(f'Unexpected window constant {a:#x}')
        edits.append(b.Edit(a-b.BASE,bytes((old,0x23)),bytes((new,0x23)),f'S50 rewrite keeps stock window {a:#x}'))
    image,report=b.apply_patch(src,edits,b'',expected_sha256=EXPECTED,base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(len(src)-2) if src[i]!=image[i]]
    out=dict(manifest);out.update(report)
    out.update(step='S99',base='S96 EG1630V4',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),camera_verified=False,
               open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)))
    return image,out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()) or out.exists() or out.with_suffix('.json').exists():p.error('New workspace output required')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(file=str(out),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':main()
