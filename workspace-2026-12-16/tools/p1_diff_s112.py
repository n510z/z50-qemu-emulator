# SPDX-License-Identifier: GPL-3.0-or-later
"""S112 Захват 2 analysis: 4K30 vs 1080p30 live-record diff on S108 [К].

Inputs: reports/usb-captures/s112-p1-4k30b and s112-p1-1080p30
(same S108 build, USB record, read-before-stop MMIO blocks + pool table,
FULL snapshots during record). Goal П1: find the final-scaler configuration
(pairs like 2236/2160, 3976/3840, 1118/1080, 1988/1920, 3328/3280, 3446) in
any word/halfword field that differs between the modes; also decode the pool
table 0xc1f1dbe4 (П5 sizing data).

Honest scope: numeric candidates only; semantics need a write test.
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / 'reports/usb-captures/s112-p1-4k30b'
B = ROOT / 'reports/usb-captures/s112-p1-1080p30'
OUT = ROOT / 'docs/reports/p1-diff-s112.json'

VALUES = [2236, 2160, 1118, 1080, 3976, 3840, 1988, 1920, 3446, 3328, 3280,
          2268, 2240, 2235, 4465, 4452, 2163, 2177, 1058, 1866, 4000, 6000,
          5600, 3728, 3174, 3584, 3633, 2284, 2296, 1655, 1664, 1660]


def halves(data):
    return [struct.unpack_from('<H', data, i)[0] for i in range(len(data) - 1)]


def words_of(data):
    return [struct.unpack_from('<I', data, i)[0] for i in range(0, len(data) - 3, 4)]


def find_values(data, base):
    hits = []
    hw = halves(data)
    for i, v in enumerate(hw):
        if v in VALUES:
            hits.append((base + i, 'h16', v))
    for i, w in enumerate(words_of(data)):
        if w in VALUES:
            hits.append((base + i * 4, 'w32', w))
    return hits


def main():
    result = dict(evidence='user camera S108 USB run 2026-11-07 [К]',
                  scope='numeric candidates; semantics need a write test',
                  blocks={})
    print('=== geometry-value hits in read-before-stop blocks ===')
    for name in ('before-stop-before_stop_0x20064000.bin',
                 'before-stop-before_stop_0x2006a000.bin',
                 'before-stop-before_stop_0x2006c000.bin'):
        da = (A / name).read_bytes()
        db = (B / name).read_bytes()
        base = int(name.rsplit('_', 1)[1][:-4], 16)
        ha = [(a, t, v) for a, t, v in find_values(da, base)]
        hb = [(a, t, v) for a, t, v in find_values(db, base)]
        result['blocks'][name] = dict(_4k=ha, _1080p=hb)
        print(name)
        print('  4K   :', ha[:24])
        print('  1080p:', hb[:24])
        # word diffs where a geometry value appears on either side
        diffs = []
        for i in range(0, min(len(da), len(db)) - 3, 4):
            wa = struct.unpack_from('<I', da, i)[0]
            wb = struct.unpack_from('<I', db, i)[0]
            if wa != wb and (wa in VALUES or wb in VALUES or
                             (wa & 0xffff) in VALUES or (wb & 0xffff) in VALUES or
                             (wa >> 16) in VALUES or (wb >> 16) in VALUES):
                diffs.append((hex(base + i), hex(wa), hex(wb)))
        result['blocks'][name]['geometry_diffs'] = diffs
        print('  diffs with geometry on a side:', diffs[:16])

    print()
    print('=== pool table 0xc1f1dbe4 (П5 sizing) ===')
    pools = {}
    for label, folder in (('4k', A), ('1080p', B)):
        d = (folder / 'before-stop-before_stop_0xc1f1dbe4.bin').read_bytes()
        entries = {}
        for pid in range(0x1450 // 0x68):
            rec = d[pid * 0x68:(pid + 1) * 0x68]
            if len(rec) < 0x44:
                break
            w = struct.unpack_from('<13I', rec, 0)
            if any(w[1:6]):
                entries[hex(pid)] = dict(base=hex(w[1]), pool_bytes=hex(w[2]),
                                         slot_bytes=hex(w[3]), count=w[5],
                                         in_use=w[11] if len(w) > 11 else None)
        pools[label] = entries
    result['pools'] = pools
    common = set(pools['4k']) & set(pools['1080p'])
    for pid in sorted(common, key=lambda x: int(x, 16)):
        a, b = pools['4k'][pid], pools['1080p'][pid]
        if a != b:
            print('pool', pid, 'differs:', a, 'vs', b)
    for pid, e in pools['4k'].items():
        print('4K pool', pid, e)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1) + '\n', encoding='utf8')
    print('report:', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
