# SPDX-License-Identifier: GPL-3.0-or-later
"""S65a/S65b: split the S63 edit into horizontal filter vs width (both on camera-proven S54).

Hardware S64-diag (2026-11-01, reports/s64-diag-camera): with the S63 edits (horizontal
T1 13/8 filter + resizer/ISP width 3446) pressing 4K record sets ISP status
0x20068210 bit 0x100 (as S43's bad vertical step) and the whole resizer block
0x20069000-0x20069efc plus channels 0x2006a4xx.. read 0 at stop (reset). Control
(S54 13/8 vertical, width 4000) has the resizer configured (ee8 0x0011000d, eec
0x01ec0011). Two candidates:
  filter  T1 type 8 = 13/8 (4 phases, up to 4 taps, copied from T2); width stays 4000
          (the picture will be horizontally wrong if the hardware DDA uses widths, but
          the question is only whether 4K runs)
  width   T1/T2 out W 3446 + ISP row 5 (3446,2268,0,8,3446,2236,3446,2236); stock 7/5
          T1 filter (5 phases). 3446 x 12 bit = 5169-byte lines (not 16-byte aligned);
          T2 b = 492 belongs to width 4000.
Encoder/table stay 3840x2160 (S54). Whichever runs tells which part to fix.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_open_gate_s62 as s62

SOURCE = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
SOURCE_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'


def build(source, variant):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S54 decoded EG')
    T1, T2, ROW5 = s62.T1, s62.T2, s62.ROW5
    t1 = source[T1-b.BASE:T1-b.BASE+0x178]
    t2 = source[T2-b.BASE:T2-b.BASE+0x94]
    if struct.unpack_from('<2H4B', t1, 0x170) != (4000, s62.IN_W, 10, 8, 14, 0):
        raise ValueError('T1 type 8 is not stock')
    if struct.unpack_from('<8I', source, ROW5-b.BASE) != s62.ROW5_STOCK:
        raise ValueError('ISP row 5 is not stock')
    edits = []
    if variant == 'filter':
        new_t1, design = s62.record_bytes(t1, t2)
        new_t1 = bytearray(new_t1); struct.pack_into('<H', new_t1, 0x170, 4000)
        edits += [b.Edit(T1-b.BASE+i, t1[i:i+1], new_t1[i:i+1], f'T1 type 8 +{i:#x}') for i in range(0x178) if t1[i] != new_t1[i]]
    else:
        design = None
        edits.append(b.Edit(T1+0x170-b.BASE, struct.pack('<H', 4000), struct.pack('<H', s62.OUT_W), 'T1 type 8 out W'))
        edits.append(b.Edit(T2+0x1a-b.BASE, struct.pack('<H', 4000), struct.pack('<H', s62.OUT_W), 'T2 type 8 out W'))
        edits += [b.Edit(ROW5+4*k-b.BASE, struct.pack('<I', o), struct.pack('<I', n), f'ISP row 5 word {k}')
                  for k, (o, n) in enumerate(zip(s62.ROW5_STOCK, s62.ROW5_NEW)) if o != n]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y]
    if not set(changed) <= allowed:
        raise ValueError('Unexpected binary difference')
    report.update(step=f'S65{"a" if variant == "filter" else "b"}', variant=variant,
                  artifact_type='standalone decoded EG module', source='S54', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), changed_offsets=[hex(i+b.BASE) for i in changed],
                  design=design, bisect_of='S63', camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--variant', choices=('filter', 'width'), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes(), a.variant); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image)}))


if __name__ == '__main__':
    main()
