"""Every Thumb branch encoding (T1..T4, bl/blx, cbz) at any halfword offset that lands on a target."""
import sys, struct
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
targets = {int(a, 16) & ~1 for a in sys.argv[1:]}
def sx(v, bits): return v - (1 << bits) if v & (1 << (bits - 1)) else v
for off in range(0, END - BASE - 4, 2):
    pc = BASE + off + 4
    h1, h2 = struct.unpack_from('<HH', B, off)
    found = []
    if (h1 & 0xf000) == 0xd000 and (h1 >> 8) & 0xf < 0xe: found.append(('b<c>', pc + sx(h1 & 0xff, 8) * 2))
    if (h1 & 0xf800) == 0xe000: found.append(('b', pc + sx(h1 & 0x7ff, 11) * 2))
    if (h1 & 0xf500) == 0xb100: found.append(('cbz', pc + (((h1 >> 9) & 1) << 6 | ((h1 >> 3) & 0x1f) << 1)))
    if (h1 & 0xf800) == 0xf000 and (h2 & 0xc000) == 0x8000 and (h2 & 0x1000) == 0:
        s = (h1 >> 10) & 1; imm = s << 20 | ((h2 >> 11) & 1) << 19 | ((h2 >> 13) & 1) << 18 | (h1 & 0x3f) << 12 | (h2 & 0x7ff) << 1
        found.append(('b<c>.w', pc + sx(imm, 21)))
    if (h1 & 0xf800) == 0xf000 and (h2 & 0xc000) == 0xc000 or (h1 & 0xf800) == 0xf000 and (h2 & 0xd000) == 0x9000:
        s = (h1 >> 10) & 1; i1 = 1 - (((h2 >> 13) & 1) ^ s); i2 = 1 - (((h2 >> 11) & 1) ^ s)
        imm = sx(s << 24 | i1 << 23 | i2 << 22 | (h1 & 0x3ff) << 12 | (h2 & 0x7ff) << 1, 25)
        dst = (pc & ~3) + imm if (h2 & 0x5000) == 0x4000 else pc + imm
        found.append(('bl/b.w', dst))
    for k, d in found:
        if d in targets: print(f'{k}@{BASE + off:x} -> {d:#x}')
