# SPDX-License-Identifier: GPL-3.0-or-later
"""S35-diag: S35's 4K changes + the S34-diag stop logger (same 36 register words).

Hardware S35 (2026-10-31, reports/s35-camera): 1080p, 4K 29.97p, 4K 23.98p
live; 4K registers to 1080p with correlation 0.995, scale 1.00/1.00, shift 0.
`movw #0xc66` exists only at 0x1017fc58 (patched since S34), so the RAW window
186/3174 seen in S34-diag must come from sensor-driver data. This log shows
whether S35's request-5 setting block (blob+0xbece0) changed the RAW block.
4K = S35; 1080p = S24 (diagnostic only, record 4K).
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_diag_s34 as d34
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34
import build_open_gate_s35 as s35


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    if source[s35.TBB-b.BASE:s35.TBB-b.BASE+10] != s35.STOCK_TBB:
        raise ValueError('0x1011b6c0 tbb changed')
    s33.check_firmware_facts(source)
    raw, report = s20.build(source, 'record', d34.RANGES, True, False)
    edits = [b.Edit(s33.MODE_TABLE+row*s33.ROW+column-b.BASE, bytes([column]), bytes([mode]),
                    f'S33 sensor mode table row {row}: column {column} -> mode {mode}')
             for row in range(3) for column, mode in s33.COLUMNS.items()]
    edits.append(b.Edit(s34.SITE-b.BASE, s34.OLD, s34.NEW, 'S34: 4K types 4/8 full size -> 5600x3728'))
    edits.append(b.Edit(s35.TBB+s35.REQUEST-b.BASE, bytes([s35.OLD]), bytes([s35.NEW]),
                        'S35: request 5 sensor setting block -> blob+0xbece0'))
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S35-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw),
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(len(e.expected))],
                  log_file='A:\\WD21B.BIN (4K record stop)', register_ranges=[[hex(a), n] for a, n in d34.RANGES],
                  question='did the request-5 setting block switch change RAW 0x20068508/0x2006850c')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=d34.SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(json.dumps({'sha256': b.sha(image), 'size': len(image), 'path': str(a.output)}))


if __name__ == '__main__':
    main()
