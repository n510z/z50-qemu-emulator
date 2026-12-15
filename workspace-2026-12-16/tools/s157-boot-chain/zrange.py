"""Word-aligned literals in WO code (0x10020000..0x10560000) whose value lies in [lo, hi)."""
import sys, struct
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
from collections import Counter
c = Counter()
where = {}
for off in range(0, END - BASE, 4):
    v = struct.unpack_from('<I', B, off)[0]
    if lo <= v < hi:
        c[v] += 1
        where.setdefault(v, []).append(hex(BASE + off))
for v, n in sorted(c.items()):
    print(hex(v), n, ' '.join(where[v][:6]))
