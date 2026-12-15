# SPDX-License-Identifier: GPL-3.0-or-later
"""S64-diag: why does resizer width 3446 (S62/S63) break 4K? Register logs control vs test.

Hardware 2026-11-01: S62 (S61 + horizontal 13/8, width 3446) and S63 (S54 + only those
width edits) both: 1080p records, 4K shows pink stripes/garbage or hangs, no 4K file.
So the width change itself breaks the chain (a consumer still expects 4000 columns,
or the horizontal filter/width combination stalls the resizer like S43's step 8/5).

Base = S41-diag (S24 'record' stop logger, S33..S38 4K edits, S37 RAW hook, S40 input
height 3728; 4632 register words: TG, 0x20068000-0x2006bfff, 0x20380000/0x203c0000
+0x400; log A:\\WD21B.BIN at 4K record stop). Variants:
  ctl   + T2 type 8 record bytes of camera-verified S54 (vertical 13/8, 4000 wide)
  test  ctl + S63 edits: T1 type 8 horizontal 13/8 (T2 filter copied), T1/T2 out W 3446,
        ISP row 5 (3446,2268,0,8,3446,2236,3446,2236)
Compare: line counter 0x20069548, output DMA 0x20069a78/7c, status 0x20068210/270/2f4,
widths in 0x20069208/0c, 0x20380048, 0x203c0048, channel strides (6000 = 4000 x 12 bit).
No sensor-window hook (rows >= 3174 stay pink in both; irrelevant to the width question).
Diag base: 1080p is the S24 open-gate hack (broken), the camera may hang ~10 s after stop.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_diag_s39 as s39
import build_diag_s41 as s41
import build_open_gate_s62 as s62

S54 = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
S54_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'


def build(source, s54, variant):
    if b.sha(s54) != S54_SHA:
        raise ValueError('Requires exact saved S54 EG')
    raw, report = s41.build(source)
    T2, T1, ROW5 = s62.T2, s62.T1, s62.ROW5
    old_t2 = raw[T2-b.BASE:T2-b.BASE+0x94]
    new_t2 = bytearray(s54[T2-b.BASE:T2-b.BASE+0x94])
    if struct.unpack_from('<H', old_t2, 0x16)[0] != 3728 or struct.unpack_from('<H', new_t2, 0x16)[0] != 3728:
        raise ValueError('T2 type 8 input height is not 3728 (S40 edit)')
    edits = []
    if variant == 'test':
        t1 = raw[T1-b.BASE:T1-b.BASE+0x178]
        new_t1, design = s62.record_bytes(t1, bytes(new_t2))
        edits += [b.Edit(T1-b.BASE+i, t1[i:i+1], new_t1[i:i+1], f'S63 T1 type 8 +{i:#x}') for i in range(0x178) if t1[i] != new_t1[i]]
        struct.pack_into('<H', new_t2, 0x1a, s62.OUT_W)
        if struct.unpack_from('<8I', raw, ROW5-b.BASE) != s62.ROW5_STOCK:
            raise ValueError('ISP stage row 5 is not stock')
        edits += [b.Edit(ROW5+4*k-b.BASE, struct.pack('<I', o), struct.pack('<I', n), f'S63 ISP row 5 word {k}')
                  for k, (o, n) in enumerate(zip(s62.ROW5_STOCK, s62.ROW5_NEW)) if o != n]
        report['design'] = design
    edits += [b.Edit(T2-b.BASE+i, old_t2[i:i+1], new_t2[i:i+1], f'S54 T2 type 8 +{i:#x}') for i in range(0x94) if old_t2[i] != new_t2[i]]
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step=f'S64-diag-{variant}', sha256=b.sha(image), size=len(image), s41_diag_sha256=b.sha(raw),
                  changed_offsets=report['changed_offsets'] + [hex(e.offset+b.BASE+i) for e in edits
                                                               for i in range(len(e.expected))],
                  question='resizer/ISP registers with width 3446 (test) vs 4000 (ctl), both vertical 13/8',
                  log_file='A:\\WD21B.BIN (4K record stop)', camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=s39.SOURCE)
    p.add_argument('--s54', type=Path, default=S54)
    p.add_argument('--variant', choices=('ctl', 'test'), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    image, report = build(a.source.read_bytes(), a.s54.read_bytes(), a.variant)
    report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
