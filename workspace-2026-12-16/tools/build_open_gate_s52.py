# SPDX-License-Identifier: GPL-3.0-or-later
"""S52: full sensor height — computed 5/3 filter, resizer output 2236, crop offset 0.

Hardware S51 (2026-11-01, reports/s51-camera): computed 8/5 filter works on
camera (clean 4K, vertical scale 0.86 ~ 7/8, more scene) -> the polyphase model
(tools/resizer_filter_model.py) is valid for a non-Nikon step.
100 %: step 5/3 with the stock output height 2268 would need 3780 rows (> 3728).
The crop that feeds the encoder takes only 3976x2236 at (12, 16) of the 4000x2268
resizer output (ISP stage table ROM 0x11e07dc4 row 5 at 0x11e07e64). S52 makes
the resizer output exactly 2236 rows (T2 +0x6c) and the crop start row 0
(row 5: input height 2236, offset y/2 = 0), so 2236 * 5/3 = 3727 of 3728 rows.
Filter: 3 phases per block (setup 01 03 00 02), taps/coefficients from the
model (c0 0.3854), a 17, b 492 (S51 values that worked). Desqueeze: width x0.84
(horizontal 7/5 vs vertical 5/3). Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_open_gate_s51 as s51

SOURCE = b.ROOT/'output/open-gate-s51/EG1630TO.BIN'
SOURCE_SHA = 'c9da9a74a19531ffff35fa491cba0c33d09b95f4e5521732c9979c420da8d0e8'
ROW5 = 0x11e07e64
OUT_H = 2236


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S51 decoded EG')
    if struct.unpack_from('<8I', source, ROW5-b.BASE) != (4000, 2268, 6, 8, 3976, 2236, 3976, 2236):
        raise ValueError('ISP stage row 5 is not the stock 4K row')
    rec = s51.REC
    old = source[rec-b.BASE:rec-b.BASE+0x94]
    if struct.unpack_from('<H', old, 0x6c)[0] != 2268 or old[0x7a] != 8:
        raise ValueError('T2 type 8 is not the S51 8/5 record')
    s51.NUM, s51.DEN = 5, 3
    new, design = s51.record_bytes(old)
    new = bytearray(new)
    new[0x6c:0x6e] = OUT_H.to_bytes(2, 'little')
    edits = [b.Edit(rec-b.BASE+i, old[i:i+1], bytes(new[i:i+1]), f'T2 type 8 +{i:#x}') for i in range(0x94) if old[i] != new[i]]
    edits.append(b.Edit(ROW5+4-b.BASE, (2268).to_bytes(4, 'little'), OUT_H.to_bytes(4, 'little'), 'ISP row 5 input height 2236'))
    edits.append(b.Edit(ROW5+12-b.BASE, (8).to_bytes(4, 'little'), (0).to_bytes(4, 'little'), 'ISP row 5 crop offset y/2 = 0'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S52', artifact_type='standalone decoded EG module', source='S51', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(i+b.BASE) for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y],
                  change='vertical 5/3 computed filter, resizer out 2236, ISP crop row 5 4000x2236 offset y 0',
                  design=design, rows_consumed=OUT_H*5//3, desqueeze_width_factor=0.84,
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
