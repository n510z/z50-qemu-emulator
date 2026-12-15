# SPDX-License-Identifier: GPL-3.0-or-later
"""S44: S40 + 4K record vertical resize step 7/5 -> 3/2 with Nikon's Z6 filter field.

Hardware S42/S43-diag (2026-10-31): step 8/5 with the 7/5 filter fields stalls
the resizer after 10 lines (pink screen). Filter fields of the T2 record
(+0x14 struct: a = byte +0x64, b = +0x68) are precomputed per mode. Records in
Z50/Z30/Z7 have no 8/5. Official Z6 C3.80 (same EXPEED 6, tools/extract_z6.py,
record 0x1152e100) has the 4K FX step 3/2: 3412 -> 2274 rows, out width 4042,
a = 15, b = 280. Across Z50/Z6/Z7, a follows the step and b changes with the
output width (Z6 4/1: b 435/2451/2515/2547 for widths 1516/1016/996/988).

S44 sets T2 type 8: num 7 -> 3, den 5 -> 2, a 17 -> 15 (Z6), keeps b = 492
(Z50's value for width 4000). Resizer consumes 2268 * 3/2 = 3402 of 3728 rows
(91 %), vertical desqueeze x15/14. Preview untouched. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s40/EG1630TD.BIN'
SOURCE_SHA = 'cc7833b205a81122aa8d9f5f1f006f03c43d4af6eb4682aa897918a6a97d660c'
S = 0x1136e0c8 + 0x14            # T2 type 8 struct base
FIELDS = {'a (+0x64, byte)': (S + 0x64, 1, 17, 15), 'num (+0x66)': (S + 0x66, 2, 7, 3),
          'den (+0x6a, 15 bit)': (S + 0x6a, 2, 5, 2)}


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S40 decoded EG')
    if struct.unpack_from('<H', source, S + 0x68 - b.BASE)[0] != 492 or struct.unpack_from('<H', source, S + 0x58 - b.BASE)[0] != 2268:
        raise ValueError('T2 type 8 record is not the expected layout')
    edits = []
    for label, (at, n, old, new) in FIELDS.items():
        if int.from_bytes(source[at-b.BASE:at-b.BASE+n], 'little') != old:
            raise ValueError(f'{label} at {at:#x} is not {old}')
        edits.append(b.Edit(at-b.BASE, old.to_bytes(n, 'little'), new.to_bytes(n, 'little'), f'T2 type 8 {label} {old} -> {new}'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S44', artifact_type='standalone decoded EG module', source='S40', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(len(e.expected))],
                  change='4K record vertical step 7/5 -> 3/2, filter a 17 -> 15 (Z6 C3.80 4K FX record), b kept 492',
                  rows_consumed=3402, desqueeze_vertical=15/14, camera_verified=False, open_gate_verified=False)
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
