# SPDX-License-Identifier: GPL-3.0-or-later
"""S38: S37 + 4K statistics/sensor-output rows 6/7 height 3174 -> 3728.

Hardware S37-diag (2026-10-31, reports/s37-diag-camera): the S37 hook fires;
RAW 0x20068508 = 0x00be0038, 0x2006850c = 5600x3728 while the TG runs mode 21.
Yet S37 4K movies keep the 1080p field of view (reports/s37-camera/fov.json),
so the window is cut after RAW capture.

The sensor-output table ROM 0x11d9c210 (scatter-copied to RAM 0xc188ebfc,
getter 0x101cedd8, index from 0x10174ebc) holds 11 records of 15 words
[W, H, flag, ..., grid]; records 6/7 are the 4K movie (index 7 for sub-index 6),
5600x3174. pipeline_consistency_lab reports the S34+ 4K conflict "packet full
size 5600x3728 != statistics 5600x3174". S38 sets H of records 6 and 7 to 3728
(2 x 2 bytes). Photo-LV records 0-5 and 1080p records 8-10 are unchanged.
Hypothesis under test: whether this size also feeds the ISP resizer input
(expect a vertically squeezed 4K picture showing more scene) or only 3A
statistics (expect no visible change). Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s37/EG1630T9.BIN'
SOURCE_SHA = '037afd4dbe73d099a898d8a6297a069cc60dcfdef259fe2d87eafcb6b1ebda52'
TABLE, RECORD = 0x11d9c210, 60
RECORDS = (6, 7)
OLD_H, NEW_H, WIDTH = 3174, 3728, 5600


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S37 decoded EG')
    edits = []
    for r in RECORDS:
        at = TABLE + r*RECORD
        w, h = struct.unpack_from('<2I', source, at-b.BASE)
        if (w, h) != (WIDTH, OLD_H):
            raise ValueError(f'Record {r} at {at:#x} is {w}x{h}, expected {WIDTH}x{OLD_H}')
        edits.append(b.Edit(at+4-b.BASE, OLD_H.to_bytes(2, 'little'), NEW_H.to_bytes(2, 'little'),
                            f'sensor-output record {r}: 4K height {OLD_H} -> {NEW_H}'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(2)}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S38', artifact_type='standalone decoded EG module', source='S37', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(2)],
                  change='0x11d9c210 records 6/7 (4K): H 3174 -> 3728',
                  inherited='S37 RAW hook, S35 setting block, S34 full size, S33 mode table',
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
