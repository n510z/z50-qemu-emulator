"""Setting id -> property record (table 0x11313a30, 16 B: type, size, ptr) via group table 0x1131e8d0
(28 B per group: +0xc first index, +0xe count). Also prints the address span of all value pointers."""
import sys, struct
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000
w = lambda a: struct.unpack_from('<I', B, a - BASE)[0]
h = lambda a: struct.unpack_from('<H', B, a - BASE)[0]
def rec(sid):
    g, i = sid >> 8, sid & 0xff
    ga = 0x1131e8d0 + g * 28
    if i >= h(ga + 0xe):
        return None
    idx = h(ga + 0xc) + i
    ra = 0x11313a30 + idx * 16
    return idx, B[ra - BASE], w(ra + 4), w(ra + 8)
if sys.argv[1] == 'span':
    ptrs = []
    for g in range(0x40):
        ga = 0x1131e8d0 + g * 28
        for i in range(h(ga + 0xe)):
            r = rec(g << 8 | i)
            if r: ptrs.append((r[3], r[2], g << 8 | i))
    ptrs.sort()
    print(len(ptrs), hex(ptrs[0][0]), hex(ptrs[-1][0] + ptrs[-1][1]))
    import collections
    print(collections.Counter(p >> 16 for p, _, _ in ptrs).most_common(10))
else:
    for a in sys.argv[1:]:
        r = rec(int(a, 16))
        print(a, r and (r[0], r[1], hex(r[2]), hex(r[3])))
