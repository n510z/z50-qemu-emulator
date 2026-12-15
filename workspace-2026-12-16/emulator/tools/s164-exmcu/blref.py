import sys
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
tgt_lo, tgt_hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
base = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x08000000   # address the code is run at for region
for o in range(0, 0x80000-4, 2):
    h1 = fw[o] | fw[o+1]<<8; h2 = fw[o+2] | fw[o+3]<<8
    if (h1 & 0xF800) == 0xF000 and (h2 & 0xD000) in (0xD000, 0xC000):
        s = (h1 >> 10) & 1; j1 = (h2 >> 13) & 1; j2 = (h2 >> 11) & 1
        i1 = 1 - (j1 ^ s); i2 = 1 - (j2 ^ s)
        imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
        if s: imm -= 1 << 25
        t = 0x08000000 + o + 4 + imm
        if tgt_lo <= t < tgt_hi: print('bl at %08x -> %08x' % (0x08000000+o, t))
