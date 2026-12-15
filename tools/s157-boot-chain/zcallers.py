"""Callers (bl/blx/b.w) of Thumb targets in WO, plus literal pointers (target|1) in the image."""
import sys, struct, capstone
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
targets = {int(a, 16) & ~1 for a in sys.argv[1:]}
hits = {t: [] for t in targets}
code = B[:END - BASE]
for off in range(0, len(code) - 4, 2):
    h1, h2 = struct.unpack_from('<HH', code, off)
    if (h1 & 0xf800) != 0xf000 or (h2 & 0xc000) != 0xc000:
        continue
    s = (h1 >> 10) & 1; imm10 = h1 & 0x3ff; j1 = (h2 >> 13) & 1; j2 = (h2 >> 11) & 1; imm11 = h2 & 0x7ff
    i1 = 1 - (j1 ^ s); i2 = 1 - (j2 ^ s)
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | (imm10 << 12) | (imm11 << 1)
    if s: imm -= 1 << 25
    pc = BASE + off + 4
    kind = h2 & 0x5000
    if kind == 0x5000: dst = pc + imm; k = 'bl'
    elif kind == 0x4000: dst = (pc & ~3) + imm; k = 'blx'
    elif kind == 0x1000: dst = pc + imm; k = 'b.w'
    else: continue
    if dst in hits: hits[dst].append(f'{k}@{BASE + off:x}')
for t in targets:
    lit = struct.pack('<I', t | 1)
    ptrs = [hex(BASE + i) for i in range(0, len(B) - 3, 4) if B[i:i + 4] == lit]
    print(hex(t), hits[t], 'ptrs', ptrs)
