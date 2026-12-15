# SPDX-License-Identifier: GPL-3.0-or-later
"""S55: 100 % visible height — computed 5/3 filter + crop start row 0, sizes unchanged.

Hardware S54 (2026-11-01, reports/s54-camera): computed 13/8 filter (4 phases)
works (4K24 87/87, 4K30 81/81, clean, vertical ~0.87). 7 phases (S53) fail.
Visible rows = crop height 2236 x step; 13/8 shows 3633 rows (~98 % of the
3712-row photo height). 5/3 shows 2236 x 5/3 = 3727 rows = the whole 3728-row
window if the crop starts at output row 0 instead of 16. Unlike S52 the resizer
output height (2268) and the crop height (2236) stay unchanged: only the ISP
stage row 5 crop offset y/2 (8 -> 0, 0x11e07e70) and the T2 type 8 filter
(5/3, 3 phases like Nikon 4/3 and 13/6, setup 01 03 00 02, a 17, b 492) change.
Risk: output rows 2236..2267 (cropped away) need input rows beyond 3728; if the
resizer waits for them the 4K record stalls. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_open_gate_s53 as s53

SOURCE = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
SOURCE_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'
ROW5 = 0x11e07e64


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S54 decoded EG')
    if struct.unpack_from('<8I', source, ROW5-b.BASE) != (4000, 2268, 6, 8, 3976, 2236, 3976, 2236):
        raise ValueError('ISP stage row 5 is not the stock 4K row')
    s53.NUM, s53.DEN = 5, 3
    rec = s53.REC
    old = source[rec-b.BASE:rec-b.BASE+0x94]
    new, design = s53.record_bytes(old)
    edits = [b.Edit(rec-b.BASE+i, old[i:i+1], new[i:i+1], f'T2 type 8 +{i:#x}') for i in range(0x94) if old[i] != new[i]]
    edits.append(b.Edit(ROW5+12-b.BASE, (8).to_bytes(4, 'little'), (0).to_bytes(4, 'little'), 'ISP row 5 crop offset y/2 8 -> 0'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S55', artifact_type='standalone decoded EG module', source='S54', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(i+b.BASE) for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y],
                  change='T2 type 8 vertical 5/3 computed filter (3 phases) + ISP crop offset y 0; output 2268 and crop 2236 unchanged',
                  design=design, visible_rows=2236*5//3, desqueeze_width_factor=0.84,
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
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'design': report['design']}))


if __name__ == '__main__':
    main()
