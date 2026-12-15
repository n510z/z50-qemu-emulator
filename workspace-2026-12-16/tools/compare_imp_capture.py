"""Compare hashed historical running IMP registers with an S78 release snapshot.

The two captures are different phases and cadences; differences are candidates,
not root-cause attribution or evidence of register semantics.
"""
import hashlib
import json
from pathlib import Path
import struct

ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/'reports/usb-captures/s70r-4k30-record-full'
FAILED=ROOT/'reports/usb-captures/20261103-133952-v11-s78-b738'


def checked(folder,stage,name):
    report=json.loads((folder/'report.json').read_text(encoding='utf8'))
    snap=next(s for s in report['snapshots'] if s['stage']==stage)
    meta=snap['blocks'][name]
    data=(folder/f'{stage}-{name}.bin').read_bytes()
    if len(data)!=meta['length'] or hashlib.sha256(data).hexdigest()!=meta['sha256']:
        raise ValueError('Capture integrity mismatch')
    return data


def main():
    snap=checked(FAILED,'irq-before-stop','release_snapshot')
    units=[]
    for unit in (0,1):
        ref=checked(REFERENCE,'rec0-2s',f'imp{unit}')
        off=0x1a0+unit*0x400;failed=snap[off:off+0x400]
        differences=[]
        for i in range(0,0x400,4):
            a=struct.unpack_from('<I',ref,i)[0];b=struct.unpack_from('<I',failed,i)[0]
            if a!=b:differences.append(dict(offset=hex(i),reference=hex(a),failed=hex(b)))
        units.append(dict(unit=unit,differences=differences,
                          status_mask_reference=hex(struct.unpack_from('<I',ref,0x20)[0]),
                          status_mask_failed=hex(struct.unpack_from('<I',failed,0x20)[0])))
    report=dict(reference=str(REFERENCE),failed=str(FAILED),units=units,
                scope='Historical 4K30 running vs S78 4K24 release; not time-matched',
                reference_rom_identity_verified=False,root_cause='unknown')
    (ROOT/'reports/v11-imp-register-comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report))


if __name__=='__main__':main()
