# SPDX-License-Identifier: GPL-3.0-or-later
"""S41-diag: S39-diag + S40 resizer-table edits (did 3728 reach 0x20069d00/0x20069e78?).

Hardware S40 (2026-10-31, reports/s40-camera): DSC_0056 1080p 105/105,
DSC_0057 4K30 138/138, DSC_0058 4K24 126/126 live; 4K field of view == 1080p
(scale 1.00/1.00). S40 patched ROM tables T1 0x1136e4dc / T2 0x1136e564
(types 4/8 input height 3174 -> 3728). This log answers whether the resizer
registers now read 3728 (then the scale/crop is set elsewhere) or still 3174
(then the tables are not the live source: RAM copy or another table).
Same ranges, gate and warnings as S39-diag (possible hang after stop).
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_diag_s39 as s39
import build_open_gate_s40 as s40


def build(source):
    raw, report = s39.build(source)
    edits = []
    for label, at in s40.SITES.items():
        if struct.unpack_from('<H', raw, at-b.BASE)[0] != s40.OLD_H:
            raise ValueError(f'{label} at {at:#x} is not {s40.OLD_H}')
        edits.append(b.Edit(at-b.BASE, s40.OLD_H.to_bytes(2, 'little'), s40.NEW_H.to_bytes(2, 'little'), f'S40 {label}'))
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(2)}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S41-diag', sha256=b.sha(image), size=len(image), s39_diag_sha256=b.sha(raw),
                  changed_offsets=report['changed_offsets'] + [hex(e.offset+b.BASE+i) for e in edits for i in range(2)],
                  question='do resizer registers 0x20069d00/0x20069e78 read 3728 after the S40 table edit')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=s39.SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
