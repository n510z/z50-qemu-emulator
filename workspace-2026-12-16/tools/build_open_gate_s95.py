"""S95: S94 with step 8/5 on both axes and encoder width 3328 (26*128).

S94 (3280x2160, 13/8) records and plays on PC, but in-camera playback is ghosted and green (user 2026-11-04). Hypothesis,
not proven: the playback decoder aligns the line step to 128, and 3280 is not a multiple. 3328 needs picture columns
>= 3328; 13/8 gives 3295. Step 8/5 gives T1 output 3500 = 5600*5/8 exactly, predicted picture 3347 columns.
T2 is the camera-tested S51 record (8/5, output width 4000, a 17, b 492). T1 takes the same filter through
build_open_gate_s62.record_bytes; tail byte S = 2*step*P = 16. Height falls to about 3578 of 3728 sensor rows.
Also a bright-scene test of the thin horizontal lines, which S51 never had. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s62 as s62
import build_open_gate_s94 as s94

b=s94.b
s59=s94.s59
S51=b.ROOT/'output/open-gate-s51/EG1630TO.BIN'
WIDTH=3328
OUT_W=3500
QUARTER=(875,437)


def build():
    src=s94.SOURCE.read_bytes();s54=s94.S54.read_bytes();s51=S51.read_bytes()
    if b.sha(src)!=s94.EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S70R required')
    t1_old=src[s94.T1-b.BASE:s94.T1-b.BASE+s94.T1_LEN]
    t2_old=src[s94.T2-b.BASE:s94.T2-b.BASE+0x94]
    t2_new=s51[s94.T2-b.BASE:s94.T2-b.BASE+0x94]
    if t2_new[4:8]!=bytes([1,5,0,2]) or struct.unpack_from('<H',t2_new,0x1a)[0]!=4000:raise ValueError('Unexpected S51 T2')
    s62.OUT_W=OUT_W
    record,design=s62.record_bytes(t1_old,t2_new)
    record=bytearray(record);record[0x176]=16
    if struct.unpack_from('<2H3B',record,0x170)!=(OUT_W,5600,10,8,16):raise ValueError('Unexpected T1 tail')
    s59.WIDTH=WIDTH
    edits=s59.edits_for(src,'full')
    edits.append(s94.edit(src,s94.T1,record,'T1 type 8 record: horizontal 8/5, output 3500'))
    edits.append(s94.edit(src,s94.T2,t2_new,'T2 type 8 record: vertical 8/5 from S51, width 4000'))
    edits+=s94.quarter_edits(src,QUARTER)
    edits+=[s94.edit(src,a,s54[a-b.BASE:a-b.BASE+n],f'restore S54 bytes at {a:#x} (pasp off)') for a,n in s94.PASP_RUNS]
    image,report=b.apply_patch(src,edits,b'',expected_sha256=s94.EXPECTED,base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    allowed={e.offset+i for e in edits for i in range(len(e.expected))}
    changed=[i for i in range(len(src)-2) if src[i]!=image[i]]
    if not set(changed)<=allowed:raise ValueError('Unexpected change')
    report.update(step='S95',base='S70R EG1630UC',source_path=str(s94.SOURCE),source_sha256=s94.EXPECTED,sha256=b.sha(image),size=len(image),
                  width=WIDTH,height=2160,pasp=None,camera_verified=False,open_gate_verified=False,design=design,
                  changed_offsets=[hex(b.BASE+i) for i in changed])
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
