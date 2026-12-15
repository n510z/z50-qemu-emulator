# SPDX-License-Identifier: GPL-3.0-or-later
"""Does the Z50 EG contain the Nikon service-mode PTP channel found in Z6/Z7 C3.80?

NikonUnlock (summershrimp, Z6/Z7 C3.80, EXPEED 6) uses undocumented operations
0x94FD (no data), 0x94FE (data to camera), 0x94FF (data from camera), each taking a
sub-command plus four u32 arguments, with sub-commands 0xF001 enter service mode,
0xF002 exit, 0xF02D read config, 0xF02E write config, 0xF030 commit, 0xF006 region,
0xC101/0xC102 and 0xC051/0xC052 RAW flags, magic 0x548B3FBA.
These are NOT advertised in DeviceInfo, so their presence must be read from code.
Searches every EG for each value as a movw/movw+movt immediate and as a literal word
or halfword, and reports the containing function from the atlas when available.
Usage: python tools/find_service_ops.py [--firmware EG ...]
"""
import argparse
import sqlite3
import struct
from pathlib import Path

import build_z50 as b

VALUES = {
    0x94fd: 'op internal (no data)', 0x94fe: 'op internal (write)', 0x94ff: 'op internal (read)',
    0xf001: 'enter service mode', 0xf002: 'exit service mode', 0xf02d: 'read config item8',
    0xf02e: 'write config', 0xf030: 'commit config', 0xf006: 'read region',
    0xc101: 'raw authorized?', 0xc102: 'stage raw', 0xc051: 'raw status?', 0xc052: 'set raw status',
    0x548b3fba: 'magic', 0x1fffc: 'item8 size',
}
IMAGES = {'Z50': 'firmware/extracted/z50-eg-stock.bin', 'Z30': 'firmware/extracted/z30-eg-stock.bin',
          'Z6': 'firmware/extracted/z6-eg-stock.bin', 'Z7': 'firmware/extracted/z7-eg-stock.bin'}


def movw_sites(img, value):
    """Thumb movw rD,#imm16 encoding: f2 4x xx xx with the immediate split as in ARMv7-M."""
    if value > 0xffff:
        return []
    out = []
    for i in range(0, len(img) - 4, 2):
        hw1, hw2 = struct.unpack_from('<2H', img, i)
        if (hw1 & 0xfbf0) != 0xf240:
            continue
        imm = ((hw1 & 0xf) << 12) | ((hw1 >> 10 & 1) << 11) | ((hw2 >> 12 & 7) << 8) | (hw2 & 0xff)
        if imm == value:
            out.append(b.BASE + i)
    return out


def literal_sites(img, value):
    out = []
    pack = struct.pack('<I', value)
    start = 0
    while True:
        i = img.find(pack, start)
        if i < 0:
            break
        if i % 2 == 0:
            out.append(b.BASE + i)
        start = i + 1
    return out


def atlas_for(sha12):
    path = b.ROOT/'reports/eg-atlas'/f'{sha12}.sqlite'
    if not path.exists():
        return None
    db = sqlite3.connect(path)
    # The atlas stores entries only; treat each function as reaching the next entry.
    starts = [r[0] for r in db.execute('select addr from functions order by addr')]
    sizes = {a: (starts[i+1] - a if i + 1 < len(starts) else 2) for i, a in enumerate(starts)}
    return starts, sizes


def owner(atlas, addr):
    if not atlas:
        return ''
    import bisect
    starts, sizes = atlas
    i = bisect.bisect_right(starts, addr) - 1
    if i >= 0 and starts[i] <= addr < starts[i] + max(sizes[starts[i]], 2):
        return f' in {starts[i]:#x}'
    return ''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', nargs='*')
    a = p.parse_args()
    targets = {Path(f).stem: f for f in a.firmware} if a.firmware else IMAGES
    for name, rel in targets.items():
        path = Path(rel) if Path(rel).is_absolute() else b.ROOT/rel
        img = path.read_bytes()
        atlas = atlas_for(b.sha(img)[:12])
        print(f'== {name} {path.name} atlas={"yes" if atlas else "no"}')
        for value, note in VALUES.items():
            mv = movw_sites(img, value)
            lit = literal_sites(img, value)
            if not mv and not lit:
                continue
            parts = []
            if mv:
                parts.append('movw ' + ' '.join(f'{x:#x}{owner(atlas, x)}' for x in mv[:6]))
            if lit:
                parts.append(f'lit x{len(lit)} ' + ' '.join(f'{x:#x}' for x in lit[:6]))
            print(f'  {value:#06x} {note:<24} ' + ' | '.join(parts))


if __name__ == '__main__':
    main()
