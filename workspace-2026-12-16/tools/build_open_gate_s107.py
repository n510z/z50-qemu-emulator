"""S107 / S108: S106 with the open-gate preview baked: T2 type 4 becomes step 9/2 with a flat 9-tap kernel.

Camera 2026-11-05 (S106, USB): 794*4.5 = 3573 of 3728 rows, frames live, scale 0.97 and no shift against the record frame, no line
pattern; triangular 9/2 kernels show lines, 6 and 12 taps read as stalled. S107 records 3840x2160 with pasp. S108 adds the S94
frame edits (T1 13/8 3446, quarter 861/430, widths 3280, pasp off): real 3:2 without USB, with the known cost of S104.
The USB overrides of S106 stay. Stability of a manual 1080p <-> 4K change on the LCD is the open camera test.
"""
import argparse
import binascii
import json
from pathlib import Path
import build_open_gate_s94 as s94
import build_open_gate_s106 as s106

b=s106.b
SOURCE=b.ROOT/'output/open-gate-s106/EG1630VE.BIN'
EXPECTED='fbddf660f8886c71d60cd1a4f2899b4a101f7dddca839c884573c5c57ae5e67f'
KERNEL=[14,14,14,15,14,15,14,14,14]
REC=s106.T2_PREVIEW
REC_LEN=0x94


def preview(old):
    r=bytearray(s106.preview_record(old,9,2,.25));n=len(KERNEL)
    for at in (0x1c,0x24,0x44,0x4c):r[at:at+8]=bytes([n]).ljust(8,b'\0')
    r[0x2c:0x3c]=bytes(KERNEL).ljust(16,b'\0');r[0x54:0x6c]=bytes(KERNEL).ljust(24,b'\0')
    return bytes(r)


def build(real=False):
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S106 required')
    old=src[REC-b.BASE:REC-b.BASE+REC_LEN]
    edits=[b.Edit(REC-b.BASE,old,preview(old),'T2 type 4: preview 9/2 flat 9 taps')]
    if real:
        s54=s94.S54.read_bytes();s82=s94.S82.read_bytes();record=s82[s94.T1-b.BASE:s94.T1-b.BASE+s94.T1_LEN]
        if record[0x170:0x177]!=bytes.fromhex('760de0150a080d'):raise ValueError('Unexpected S82 T1 record')
        edits.append(s94.edit(src,s94.T1,record,'T1 type 8 record: horizontal 13/8, output 3446'))
        edits+=s94.quarter_edits(src)
        edits+=stub_defaults(src)
        for i in s94.s59.ROWS_4K:
            at=s94.s59.TABLE+i*s94.s59.ROW
            edits.append(s94.edit(src,at,(s94.WIDTH).to_bytes(2,'little'),f'mode row {i} width'))
        edits+=[s94.edit(src,a,s54[a-b.BASE:a-b.BASE+n],f'restore S54 bytes at {a:#x} (pasp off)') for a,n in s94.PASP_RUNS]
    image,patch=b.apply_patch(src,edits,b'',expected_sha256=EXPECTED,base=b.BASE,capacity=len(src)-2)
    if len(image)!=len(src) or binascii.crc_hqx(image,0):raise ValueError('Size or CRC')
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    changed=[hex(b.BASE+i) for i in range(len(src)-2) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S108' if real else 'S107',base='S106 EG1630VE',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),camera_verified=False,open_gate_verified=False,
                  changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)))
    return image,report


def stub_defaults(src):
    """The seven width stubs of S105 load movw r0,#3840 when no USB width is set: S108 makes that 3280."""
    stubs=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))['size_stubs'][:7];out=[]
    for stub in stubs:
        o=int(stub,16)-b.BASE
        at=src.index(bytes.fromhex('40f60070'),o,o+0x40)+b.BASE
        out.append(s94.edit(src,at,s94.s59.movw('r0',s94.WIDTH,at),f'default width stub {at:#x}'))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--real',action='store_true');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()) or out.exists() or out.with_suffix('.json').exists():p.error('New workspace output required')
    image,report=build(a.real);out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(file=str(out),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':main()
