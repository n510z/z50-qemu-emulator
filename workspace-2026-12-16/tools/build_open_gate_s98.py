"""S98: S70R with sensor window start 26: anamorphic open gate 3840x2160 with pasp 56:65, no right band, no line pattern.

Camera 2026-11-04 (S96, flat wall, reports/filter-sweep): the strongest fixed row ripple, period 28, is present only when T1
output is narrower than T2 (3446 against 4000), which is also what leaves the garbage band on the right. With T1 7/5 at 4000 it
is gone. S70R keeps T1 7/5, T2 13/8, the stock movie widths and pasp; this build changes only the window start byte of S50.
"""
import argparse
import binascii
import json
from pathlib import Path
import build_z50 as b
import build_open_gate_s97 as s97

SOURCE=b.ROOT/'output/usb-debug-s70r/EG1630UC.BIN'
EXPECTED='1c3f76fbbc65246ccae8aebc7fbdbeaa65b1385f985e51ede5394838c0fc70db'


def build():
    src=SOURCE.read_bytes();manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S70R required')
    at=s97.START_AT-b.BASE
    if src[at:at+2]!=bytes.fromhex('2023'):raise ValueError('Unexpected start instruction')
    edit=b.Edit(at,bytes.fromhex('2023'),bytes((s97.START,0x23)),'sensor window start 32 -> 26')
    image,report=b.apply_patch(src,[edit],b'',expected_sha256=EXPECTED,base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    if [i for i in range(len(src)-2) if src[i]!=image[i]]!=[at]:raise ValueError('Unexpected change')
    out=dict(manifest);out.update(report)
    out.update(step='S98',base='S70R EG1630UC',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
               sensor_window_start=s97.START,camera_verified=False,open_gate_verified=False,
               changed_offsets=sorted(set(manifest.get('changed_offsets',[]))|{hex(s97.START_AT)}))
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
