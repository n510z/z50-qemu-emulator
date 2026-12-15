# SPDX-License-Identifier: GPL-3.0-or-later
"""S33-diag: S33's 4K sensor-mode change + the hardware-run S22 sensor log and 5 TG/RAW words.

Hardware S33 (2026-10-31): 4K 23.98p, 4K 29.97p and 1080p all record live with
no error and no visibly taller preview. Unknown whether the sensor read mode 21
(3728 rows) and the capture kept 3174 rows, or the mode table change did not
reach the sensor.

This build = S22-style logger (gate 'record': record branch of 1080p or 4K,
buffer 0x1b, which fires at record stop; S21/S22 ran it on the camera) on the
saved S24 base, plus S33's table edit (columns 12/13 -> modes 20/21). It writes
A:\\WD21B.BIN in 4K with: state, sensor request global, sensor cfg struct
0xc296e8b8, all 24 mode records, and the words 0x20061230..0x2006123c (TG
window; S21: 0x2006123c = 3174 in 4K) and 0x2006850c (RAW size). Only 5
registers are read (S21 read 1251 and the camera hung afterwards).
4K = S33 behaviour; 1080p = S24 behaviour (diagnostic build, not for use).
Decode: tools/read_diag_s20.py --registers reports/diag-s33-register-ranges.json.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_open_gate_s33 as s33

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
RANGES = ((0x20061230, 4), (0x2006850c, 1))


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    s33.check_firmware_facts(source)
    raw, report = s20.build(source, 'record', RANGES, True, False)
    edits = []
    for row in range(3):
        for column, mode in s33.COLUMNS.items():
            at = s33.MODE_TABLE + row*s33.ROW + column
            edits.append(b.Edit(at-b.BASE, bytes([column]), bytes([mode]),
                                f'S33 sensor mode table row {row}: column {column} -> mode {mode}'))
    image, patch = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {i for e in edits for i in range(e.offset, e.offset+1)}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S33-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw), table_edit=[hex(e.offset+b.BASE) for e in edits],
                  changed_offsets=[hex(e.offset+b.BASE) for e in edits],
                  log_file='A:\\WD21B.BIN (4K record stop), A:\\WD11B.BIN (1080p record stop)',
                  register_ranges=[[hex(a), n] for a, n in RANGES],
                  question='does 4K run sensor mode 21 (TG/RAW 3728 rows) and what does capture keep')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    ranges = b.ROOT/'reports/diag-s33-register-ranges.json'
    if not ranges.exists():
        ranges.write_text(json.dumps(dict(source='S33-diag: TG window words + RAW size',
                                          ranges=[[hex(x), n] for x, n in RANGES]), indent=1), encoding='utf-8')
    print(json.dumps({'sha256': b.sha(image), 'size': len(image), 'path': str(a.output)}))


if __name__ == '__main__':
    main()
