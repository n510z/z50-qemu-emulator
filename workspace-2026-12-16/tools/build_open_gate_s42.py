# SPDX-License-Identifier: GPL-3.0-or-later
"""S42: S40 + 4K record vertical resize step 7/5 -> 8/5 (T2 type 8).

Hardware S41-diag (2026-10-31, reports/s41-diag-camera): the resizer input is
3728 (0x20069d00/0x20069e78) after S40, yet the 4K picture neither shrank nor
shifted. The vertical step is separate from the sizes: 0x10115704 writes from
the T2 record (+0x14 struct) 0x20069ed4 = out height (+0x58), 0x20069ee8 =
h[+0x66] | b[+0x64] << 16 and 0x20069eec = h[+0x68] << 16 | h[+0x6a] << 1 |
b[+0x6c]. Per type: photo 0 = 4/1 (3728 -> 932), 4K preview 4 = 4/1
(3174 -> 794), 1080p 9 = 1/1 (1058), 4K record 8 = 7/5 (3174 -> 2268); camera
registers match (0x00110007, 0x01ec000b). So the resizer consumed only
2268 * 7/5 = 3175 rows of the 3728-row RAW.

S42 sets the type-8 numerator (+0x66, T2 0x1136e142) 7 -> 8: 2268 * 8/5 =
3629 rows (97 % of the sensor height), denominator and filter fields (+0x64 17,
+0x68 492) unchanged. Expected: 4K record vertically squeezed by 8/7 with more
scene top/bottom if the sensor delivers real rows, or a garbage band at the
bottom if rows 3175..3727 are empty. Preview (type 4) untouched.
Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s40/EG1630TD.BIN'
SOURCE_SHA = 'cc7833b205a81122aa8d9f5f1f006f03c43d4af6eb4682aa897918a6a97d660c'
T2_TYPE8 = 0x1136e0c8
NUM, DEN = T2_TYPE8 + 0x14 + 0x66, T2_TYPE8 + 0x14 + 0x6a
OLD_NUM, NEW_NUM = 7, 8


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S40 decoded EG')
    h = lambda a: struct.unpack_from('<H', source, a-b.BASE)[0]  # noqa: E731
    if (h(NUM), h(DEN), h(T2_TYPE8 + 0x14 + 0x58), h(T2_TYPE8 + 22)) != (OLD_NUM, 5, 2268, 3728):
        raise ValueError('T2 type 8 record is not the expected S40 layout')
    edits = [b.Edit(NUM-b.BASE, OLD_NUM.to_bytes(2, 'little'), NEW_NUM.to_bytes(2, 'little'),
                    'T2 type 8 vertical resize numerator 7 -> 8 (step 8/5)')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {edits[0].offset, edits[0].offset+1}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S42', artifact_type='standalone decoded EG module', source='S40', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(NUM+i) for i in range(2)],
                  change='4K record vertical resize 7/5 -> 8/5 (consumes 3629 of 3728 rows)',
                  desqueeze_vertical=8/7, camera_verified=False, open_gate_verified=False)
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
