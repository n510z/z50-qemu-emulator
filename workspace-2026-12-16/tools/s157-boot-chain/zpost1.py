"""Calls of a target with a constant r1 (mov/movs/movw r1,#imm within 6 instrs before): zpost1.py target imm..."""
import sys, struct, capstone
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
target = int(sys.argv[1], 16) & ~1
want = {int(x, 0) for x in sys.argv[2:]}
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
def sx(v, bits): return v - (1 << bits) if v & (1 << (bits - 1)) else v
for off in range(0, END - BASE - 4, 2):
    h1, h2 = struct.unpack_from('<HH', B, off)
    if (h1 & 0xf800) != 0xf000 or (h2 & 0xd000) not in (0xd000, 0x9000):
        continue
    s = (h1 >> 10) & 1; i1 = 1 - (((h2 >> 13) & 1) ^ s); i2 = 1 - (((h2 >> 11) & 1) ^ s)
    if BASE + off + 4 + sx(s << 24 | i1 << 23 | i2 << 22 | (h1 & 0x3ff) << 12 | (h2 & 0x7ff) << 1, 25) != target:
        continue
    a = BASE + off
    for back in (24, 22):
        prev = list(md.disasm(B[off - back:off], a - back))
        if prev and prev[-1].address + prev[-1].size == a:
            break
    for i in reversed(prev[-6:]):
        if i.op_str.startswith('r1,'):
            if i.mnemonic in ('movs', 'mov.w', 'movw', 'mov') and '#' in i.op_str:
                v = int(i.op_str.split('#')[-1], 0)
                if not want or v in want:
                    print(f'{a:x}: r1={v:#x}')
            break
