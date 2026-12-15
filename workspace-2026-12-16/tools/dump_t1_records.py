# SPDX-License-Identifier: GPL-3.0-or-later
"""Dump every horizontal resizer (T1) record of the Z50/Z30/Z6/Z7 stock EGs.

T1 layout (writer 0x10115578 in Z50): +0x00 in H, +0x04 in W, block 1 at +0xd0
(7 phase-mask words, 7 end-marker words, 24 coefficient bytes /128), block 2 at
+0x120, +0x170 out W, +0x172 in W, +0x174..0x176 tail bytes. Prints per record the
width ratio, phases per block, taps per phase, coefficients and tail, so the rule
linking phase count to the step can be read off Nikon's own tables.
Output: reports/t1-records.json.
"""
import json
import struct
from fractions import Fraction

import build_z50 as b

IMAGES = {'Z50': ('firmware/extracted/z50-eg-stock.bin', 0x1136e4dc),
          'Z30': ('firmware/extracted/z30-eg-stock.bin', 0x115a81e4),
          'Z6': ('firmware/extracted/z6-eg-stock.bin', 0x1152e764),
          'Z7': ('firmware/extracted/z7-eg-stock.bin', 0x1152a3c8)}


def block(r, at):
    masks = struct.unpack_from('<7I', r, at)
    ends = struct.unpack_from('<7I', r, at+0x1c)
    coef = r[at+0x38:at+0x50]
    phases = []
    for m in masks:
        if not m:
            continue
        slots = [i for i in range(32) if m >> i & 1]
        phases.append([coef[i] for i in slots if i < 24])
    return dict(masks=[f'{m:x}' for m in masks if m], ends=[f'{e:x}' for e in ends if e],
                taps=[len(p) for p in phases], phases=phases, sums=[sum(p) for p in phases])


def main():
    out, seen = [], set()
    for cam, (path, table) in IMAGES.items():
        # S110: this distribution lacks z6/z7 EGs; skip missing images with a
        # note instead of aborting so Z50/Z30 records are still produced.
        fp = b.ROOT/path
        if not fp.exists():
            print(f'# SKIP {cam}: {path} absent')
            continue
        d = fp.read_bytes()
        pairs = struct.unpack_from('<34I', d, table-b.BASE)
        for i in range(0, 34, 2):
            p, n = pairs[i], pairs[i+1]
            if not (0x11000000 <= p < 0x12000000) or n > 8:
                continue
            for k in range(n):
                a = p + k*0x178
                if (cam, a) in seen:
                    continue
                seen.add((cam, a))
                r = d[a-b.BASE:a-b.BASE+0x178]
                ow, iw = struct.unpack_from('<2H', r, 0x170)
                if not ow:
                    continue
                b1, b2 = block(r, 0xd0), block(r, 0x120)
                ratio = Fraction(iw, ow)
                out.append(dict(camera=cam, type=i//2, address=hex(a), in_h=struct.unpack_from('<H', r, 0)[0],
                                in_w=iw, out_w=ow, ratio=float(ratio), ratio_frac=str(ratio.limit_denominator(16)),
                                tail=list(r[0x174:0x177]), p1=len(b1['taps']), p2=len(b2['taps']),
                                block1=b1, block2=b2))
    (b.ROOT/'reports/t1-records.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    rows = {}
    for x in out:
        key = (x['in_w'], x['out_w'], x['p1'], x['p2'], tuple(x['block1']['taps']), tuple(x['block2']['taps']), tuple(x['tail']))
        rows.setdefault(key, []).append(f"{x['camera']}:{x['type']}")
    for (iw, ow, p1, p2, t1, t2, tail), who in sorted(rows.items(), key=lambda kv: kv[0][0]/kv[0][1]):
        print(f'{iw:5d}->{ow:5d} {iw/ow:6.3f} {str(Fraction(iw, ow).limit_denominator(16)):>6}  P {p1}/{p2}  '
              f'taps {list(t1)} / {list(t2)}  tail {list(tail)}  {" ".join(who)}')


if __name__ == '__main__':
    main()
