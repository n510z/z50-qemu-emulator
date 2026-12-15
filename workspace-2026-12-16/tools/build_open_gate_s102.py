"""S102: S98 with three early chain edits back at stock: S34 capture height, S35 sensor block, S38 statistics height.

Camera 2026-11-04: the residue on S98 is a row gain error of about 0.4 % of level, full width, same phase, period 12 sensor
rows (7.14 output rows) and the same rows through a fixed 7/5 path (8.27). Refuted: window start, T2 filter, RAW block
0x20068500, 0x2006b370 group, sensor block contents. These three edits showed no visible effect when added and may not be
needed now that mode 21, the window and the resizer do the work. Mode table, RAW hook and T1/T2 input heights stay.
"""
import argparse
import binascii
import json
from pathlib import Path
import build_z50 as b

SOURCE=b.ROOT/'output/open-gate-s98/EG1630V6.BIN'
EXPECTED='6a03bc2662ca8e30c468803ab4ab12cb46c644f60f45ad0ee0427737ff4103cb'
S13=b.ROOT/'output/install-safe/EG1630SD.BIN'
REVERT=((0x1011b6c5,1,'S35 sensor block tbb'),(0x1017fc5a,2,'S34 capture height movw'),(0x11d9c37c,2,'S38 statistics height'),(0x11d9c3b8,2,'S38 statistics height'))


def build():
    src=SOURCE.read_bytes();s13=S13.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S98 required')
    edits=[b.Edit(a-b.BASE,src[a-b.BASE:a-b.BASE+n],s13[a-b.BASE:a-b.BASE+n],name) for a,n,name in REVERT]
    if any(e.expected==e.replacement for e in edits):raise ValueError('Nothing to revert')
    image,report=b.apply_patch(src,edits,b'',expected_sha256=EXPECTED,base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(len(src)-2) if src[i]!=image[i]]
    out=dict(manifest);out.update(report)
    out.update(step='S102',base='S98 EG1630V6',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),camera_verified=False,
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
