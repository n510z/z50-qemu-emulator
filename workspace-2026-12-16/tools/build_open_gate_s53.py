# SPDX-License-Identifier: GPL-3.0-or-later
"""S53: S51 + computed 23/14 vertical filter — full sensor height, stock geometry.

Hardware S52 (2026-11-01): only 1080p recorded; 4K start crashed with garbage.
S52 changed two things at once (5/3 filter AND resizer output 2268 -> 2236 with
crop offset 0); other consumers still expect 2268 rows (the NikonFirmwarePatch
Z8 lesson: every height must agree). S53 keeps the stock 4000x2268 output and
crop and changes only the T2 type 8 filter, like the camera-proven S51.

The resizer writer 0x10115704 copies 6 words (24 bytes) of coefficients per
block (loop r5 = 0..0x18 at 0x101157e4 from struct+0x18 = record+0x2c and
struct+0x40 = record+0x54), so 7 phases with 23 coefficients fit. Step 23/14:
2268 * 23/14 = 3726 of 3728 rows (100 %). setup 01 07 00 02, a 17, b 492 (S51).
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import resizer_filter_model as model

SOURCE = b.ROOT/'output/open-gate-s51/EG1630TO.BIN'
SOURCE_SHA = 'c9da9a74a19531ffff35fa491cba0c33d09b95f4e5521732c9979c420da8d0e8'
REC = 0x1136e0c8
NUM, DEN, C0, A, B, Q = 23, 14, 0.3854, 17, 492, 2


def record_bytes(old):
    P, (b1, b2) = model.design(NUM, DEN, C0)
    taps1, taps2 = [len(p) for p in b1], [len(p) for p in b2]
    coef1, coef2 = [c for p in b1 for c in p], [c for p in b2 for c in p]
    if P > 8 or len(coef1) > 24 or len(coef2) > 24:
        raise ValueError('Filter does not fit the record')
    r = bytearray(old)
    r[0x04:0x08] = bytes([1, P, 0, Q])
    for at, taps in ((0x1c, taps1), (0x24, taps1), (0x44, taps2), (0x4c, taps2)):
        r[at:at+8] = bytes(taps).ljust(8, b'\0')
    r[0x2c:0x44] = bytes(coef1).ljust(24, b'\0')
    r[0x54:0x6c] = bytes(coef2).ljust(24, b'\0')
    r[0x78] = A
    r[0x7a:0x7c] = NUM.to_bytes(2, 'little')
    r[0x7c:0x7e] = B.to_bytes(2, 'little')
    r[0x7e:0x80] = DEN.to_bytes(2, 'little')
    return bytes(r), dict(phases=P, taps1=taps1, taps2=taps2, block1=b1, block2=b2)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S51 decoded EG')
    old = source[REC-b.BASE:REC-b.BASE+0x94]
    if old[0x7a] != 8 or old[0x7e] != 5 or old[0x6c:0x6e] != (2268).to_bytes(2, 'little'):
        raise ValueError('T2 type 8 is not the S51 8/5 record with output 2268')
    new, design = record_bytes(old)
    edits = [b.Edit(REC-b.BASE+i, old[i:i+1], new[i:i+1], f'T2 type 8 +{i:#x}') for i in range(0x94) if old[i] != new[i]]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset for e in edits}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S53', artifact_type='standalone decoded EG module', source='S51', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), changed_offsets=[hex(e.offset+b.BASE) for e in edits],
                  change=f'T2 type 8 vertical {NUM}/{DEN} computed filter, output 2268 and crop unchanged',
                  design=design, rows_consumed=2268*NUM//DEN, desqueeze_width_factor=round(1.4/(NUM/DEN), 4),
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
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image),
                      'rows': report['rows_consumed'], 'desqueeze': report['desqueeze_width_factor']}))


if __name__ == '__main__':
    main()
