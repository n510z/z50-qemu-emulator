# SPDX-License-Identifier: GPL-3.0-or-later
"""S40: S38 + 4K ISP resizer input height 3174 -> 3728 (types 4 and 8).

Hardware S39-diag (2026-10-31, reports/s39-diag-camera): with RAW already
5600x3728, the resizer registers still say input 5600x3174 -> 4000x2268:
0x20069d00 = 3174<<16, 0x20069d04 = 5600<<16, 0x20069e70 = 4000<<16|5600,
0x20069e78 = 3174<<16, 0x20069e7c = 4000<<16, 0x20069ed4 = 2268.

Writers: 0x100c9254(msg) takes two ROM records per {readout type, area}:
0x10100efa -> T1 (0x178-byte records, table 0x1136e4dc), first 0x18 bytes
-> stub 0x100e3f36 -> 0x10115636 (0x20069d00..); 0x10100f24 -> T2 (0x94-byte
records, table 0x1136e564), +0x14 struct -> stub 0x100e3f44 -> 0x10115704
(0x20069e78 = pack(+0x14), 0x20069e7c = pack(+0x18)). Record heights:
T1 halfword 0 and T2 halfword 11 = 3174 for 4K types 4/8, 3728 for the
full-frame photo type 0, 1058 for 1080p type 9.

S40 sets those four halfwords to 3728; output stays 4000x2268, so a full-height
4K frame should appear vertically squeezed (x 0.85). Scale coefficients are not
stored in the tables (computed at run time). Photo types 0/3 and 1080p
untouched. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s38/EG1630TB.BIN'
SOURCE_SHA = 'bb590de7cc01b328903d3f6d45c4bc0a3cb6a2b64290e7269c5b3a61913af5d8'
SITES = {'T1 type 4 input height': 0x1136cce4, 'T1 type 8 input height': 0x1136d14c,
         'T2 type 4 resizer input height': 0x1136df0c + 11*2, 'T2 type 8 resizer input height': 0x1136e0c8 + 11*2}
OLD_H, NEW_H = 3174, 3728


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S38 decoded EG')
    # Cross-checks: photo type 0 records already use 3728, 1080p type 9 1058.
    for at, want in ((0x1136c414, 3728), (0x1136db94 + 22, 3728), (0x1136d2c4, 1058), (0x1136e15c + 22, 1058)):
        if struct.unpack_from('<H', source, at-b.BASE)[0] != want:
            raise ValueError(f'Reference record {at:#x} is not {want}')
    edits = []
    for label, at in SITES.items():
        if struct.unpack_from('<H', source, at-b.BASE)[0] != OLD_H:
            raise ValueError(f'{label} at {at:#x} is not {OLD_H}')
        edits.append(b.Edit(at-b.BASE, OLD_H.to_bytes(2, 'little'), NEW_H.to_bytes(2, 'little'), f'{label} {OLD_H} -> {NEW_H}'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(2)}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S40', artifact_type='standalone decoded EG module', source='S38', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(2)],
                  change='ISP resizer tables T1/T2 types 4/8 input height 3174 -> 3728',
                  inherited='S38 statistics height, S37 RAW hook, S35 setting block, S34 full size, S33 mode table',
                  camera_verified=False, open_gate_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
