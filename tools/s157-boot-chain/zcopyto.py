"""Functions that load a literal in [lo,hi) and call a copy routine (memcpy 0x10172fb4 / 0x10172fb0 /
0x1017306c / 0x10414a24) within 0x40 bytes after the load."""
import sys, struct, capstone
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
COPY = {0x10172fb4, 0x10172fb0, 0x1017306c, 0x10414a24, 0x10172fa8}
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
lits = {BASE + o: struct.unpack_from('<I', B, o)[0] for o in range(0, END - BASE, 4)
        if lo <= struct.unpack_from('<I', B, o)[0] < hi}
seen = set()
for lit, val in lits.items():
    for s0 in range(lit - 0x1000, lit, 2):
        h = struct.unpack_from('<H', B, s0 - BASE)[0]
        # ldr rX,[pc,#imm8*4] (T1)
        if (h & 0xf800) == 0x4800 and ((s0 + 4) & ~3) + (h & 0xff) * 4 == lit:
            pass
        elif (h & 0xff7f) == 0xf85f and s0 + 2 < lit:   # ldr.w rX,[pc,#imm] (T2)
            h2 = struct.unpack_from('<H', B, s0 + 2 - BASE)[0]
            imm = h2 & 0xfff
            if ((s0 + 4) & ~3) + (imm if h & 0x80 else -imm) != lit:
                continue
        else:
            continue
        if s0 in seen:
            continue
        seen.add(s0)
        for i in md.disasm(B[s0 - BASE:s0 - BASE + 0x40], s0):
            if i.mnemonic in ('bl', 'blx') and i.op_str.startswith('#'):
                t = int(i.op_str[1:], 16)
                if t in COPY:
                    print(f'{s0:x}: lit {val:#x} -> {i.mnemonic} {t:#x} at {i.address:x}')
