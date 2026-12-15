"""S104: S103 with the real 3:2 coded frame of S94: 3280x2160 square pixels, no pasp.

Edits as in S94: T1 type 8 record of S82 (13/8, output 3446, tail 13), tables 0x113690e8/0x11369160 1000 -> 861 and 500 -> 430,
S60 movie-chain widths 3280, pasp runs back at S54. Known cost from S97 on a flat wall: T1 narrower than T2 leaves the garbage
band and the fixed row ripple of period 28; in-camera playback of 4K is broken by the S60 widths. Debug hooks of S103 stay.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s94 as s94
import build_open_gate_s103 as s103

b=s94.b
s59=s94.s59
SOURCE=b.ROOT/'output/open-gate-s103/EG1630VB.BIN'


def build():
    src=SOURCE.read_bytes();manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    if b.sha(src)!=manifest['sha256'] or binascii.crc_hqx(src,0):raise ValueError('Exact S103 required')
    s54=s94.S54.read_bytes();s82=s94.S82.read_bytes()
    record=s82[s94.T1-b.BASE:s94.T1-b.BASE+s94.T1_LEN]
    if record[0x170:0x177]!=bytes.fromhex('760de0150a080d'):raise ValueError('Unexpected S82 T1 record')
    s59.WIDTH=s94.WIDTH
    edits=s59.edits_for(src,'full')
    edits.append(s94.edit(src,s94.T1,record,'T1 type 8 record: horizontal 13/8, output 3446'))
    edits+=s94.quarter_edits(src)
    edits+=[s94.edit(src,a,s54[a-b.BASE:a-b.BASE+n],f'restore S54 bytes at {a:#x} (pasp off)') for a,n in s94.PASP_RUNS]
    image,patch=b.apply_patch(src,edits,b'',expected_sha256=manifest['sha256'],base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    allowed={e.offset+i for e in edits for i in range(len(e.expected))}
    changed=[i for i in range(len(src)-2) if src[i]!=image[i]]
    if not set(changed)<=allowed:raise ValueError('Unexpected change')
    report=dict(manifest);report.update(patch)
    report.update(step='S104',base='S103 EG1630VB',source_path=str(SOURCE),source_sha256=manifest['sha256'],sha256=b.sha(image),size=len(image),
                  width=s94.WIDTH,height=2160,pasp=None,camera_verified=False,open_gate_verified=False,
                  changed_offsets=sorted(set(manifest['changed_offsets'])|{hex(b.BASE+i) for i in changed}))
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
