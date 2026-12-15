# SPDX-License-Identifier: GPL-3.0-or-later
"""Dump the Nikon PTP operation / service sub-command tables (0x1c-byte records).

find_service_ops.py showed that 0x94FD/0x94FE/0x94FF appear as u32 literals spaced 0x1c
apart (Z50 0x11387fe0, Z30 0x115ce1f4, Z6 0x1154a234, Z7 0x115468bc) and that the service
sub-commands 0xF006/0xF02D/0xF02E/0xF030 form a second such table (Z50 0x1138a1e0..).
This walks each table forwards and backwards from a seed while the first word still looks
like a code, prints every record word, and marks Thumb code pointers (candidate handlers)
and scatter-mapped RAM pointers.
Usage: python tools/dump_ptp_optable.py [--firmware EG] [--seed 0x11387fe0] [--records N]
"""
import argparse
import struct

import build_z50 as b

REC = 0x1c
CODE_RANGES = ((0x10020000, 0x10560000), (0x119e0000, 0x11c00000))


def is_code(p):
    return p & 1 and any(lo <= p < hi for lo, hi in CODE_RANGES)


def plausible_code(v):
    return 0x1000 <= v <= 0x1fff or 0x9000 <= v <= 0x9fff or 0xc000 <= v <= 0xcfff or 0xf000 <= v <= 0xffff


def words(img, addr):
    off = addr - b.BASE
    if off < 0 or off + REC > len(img):
        return None
    return struct.unpack_from('<7I', img, off)


def walk(img, seed):
    """Return the contiguous run of records whose first word is a plausible code."""
    first = seed
    while True:
        w = words(img, first - REC)
        if not w or not plausible_code(w[0]):
            break
        first -= REC
    rows = []
    addr = first
    while True:
        w = words(img, addr)
        if not w or not plausible_code(w[0]):
            break
        rows.append((addr, w))
        addr += REC
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', default='firmware/extracted/z50-eg-stock.bin')
    p.add_argument('--seed', type=lambda x: int(x, 0), action='append',
                   help='any address inside a record; default: the Z50 tables')
    p.add_argument('--records', type=int, default=0, help='limit printed records')
    a = p.parse_args()
    img = (b.ROOT/a.firmware).read_bytes() if not a.firmware.startswith(('C:', '/')) else open(a.firmware, 'rb').read()
    seeds = a.seed or [0x11387fe0, 0x1138a1e0]
    for seed in seeds:
        rows = walk(img, seed)
        print(f'== table containing {seed:#x}: {len(rows)} records of {REC:#x} bytes '
              f'({rows[0][0]:#x}..{rows[-1][0]+REC:#x})' if rows else f'== {seed:#x}: no table')
        for addr, w in (rows[:a.records] if a.records else rows):
            marks = []
            for i, v in enumerate(w[1:], start=1):
                if is_code(v):
                    marks.append(f'+{i*4:#x}=code {v & ~1:#x}')
                elif 0xc0000000 <= v < 0xd0000000:
                    marks.append(f'+{i*4:#x}=ram {v:#x}')
            print(f'  {addr:#x} code {w[0]:#06x} ' + ' '.join(f'{x:08x}' for x in w[1:])
                  + ('   ' + ', '.join(marks) if marks else ''))


if __name__ == '__main__':
    main()
