"""Literal words in the stock EG in a given range, with the function (INDEX.csv) that holds each."""
import bisect
import csv
import struct
import sys

BASE = 0x10020000
d = open(r'Z:\proshivka\emulator\firmware\extracted\z50-eg-stock.bin', 'rb').read()
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
rows = sorted((int(r['addr'], 16), int(r['size'] or 0), r['name'], r['module'])
              for r in csv.DictReader(open(r'Z:\proshivka\firewere\firmware\INDEX.csv', encoding='utf8')))
starts = [r[0] for r in rows]
for off in range(0, len(d) - 3, 2):
    v = struct.unpack_from('<I', d, off)[0]
    if lo <= v <= hi:
        at = BASE + off
        i = bisect.bisect_right(starts, at) - 1
        f = rows[i]
        inside = f[0] <= at < f[0] + f[1] + 0x40
        print(hex(at), hex(v), f'{f[0]:x} {f[2]} {f[3]}' if inside else '(data)')
