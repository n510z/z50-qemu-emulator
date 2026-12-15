# SPDX-License-Identifier: GPL-3.0-or-later
"""S51: S50 + computed vertical 8/5 polyphase configuration (97 % of sensor height).

Hardware S50 (2026-11-01, reports/s50-camera): clean open-gate 4K with the Z6
3/2 filter; the resizer uses 2268 * 3/2 = 3402 of 3728 rows (~91 %).
tools/resizer_filter_model.py reproduces the phase count and tap layout of
EVERY Nikon T2 record (Z50/Z30/Z6/Z7: 4/1, 4/3, 7/5, 3/2, 2/1, 13/6):
P = den/gcd(den, 2) phases per block, block 1 = even output rows, block 2 =
odd; taps = input rows within the triangle kernel of half-width num/den;
coefficients /128 (Nikon's kernel differs by up to 3/128 for simple steps).
S51 writes into Z50 T2 type 8 (0x1136e0c8): setup 01 05 00 02 (5 phases, as
Nikon 7/5), both tap lists (+0x1c/+0x24, +0x44/+0x4c), coefficients
(+0x2c 16 bytes, +0x54 24 bytes), a = 17 and b = 492 (Nikon 7/5 values for the
same 4000 width), step 8/5. 2268 * 8/5 = 3629 of 3728 rows (97 %); vertical
squeeze vs horizontal 7/5 = 7/8. Unknown: exact meaning of a/b. Unverified.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import resizer_filter_model as model

SOURCE = b.ROOT/'output/open-gate-s50/EG1630TN.BIN'
SOURCE_SHA = '812a440a4d707627b4a46feb4e894fc56d8ad391eb7db41c1c1692d810128b01'
REC = 0x1136e0c8
NUM, DEN, C0, A, B = 8, 5, 0.3854, 17, 492


def record_bytes(old):
    P, (b1, b2) = model.design(NUM, DEN, C0)
    r = bytearray(old)
    taps1, taps2 = [len(p) for p in b1], [len(p) for p in b2]
    coef1, coef2 = [c for p in b1 for c in p], [c for p in b2 for c in p]
    if len(coef1) > 16 or len(coef2) > 24 or P > 8:
        raise ValueError('Filter does not fit the record')
    r[0x04:0x08] = bytes([1, P, 0, 2])
    for at, taps in ((0x1c, taps1), (0x24, taps1), (0x44, taps2), (0x4c, taps2)):
        r[at:at+8] = bytes(taps).ljust(8, b'\0')
    r[0x2c:0x3c] = bytes(coef1).ljust(16, b'\0')
    r[0x54:0x6c] = bytes(coef2).ljust(24, b'\0')
    r[0x78] = A
    r[0x7a:0x7c] = NUM.to_bytes(2, 'little')
    r[0x7c:0x7e] = B.to_bytes(2, 'little')
    r[0x7e:0x80] = DEN.to_bytes(2, 'little')
    return bytes(r), dict(phases=P, taps1=taps1, taps2=taps2, block1=b1, block2=b2)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S50 decoded EG')
    old = source[REC-b.BASE:REC-b.BASE+0x94]
    if old[0x78:0x80].hex() != '0f00030018010200':
        raise ValueError('T2 type 8 is not the S45/S50 3/2 configuration')
    new, design = record_bytes(old)
    edits = [b.Edit(REC-b.BASE+i, old[i:i+1], new[i:i+1], f'T2 type 8 +{i:#x}') for i in range(0x94) if old[i] != new[i]]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset for e in edits}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S51', artifact_type='standalone decoded EG module', source='S50', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), changed_offsets=[hex(e.offset+b.BASE) for e in edits],
                  change=f'T2 type 8 vertical {NUM}/{DEN} computed polyphase filter (c0 {C0}), a {A}, b {B}',
                  design=design, rows_consumed=2268*NUM//DEN, desqueeze_vertical=8/7,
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
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image), 'design': report['design']}))


if __name__ == '__main__':
    main()
