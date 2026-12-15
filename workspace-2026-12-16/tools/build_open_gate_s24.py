# SPDX-License-Identifier: GPL-3.0-or-later
"""S24: 1080p movie requests the photo live-view sensor configuration (type 8).

S23 (hardware 2026-10-31) remapped the sensor-mode table so 1080p ran mode 19
under request type 6: the camera shows "turn off and on again" before the
frame-buffer builder runs (S23-diag wrote no log). The checks after the sensor
record copy pick correction tables by request type, not by mode:
0x1011b69a uses 0x5860-byte tables for types 0-7/9 and a 0x1d80-byte table for
type 8 (photo LV); 0x1011b55a selects its table from request parameters too.
Mode 19 (1864 wide) with movie type 6 tables (5600 wide) is inconsistent.

S24 returns request type 8 for 1080p movie at 60/50/30/25/24p
(0x1011e122 movs r0,#6 -> #8). The stock identity table then gives sensor mode
19 and the photo-LV correction tables. Preview readout type 5 -> 3 as in S23.
120/100p (type 7), 4K (type 5) and photo are untouched. The other request-type
consumers that branch on >= 8 now take their photo-LV paths for 1080p movie.
Encoder output stays 1920x1080. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_safe as safe

SOURCE = b.ROOT/'output/open-gate-s19/EG1630SL.BIN'
SOURCE_SHA = 'ebdf01ff797d2480915675286e90ab24d4b18b58aebc517aa5111c3afd050519'
REQUEST_FHD = 0x1011e122   # case 5, size 1, fps code 2..6: movs r0,#6
REQUEST_CONSUMERS = [0x1010a088, 0x1010d072, 0x1010e474, 0x1010e564, 0x1010e5a0, 0x1011e152, 0x1011e272,
                     0x1011e3ca, 0x1011e43a, 0x1011f424, 0x101206aa, 0x10120754, 0x101207e4, 0x1012095c]


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S19 decoded EG')
    if source[0x119a9f2e-b.BASE:0x119a9f2e-b.BASE+0x48] != bytes(range(24)) * 3:
        raise ValueError('Sensor mode index table is not stock')
    preview, record = safe.FHD_READOUT_EDITS
    if source[record[0]-b.BASE:record[0]-b.BASE+2] != bytes.fromhex(record[2]):
        raise ValueError('S19 record-branch readout type 3 missing')
    edits = [b.Edit(preview[0]-b.BASE, bytes.fromhex(preview[1]), bytes.fromhex(preview[2]), preview[3]),
             b.Edit(REQUEST_FHD-b.BASE, bytes.fromhex('0620'), bytes.fromhex('0820'),
                    'Sensor request type for 1080p movie 24-60p: 6 -> 8 (photo live view)')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    for e in edits:
        restored[e.offset:e.offset+len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, size or CRC failed')
    allowed = {i for e in edits for i in range(e.offset, e.offset+len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S24', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  inherited='S19: record type 3, full-area packets, ISP row 0, photo statistics, photo buffers',
                  preview_readout_type='5 -> 3', sensor_request_1080p='6 -> 8 (stock mode table -> mode 19)',
                  request_type_consumers=[hex(a) for a in REQUEST_CONSUMERS],
                  hardware_basis='S23 error before buffer setup; correction tables keyed by request type',
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes())
    report['source_path'] = str(args.source.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
