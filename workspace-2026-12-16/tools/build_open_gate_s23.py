# SPDX-License-Identifier: GPL-3.0-or-later
"""S23: 1080p movie runs entirely on the photo live-view sensor mode.

Hardware evidence 2026-10-31: S21 registers show the sensor still reads the
stock 1080p band (TG 0x2006123c = 1058 rows, RAW 5600x1058) while S14-S19 set
ISP/buffers to photo-LV geometry. S22 dumped the 24 sensor-mode records of the
driver blob (not part of EG, reports/diag-s22-card.json): mode 15/17 = 5600x1058
(1080p), 13 = 5600x3174 (4K), 19 = 1864x1242 (photo LV, the geometry S19 already
uses), 21 = 5600x3728 (full sensor).

Sensor mode = byte table 0x119a9f2e[category*0x18 + column]; 1080p movie
request type 6 (0x1011e0cc) selects columns 14/15. S23 maps columns 14/15 to
modes 18/19 in all three category rows (record, 0x740 and 0x10a0 tables), so
request type 6 keeps every movie-specific consumer while the sensor runs mode
19. The preview readout type is set to 3 as well (S14A edit), so the S15-S19
hooks, which do not test f4, align preview and recording. 1080p 120/100p
(request 7, columns 16/17) and 4K (request 5) are untouched.
Encoder output stays 1920x1080 (3:2 squeezed). Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_safe as safe

SOURCE = b.ROOT/'output/open-gate-s19/EG1630SL.BIN'
SOURCE_SHA = 'ebdf01ff797d2480915675286e90ab24d4b18b58aebc517aa5111c3afd050519'
MODE_TABLE, ROW = 0x119a9f2e, 0x18
COLUMNS = {14: 18, 15: 19}


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S19 decoded EG')
    table = source[MODE_TABLE-b.BASE:MODE_TABLE-b.BASE+3*ROW]
    if table != bytes(range(24)) * 3:
        raise ValueError('Sensor mode index table is not the stock identity table')
    preview, record = safe.FHD_READOUT_EDITS
    if source[record[0]-b.BASE:record[0]-b.BASE+2] != bytes.fromhex(record[2]):
        raise ValueError('S19 record-branch readout type 3 missing')
    edits = [b.Edit(preview[0]-b.BASE, bytes.fromhex(preview[1]), bytes.fromhex(preview[2]), preview[3])]
    for row in range(3):
        for column, mode in COLUMNS.items():
            at = MODE_TABLE + row * ROW + column
            edits.append(b.Edit(at - b.BASE, bytes([column]), bytes([mode]),
                                f'Sensor mode table row {row}: column {column} -> mode {mode}'))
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
    report.update(step='S23', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  inherited='S19: record type 3, full-area packets, ISP row 0, photo statistics, photo buffers',
                  preview_readout_type='5 -> 3 (S14A edit)',
                  sensor_mode_table={f'column {c}': f'mode {m}' for c, m in COLUMNS.items()},
                  sensor_modes_from_camera='reports/diag-s22-card.json: 15 = 5600x1058, 19 = 1864x1242',
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False,
                  remaining_unmodeled=['mode 19 frame rate under movie timing', 'resizer 1388x926 -> 1920x1080',
                                       'buffer 0x20 photo layout', 'codec completion, MOV/MP4'])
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
