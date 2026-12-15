# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S36-diag WHK<z>0.BIN: calls of the RAW-block writer 0x101159d8.

Head: arm word, count, state[0x491] at dump. Entry (0x40): LR (caller return
address, Thumb bit set), r0, r1, r2, *r1[0:32], *r2[0:16]. The RAW window
the hook would write: x0 = r1 byte 0, y0 = r1 halfword 1 ([0x20068508]);
r1+4 is the size argument of 0x1020673c ([0x2006850c]).
"""
import argparse
import json
from pathlib import Path
import struct

MANIFEST = Path(__file__).resolve().parents[1]/'output/diag-s36/EG1630T8.json'


def decode(path, hook):
    raw = path.read_bytes()
    arm, count, size = struct.unpack_from('<3I', raw)
    n = min(count, hook['entries'])
    entries = []
    for i in range(n):
        at = hook['head_bytes'] + i*hook['entry_bytes']
        lr, r0, r1, r2 = struct.unpack_from('<4I', raw, at)
        s1, s2 = raw[at+0x10:at+0x30], raw[at+0x30:at+0x40]
        entries.append(dict(index=i, lr=hex(lr), caller=hex((lr & ~1) - 4), r0=hex(r0), r1=hex(r1), r2=hex(r2),
                            r1_bytes=s1.hex(), r2_bytes=s2.hex(),
                            raw_start_x=s1[0], raw_start_y=struct.unpack_from('<H', s1, 2)[0],
                            r1_halfwords=list(struct.unpack_from('<16H', s1))))
    return dict(file=path.name, bytes=len(raw), arm_word=hex(arm), count=count, size_code=size,
                status='complete' if len(raw) == 0x1000 else 'unexpected_size', entries=entries,
                callers=sorted({e['lr'] for e in entries}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=MANIFEST)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    hook = json.loads(a.manifest.read_text(encoding='utf-8'))['hook']
    files = sorted(a.card.glob('WHK*.BIN'))
    report = dict(schema=1, status='logs_found' if files else 'no_whk_logs', files=[decode(f, hook) for f in files])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    for f in report['files']:
        print(f['file'], f['status'], 'count', f['count'], 'callers', f['callers'])
        for e in f['entries']:
            print('  #%-2d lr %s r1 %s start(x,y)=(%d,%d) r1h %s' % (e['index'], e['lr'], e['r1'], e['raw_start_x'],
                                                                   e['raw_start_y'], e['r1_halfwords'][:8]))


if __name__ == '__main__':
    main()
