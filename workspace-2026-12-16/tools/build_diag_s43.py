# SPDX-License-Identifier: GPL-3.0-or-later
"""S43-diag: S41-diag + S42 vertical step 8/5 (why does 4K record turn pink?).

Hardware S42 (2026-10-31): 1080p records (DSC_0059); 4K record shows a pink
screen and writes no file. So the T2 type-8 step edit (7/5 -> 8/5) takes
effect, unlike the size-only edits S37-S40, and breaks the pipeline. This log
(same ranges as S39/S41-diag, record-stop gate) compares the resizer/ISP state
and status/error words with S41-diag: filter fields 0x20069ee8/eec, output
pointers 0x20069a78/7c (lines written per frame), IRQ/status banks 0x20068210..
If the record never starts, the stop gate may not fire and no log is written —
that itself shows the failure precedes record stop.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s39 as s39
import build_diag_s41 as s41
import build_open_gate_s42 as s42


def build(source):
    raw, report = s41.build(source)
    if raw[s42.NUM-b.BASE:s42.NUM-b.BASE+2] != s42.OLD_NUM.to_bytes(2, 'little'):
        raise ValueError('T2 type 8 numerator is not 7')
    edits = [b.Edit(s42.NUM-b.BASE, s42.OLD_NUM.to_bytes(2, 'little'), s42.NEW_NUM.to_bytes(2, 'little'),
                    'S42 vertical step 8/5')]
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    if any(x != y and i not in (edits[0].offset, edits[0].offset+1) for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S43-diag', sha256=b.sha(image), size=len(image), s41_diag_sha256=b.sha(raw),
                  changed_offsets=report['changed_offsets'] + [hex(s42.NUM), hex(s42.NUM+1)],
                  question='resizer/ISP state with vertical step 8/5 (pink 4K in S42)')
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
