# SPDX-License-Identifier: GPL-3.0-or-later
"""S34: S33 + 4K capture full size 5600x3728 (readout types 4 and 8).

Hardware S33-diag (2026-10-31, reports/s33-diag-camera): with S33's table edit
the 4K sensor really runs mode 21 — TG window 0x2006123c = 0xe90 (3728 rows),
start 0x20061238 = 0x00be0038 (190) — while the RAW size 0x2006850c stays
5600x3174. S33 4K 23.98p/29.97p recorded live (420/420, 576/576 frames), so the
full-height readout keeps 4K frame timing; only the capture keeps 3174 rows.

The capture full size comes from 0x1017fc28 (readout type -> full size):
r6 = 0xe90 (3728) for types 0/0xc/0xe, then `movw r6,#0xc66` at 0x1017fc58
before the tbb for types 3..11. After that point r6 is stored only for type 4
(4K preview, via 0x1017fc46) and type 8 (4K record, 0x1017fc84); 1080p types
5/9 use r0 = 0x422 (1058). S34 changes that one instruction to `movw r6,#0xe90`
so 4K preview and record report 5600x3728, matching sensor mode 21. Offsets
(0x1017fc94) and image size 3976x2236 (0x1017fd1c) are unchanged.
Photo LV types and 1080p are untouched. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s33/EG1630T2.BIN'
SOURCE_SHA = 'b527ffac4864eb75c05e1057655d3cb3590ccb28bea3750a09c96cec60c6c0ac'
FULL_SIZE = 0x1017fc28
SITE = 0x1017fc58
OLD, NEW = bytes.fromhex('40f66646'), bytes.fromhex('40f69066')   # movw r6,#0xc66 -> movw r6,#0xe90


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S33 decoded EG')
    if source[SITE-b.BASE:SITE-b.BASE+4] != OLD or source[0x1017fc36-b.BASE:0x1017fc3a-b.BASE] != NEW:
        raise ValueError('Full-size function 0x1017fc28 is not the expected C2.60 code')
    # tbb for types 3..11 at 0x1017fc68: only indices 1 (type 4) and 5 (type 8) reach r6 stores.
    # Index 1 -> 0x1017fc74 (b 0x1017fc46: r3,r6), index 5 -> 0x1017fc84 (r3,r6), others do not store r6.
    tbb = source[0x1017fc68-b.BASE:0x1017fc68-b.BASE+9]
    if tbb != bytes.fromhex('070612050' '50e120512'):
        raise ValueError(f'Readout-type jump table changed: {tbb.hex()}')
    edits = [b.Edit(SITE-b.BASE, OLD, NEW, '0x1017fc28: 4K readout types 4/8 full size 5600x3174 -> 5600x3728')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = set(range(edits[0].offset, edits[0].offset+4))
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S34', artifact_type='standalone decoded EG module', source='S33', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), changed_offsets=[hex(SITE+i) for i in range(4)],
                  change='movw r6,#0xc66 -> #0xe90 at 0x1017fc58 (types 4 and 8 only)',
                  inherited='S33 sensor mode table columns 12/13 -> 20/21',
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
