# SPDX-License-Identifier: GPL-3.0-or-later
"""Dump every ISP resizer (T2) record of the Z50, Z30, Z6 and Z7 EG images.

T2 record (0x94 bytes, +0x14 struct copied to the resizer writer 0x10115704):
+0x04..+0x07 setup, +0x16 input height, +0x1a output width, +0x1c/+0x24 tap
lists of block 1, +0x2c.. coefficients of block 1, +0x44/+0x4c tap lists of
block 2, +0x54.. coefficients of block 2, +0x6c output height, +0x78 a,
+0x7a numerator, +0x7c b, +0x7e denominator. Located by the constant
'f0 03 00 40 00 40 00 40' at +0x70. Research output, no interpretation.
"""
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x10020000
IMAGES = {'Z50': 'firmware/extracted/z50-eg-stock.bin', 'Z30': 'firmware/extracted/z30-eg-stock.bin',
          'Z6': 'firmware/extracted/z6-eg-stock.bin', 'Z7': 'firmware/extracted/z7-eg-stock.bin'}


def block(r, taps_at, coef_at, coef_len):
    taps = [t for t in r[taps_at:taps_at+8] if t]
    taps2 = [t for t in r[taps_at+8:taps_at+16] if t]
    coef = list(r[coef_at:coef_at+coef_len])
    phases, i = [], 0
    for t in taps:
        phases.append(coef[i:i+t])
        i += t
    return dict(taps=taps, taps_copy=taps2, phases=phases, sums=[sum(p) for p in phases])


def main():
    out = []
    for cam, path in IMAGES.items():
        e = (ROOT/path).read_bytes()
        seen = set()
        for m in re.finditer(re.escape(bytes.fromhex('f003004000400040')), e):
            rec = m.start() - 0x70
            r = e[rec:rec+0x94]
            num, den = struct.unpack_from('<H', r, 0x7a)[0], struct.unpack_from('<H', r, 0x7e)[0]
            if not (0 < num < 64 and 0 < den < 64) or r in seen:
                continue
            seen.add(r)
            out.append(dict(camera=cam, address=hex(BASE+rec), setup=r[4:8].hex(' '),
                            in_h=struct.unpack_from('<H', r, 0x16)[0], out_w=struct.unpack_from('<H', r, 0x1a)[0],
                            out_h=struct.unpack_from('<H', r, 0x6c)[0], num=num, den=den, a=r[0x78],
                            b=struct.unpack_from('<H', r, 0x7c)[0],
                            block1=block(r, 0x1c, 0x2c, 16), block2=block(r, 0x44, 0x54, 24)))
    (ROOT/'reports/resizer-records.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    for x in out:
        print(f"{x['camera']:3} {x['num']}/{x['den']} a={x['a']:2} b={x['b']:4} setup={x['setup']} in_h={x['in_h']} "
              f"out={x['out_w']}x{x['out_h']} B1 {x['block1']['taps']} {x['block1']['phases']} | B2 {x['block2']['taps']} {x['block2']['phases']}")


if __name__ == '__main__':
    main()
