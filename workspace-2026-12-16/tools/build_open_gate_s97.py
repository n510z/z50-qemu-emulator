"""S97: S94 with sensor window start 26: the fixed 12-row line pattern is gone, one byte changed.

Camera 2026-11-04 (S96, reports/sensor-sweep): thin yellow/purple lines repeat every 12 sensor rows and stay on the same
sensor rows for every window. Lines per frame by start: 22..42 step 4: 26 1-2, 38 0-1, 30 ~630, 34 ~600; earlier 28 720,
32 540, 36 640, 40 690, 48 660, 96 670, 308 650. Clean starts are 2 mod 12, predicted from stock (start 308, RAW y 186,
TG 0x2006127c 7) and mode 21 (RAW y 190, TG 285): start + y + TG must stay 9 mod 12.

The S50 rewrite loads the start with movs r3,#32 at 0x11e139ce, in the appended sensor hook kept by S70R and S94.
"""
import argparse
import binascii
import json
from pathlib import Path
import build_z50 as b

SOURCE=b.ROOT/'output/open-gate-s94/EG1630V2.BIN'
START_AT=0x11e139ce
START=26


def build():
    src=SOURCE.read_bytes();manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    if b.sha(src)!=manifest['sha256'] or binascii.crc_hqx(src,0):raise ValueError('Exact S94 required')
    if src[START_AT-b.BASE:START_AT-b.BASE+2]!=bytes.fromhex('2023'):raise ValueError('Unexpected start instruction')
    edit=b.Edit(START_AT-b.BASE,bytes.fromhex('2023'),bytes((START,0x23)),'sensor window start 32 -> 26')
    image,report=b.apply_patch(src,[edit],b'',expected_sha256=manifest['sha256'],base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    changed=[i for i in range(len(src)-2) if src[i]!=image[i]]
    if changed!=[START_AT-b.BASE]:raise ValueError('Unexpected change')
    out=dict(manifest);out.update(report)
    out.update(step='S97',base='S94 EG1630V2',source_path=str(SOURCE),source_sha256=manifest['sha256'],sha256=b.sha(image),size=len(image),
               sensor_window_start=START,camera_verified=False,open_gate_verified=False,
               changed_offsets=sorted(set(manifest['changed_offsets'])|{hex(START_AT)}))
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
