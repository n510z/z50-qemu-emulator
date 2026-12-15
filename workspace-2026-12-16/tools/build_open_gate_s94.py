"""S94: open-gate 3:2 4K baked into EG: square pixels, coded 3280x2160, no pasp, no live parameters.

Camera 2026-11-04 (S93): ISP frame end bit 6 is lost when T2 +0x1a (0x20069e7c) != 4000, not when T1 output width
changes. T1 3446 + T2 4000 + buffers 4000 closed DSC_0012.MOV with every frame live; the picture ends at column 3295.

Base S70R (S57 + read-only USB debugger). Edits, all static:
  T1 type 8 record 0x1136d14c      replaced by the record of S82 (13/8 filter, output 3446, tail 13)
  tables 0x113690e8 / 0x11369160   4K record widths 1000 -> 861, 500 -> 430 (ran on camera as P+0x3c)
  S60 'full' edits                 movie-chain widths, strides, encoder, service, mode table = 3280 (205 macroblocks);
                                   picture columns 3295 -> left 3280, the unused band is not coded
  S57 pasp                         the five byte runs restored to S54, so no aspect box is written
Kept stock: T2 output width 4000, buffer descriptors, IMP rectangle, unit 0x2020, ISP row 5, central size table
0x1136b1b4 (JPEG thumbnails select on frame width 0xf00). Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_z50 as b
import build_open_gate_s59 as s59

SOURCE=b.ROOT/'output/usb-debug-s70r/EG1630UC.BIN'
EXPECTED='1c3f76fbbc65246ccae8aebc7fbdbeaa65b1385f985e51ede5394838c0fc70db'
S54=b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
S82=b.ROOT/'output/open-gate-s82/EG1630UO.BIN'
WIDTH=3280
T1,T1_LEN,T2=0x1136d14c,0x178,0x1136e0c8
TABLE_22,TABLE_24=0x113690e8,0x11369160
QUARTER=(861,430)
PASP_RUNS=((0x102c2708,1),(0x102c270a,2),(0x102ce52e,8),(0x102ce692,6))


def edit(src,address,new,name):
    return b.Edit(address-b.BASE,src[address-b.BASE:address-b.BASE+len(new)],bytes(new),name)


def quarter_edits(src,quarter=QUARTER):
    out=[]
    for table,stock,new in ((TABLE_22,1000,quarter[0]),(TABLE_24,500,quarter[1])):
        for row in range(5):
            at=table+4*row
            if struct.unpack_from('<H',src,at-b.BASE)[0]!=stock:raise ValueError(f'Unexpected table value {at:#x}')
            out.append(edit(src,at,struct.pack('<H',new),f'4K record buffer width {at:#x}'))
    return out


def build():
    src=SOURCE.read_bytes();s54=S54.read_bytes();s82=S82.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S70R required')
    if src[T2-b.BASE:T2-b.BASE+0x94]!=s54[T2-b.BASE:T2-b.BASE+0x94]:raise ValueError('T2 must stay S54')
    record=s82[T1-b.BASE:T1-b.BASE+T1_LEN]
    if record[0x170:0x177]!=bytes.fromhex('760de0150a080d'):raise ValueError('Unexpected S82 T1 record')
    s59.WIDTH=WIDTH
    edits=s59.edits_for(src,'full')
    edits.append(edit(src,T1,record,'T1 type 8 record: horizontal 13/8, output 3446'))
    edits+=quarter_edits(src)
    edits+=[edit(src,a,s54[a-b.BASE:a-b.BASE+n],f'restore S54 bytes at {a:#x} (pasp off)') for a,n in PASP_RUNS]
    image,report=b.apply_patch(src,edits,b'',expected_sha256=EXPECTED,base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    allowed={e.offset+i for e in edits for i in range(len(e.expected))}
    changed=[i for i in range(len(src)-2) if src[i]!=image[i]]
    if not set(changed)<=allowed:raise ValueError('Unexpected change')
    report.update(step='S94',base='S70R EG1630UC',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  width=WIDTH,height=2160,pasp=None,camera_verified=False,open_gate_verified=False,
                  changed_offsets=[hex(b.BASE+i) for i in changed],
                  edits=[dict(address=hex(e.offset+b.BASE),bytes=len(e.expected),note=e.name) for e in edits])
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
