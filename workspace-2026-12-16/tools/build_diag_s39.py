# SPDX-License-Identifier: GPL-3.0-or-later
"""S39-diag: S38's 4K changes + stop logger over the ISP/processing register blocks.

Hardware S38 (2026-10-31, reports/s38-camera): 4K field of view == 1080p
(scale 1.00/0.99). RAW capture already runs 5600x3728 (S37-diag), so the
crop happens in the ISP resize stage (5600x3174 -> 4000x2268 -> 3976x2236).
The S21 register dump (1251 words) held 4K geometry only in TG/RAW; it never
read 0x20069xxx beyond 36 words, 0x2006a000-0x2006bfff, or the image
processors 0x20380000/0x203c0000 — the blocks whose native writers the QEMU
model names (processing geometry 0x20069500.., packing 0x20069d00..,
channels 0x2006a400.., 0x2006b310.., 0x2006b800.., processor config).
This build reads them at 4K record stop to find the resizer registers
(values 4000/2268/3976/2236/3174/3728 or ratio encodings).

Base and gate = S35-diag (S24 + 'record' stop logger; 1080p = S24, diagnostic);
4K edits = S33 table, S34 full size, S35 setting block, S37 RAW hook,
S38 statistics height. Reading many registers hung S21 AFTER its files were
written: expect a possible hang after stop (battery pull).
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_diag_s36 as s36
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34
import build_open_gate_s35 as s35
import build_open_gate_s37 as s37
import build_open_gate_s38 as s38

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
RANGES = ((0x20061230, 24), (0x20068000, 0x400), (0x20069000, 0x400), (0x2006a000, 0x800),
          (0x20380000, 0x100), (0x203c0000, 0x100))


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    if source[s35.TBB-b.BASE:s35.TBB-b.BASE+10] != s35.STOCK_TBB:
        raise ValueError('0x1011b6c0 tbb changed')
    if source[s36.HOOK-b.BASE:s36.HOOK-b.BASE+8] != s36.HOOK_PROLOGUE:
        raise ValueError('0x101159d8 prologue changed')
    s33.check_firmware_facts(source)
    raw, report = s20.build(source, 'record', RANGES, False, False)
    at = b.BASE + len(raw) - 2
    at = (at + 3) & ~3
    append = bytes(at - (b.BASE + len(raw) - 2)) + s37.trampoline(at)
    append = append.ljust((len(append)+3) & ~3, b'\0')
    edits = [b.Edit(s33.MODE_TABLE+row*s33.ROW+column-b.BASE, bytes([column]), bytes([mode]),
                    f'S33 sensor mode table row {row}: column {column} -> mode {mode}')
             for row in range(3) for column, mode in s33.COLUMNS.items()]
    edits.append(b.Edit(s34.SITE-b.BASE, s34.OLD, s34.NEW, 'S34: 4K types 4/8 full size -> 5600x3728'))
    edits.append(b.Edit(s35.TBB+s35.REQUEST-b.BASE, bytes([s35.OLD]), bytes([s35.NEW]),
                        'S35: request 5 sensor setting block -> blob+0xbece0'))
    edits.append(b.Edit(s36.HOOK-b.BASE, s36.HOOK_PROLOGUE,
                        bytes.fromhex('dff800f0') + (at | 1).to_bytes(4, 'little'), 'S37 RAW-window hook'))
    edits += [b.Edit(s38.TABLE+r*s38.RECORD+4-b.BASE, s38.OLD_H.to_bytes(2, 'little'), s38.NEW_H.to_bytes(2, 'little'),
                     f'S38 record {r} height 3728') for r in s38.RECORDS]
    image, patch = b.apply_patch(raw, edits, append, expected_sha256=b.sha(raw), base=b.BASE,
                                 capacity=len(raw)-2+len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:len(raw)-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S39-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw), hook_trampoline=hex(at), hook_patch=patch,
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(len(e.expected))],
                  log_file='A:\\WD21B.BIN (4K record stop), WD11B.BIN (1080p = S24)',
                  register_ranges=[[hex(a), n] for a, n in RANGES],
                  question='which ISP/processing registers carry the 4K resize geometry')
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
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    ranges = b.ROOT/'reports/diag-s39-register-ranges.json'
    ranges.write_text(json.dumps(dict(source='S39-diag: TG + processing 0x20068000-0x2006bfff + image processors',
                                      ranges=[[hex(x), n] for x, n in RANGES]), indent=1), encoding='utf-8')
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
