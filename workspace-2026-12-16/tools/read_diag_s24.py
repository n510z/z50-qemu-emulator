# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S24-diag WD11B.BIN / WD12C.BIN: buffer pool table and heap window.

File = S22 layout (state record + sensor block) + pool table 0xc1f1dbe4
(0x32 ids x 0x68) + 64 KiB heap window (start in header word 6). For each id
the pool words that point into the window are resolved and the target is shown
with the frame-descriptor fields known from 0x10126074 (stride 0x1a, size
0x1e/0x20, offset 0x26/0x28, base 0x2c, end 0x30). Field meaning is only
established for the 0x10126074 family; other ids are shown raw.
"""
import argparse
import json
from pathlib import Path
import struct

import read_diag_s20 as r20

POOL_TABLE, POOL_IDS, POOL_STRIDE = 0xc1f1dbe4, 0x32, 0x68
HEAP_BYTES = 0x10000


def decode(path):
    raw = path.read_bytes()
    pool_at = r20.RECORD + r20.SENSOR_BLOCK
    if len(raw) != pool_at + POOL_IDS * POOL_STRIDE + HEAP_BYTES:
        return dict(file=path.name, error=f'unexpected size {len(raw)}')
    row = r20.decode_state(path, raw[:r20.RECORD])
    window = struct.unpack_from('<I', raw, 0x18)[0]
    pool = raw[pool_at:pool_at + POOL_IDS * POOL_STRIDE]
    heap = raw[pool_at + len(pool):]

    def peek(address, n):
        off = address - window
        return heap[off:off + n] if 0 <= off and off + n <= len(heap) else None

    ids = []
    for i in range(POOL_IDS):
        words = struct.unpack_from(f'<{POOL_STRIDE // 4}I', pool, i * POOL_STRIDE)
        targets = []
        for k, w in enumerate(words):
            d = peek(w, 0x48)
            if d is None:
                continue
            targets.append(dict(word=k, address=hex(w), stride=struct.unpack_from('<H', d, 0x1a)[0],
                                size=list(struct.unpack_from('<2H', d, 0x1e)),
                                offset=list(struct.unpack_from('<2h', d, 0x26)),
                                base=hex(struct.unpack_from('<I', d, 0x2c)[0]),
                                end=hex(struct.unpack_from('<I', d, 0x30)[0]), raw=d.hex()))
        ids.append(dict(id=hex(i), words=[hex(w) for w in words], in_window=targets))
    row.update(window=hex(window), pool=ids)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, default=Path('E:/'))
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    rows = [decode(f) for f in sorted(args.card.glob('WD1*.BIN'))]
    for r in rows:
        print(r['file'], 'window', r.get('window'), r.get('error', ''))
        for e in r.get('pool', []):
            for t in e['in_window']:
                print(f"  id {e['id']:>5} word {t['word']:2} {t['address']} stride {t['stride']:5} "
                      f"size {t['size']} off {t['offset']} base {t['base']} end {t['end']}")
    if args.output:
        if args.output.exists():
            p.error('Output exists; choose a new evidence file')
        args.output.write_text(json.dumps(dict(schema=1, files=rows), indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
