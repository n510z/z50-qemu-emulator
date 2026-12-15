# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S26-diag WT<s>.BIN files written by the background logger task.

Layout: 0x20 header ('WLT1', stacd, slot0 base, slot size), pool table
(0x32 x 0x68), 10 descriptors x 0x80 (ids 0x1b,0x20,0x1d,0x22,0x24 x pool
words 9,10), then two snapshots (1 s apart) of four 64 KiB windows:
slot0+0, slot1+0, slot0+0xa0000, slot1+0xa0000.

For every window: mean/std, change between snapshots, and the row period
(stride) estimated by autocorrelation over 1000..2100 bytes. The stride a
writer used shows up as the best period (photo layout 1392, movie 1872).
PNG previews at stride 1392 and 1872 are written next to the output JSON.
"""
import argparse
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

POOL_BYTES, DESC_IDS, WIN = 0x32 * 0x68, (0x1b, 0x20, 0x1d, 0x22, 0x24), 0x10000
NAMES = ('slot0+0', 'slot1+0', 'slot0+0xa0000', 'slot1+0xa0000')


def stride_of(buf):
    a = np.frombuffer(buf, np.uint8).astype(np.float32)
    a -= a.mean()
    best = []
    for p in range(1000, 2101, 2):
        x, y = a[:-p], a[p:]
        d = float(np.sqrt((x * x).sum() * (y * y).sum()))
        best.append((float((x * y).sum()) / d if d else 0.0, p))
    best.sort(reverse=True)
    return [dict(stride=p, corr=round(c, 3)) for c, p in best[:3]]


def decode(path, out_dir):
    raw = path.read_bytes()
    if len(raw)<0x20:
        return dict(file=path.name,status='truncated_header',bytes=len(raw),descriptors=[],windows=[])
    magic, stacd, base, slot = struct.unpack_from('<4s3I', raw)
    result=dict(file=path.name,magic=magic.decode('latin1'),stacd=stacd,slot0=hex(base),
                slot_size=hex(slot),bytes=len(raw),descriptors=[],windows=[])
    if magic==b'WLK2':
        return dict(result,status='task_checkpoint' if len(raw)==32 else 'invalid_checkpoint_length')
    if magic not in (b'WLT1',b'WLT2'):
        return dict(result,status='invalid_magic')
    pos = 0x20 + POOL_BYTES
    pixels=magic==b'WLT1' or struct.unpack_from('<I',raw,16)[0]==1
    expected=pos+len(DESC_IDS)*2*0x80+(8*WIN if pixels else 0)
    if len(raw)!=expected:
        return dict(result,status='truncated' if len(raw)<expected else 'unexpected_trailing_bytes',expected_bytes=expected)
    descs = []
    for bid in DESC_IDS:
        for k in (9, 10):
            pool_word = struct.unpack_from('<I', raw, 0x20 + bid * 0x68 + 4 * k)[0]
            d = raw[pos:pos + 0x80]
            pos += 0x80
            if pool_word:
                if magic==b'WLT2' and d==bytes(0x80):
                    descs.append(dict(id=hex(bid),pointer=hex(pool_word),status='unavailable_or_zero'))
                    continue
                descs.append(dict(id=hex(bid), pointer=hex(pool_word), stride=struct.unpack_from('<H', d, 0x1a)[0],
                                  size=list(struct.unpack_from('<2H', d, 0x1e)),
                                  base=hex(struct.unpack_from('<I', d, 0x2c)[0]), raw=d.hex()))
    if not pixels:
        return dict(result,status='metadata_only_invalid_pixel_pool',descriptors=descs)
    snaps = [[raw[pos + (s * 4 + i) * WIN: pos + (s * 4 + i + 1) * WIN] for i in range(4)] for s in (0, 1)]
    windows = []
    for i, name in enumerate(NAMES):
        a, b = (np.frombuffer(snaps[s][i], np.uint8) for s in (0, 1))
        windows.append(dict(window=name, mean=round(float(a.mean()), 1), std=round(float(a.std()), 1),
                            changed_bytes=int((a != b).sum()), stride_candidates=stride_of(snaps[0][i])))
        for st in (1392, 1872):
            rows = WIN // st
            Image.fromarray(a[:rows * st].reshape(rows, st)).save(out_dir / f'{path.stem}_{i}_{name.replace("+", "_")}_s{st}.png')
    return dict(result,status='complete',descriptors=descs,windows=windows,
                interpretation='Stride correlation is a candidate; repeated pixels do not prove which pipeline stage stalled')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, default=Path('E:/'))
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    out_dir = args.output.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [decode(f, out_dir) for f in sorted(list(args.card.glob('WT*.BIN'))+list(args.card.glob('WK*.BIN')))]
    for r in rows:
        print(r['file'],r['status'],'stacd',r.get('stacd'),'slot0',r.get('slot0'),'slot',r.get('slot_size'))
        for d in r['descriptors']:
            if 'status' in d:
                print('  desc',d);continue
            print(f"  desc {d['id']} {d['pointer']} stride {d['stride']} size {d['size']} base {d['base']}")
        for w in r['windows']:
            print(f"  {w['window']:>14} mean {w['mean']:6} std {w['std']:6} changed {w['changed_bytes']:6} "
                  f"stride {w['stride_candidates']}")
    if not rows:
        print('no WK*.BIN or WT*.BIN files in', args.card)
    args.output.write_text(json.dumps(dict(schema=2,status='logs_found' if rows else 'no_logs',files=rows), indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
