# SPDX-License-Identifier: GPL-3.0-or-later
"""S34-diag: S34's 4K geometry (sensor mode 21 + full size 5600x3728) + the S22/S33-diag stop logger.

Hardware S34 (2026-10-31, reports/s34-camera): 1080p, 4K 29.97p and 4K 23.98p
are live and register to the same field of view (scale 1.00-1.01, shift 0)
— the 0x1017fc28 change did not visibly reach the capture window. The RAW
size register is written by 0x101159d8 from a message struct (0x1020673c(r1+4))
built elsewhere, so it is unknown whether RAW became 3728 rows.

Same logger as S33-diag (gate 'record', fires at record stop, file A:\\WD21B.BIN
in 4K) with 36 words: TG window 0x20061230..0x2006128c (S21 4K/1080p diffs at
0x38/0x3c/0x44/0x6c/0x74/0x7c/0x88/0x8c) and RAW block 0x20068500..0x2006851c
(start 0x...508, size 0x...50c) plus 0x20068814. 4K = S34; 1080p = S24
(diagnostic only).
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
RANGES = ((0x20061230, 24), (0x20068500, 8), (0x20068814, 1))


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    s33.check_firmware_facts(source)
    if source[s34.SITE-b.BASE:s34.SITE-b.BASE+4] != s34.OLD:
        raise ValueError('0x1017fc58 is not movw r6,#0xc66')
    raw, report = s20.build(source, 'record', RANGES, True, False)
    edits = [b.Edit(s33.MODE_TABLE+row*s33.ROW+column-b.BASE, bytes([column]), bytes([mode]),
                    f'S33 sensor mode table row {row}: column {column} -> mode {mode}')
             for row in range(3) for column, mode in s33.COLUMNS.items()]
    edits.append(b.Edit(s34.SITE-b.BASE, s34.OLD, s34.NEW, 'S34: 4K types 4/8 full size -> 5600x3728'))
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S34-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw),
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(len(e.expected))],
                  log_file='A:\\WD21B.BIN (4K record stop)',
                  register_ranges=[[hex(a), n] for a, n in RANGES],
                  question='RAW size/start registers under S34; did 0x1017fc28 reach the capture')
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
    ranges = b.ROOT/'reports/diag-s34-register-ranges.json'
    if not ranges.exists():
        ranges.write_text(json.dumps(dict(source='S34-diag: TG window + RAW block',
                                          ranges=[[hex(x), n] for x, n in RANGES]), indent=1), encoding='utf-8')
    print(json.dumps({'sha256': b.sha(image), 'size': len(image), 'path': str(a.output)}))


if __name__ == '__main__':
    main()
