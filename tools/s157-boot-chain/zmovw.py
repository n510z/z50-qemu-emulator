"""All Thumb-2 'movw rd, #imm16' with a given value in WO code: zmovw.py imm [imm...]"""
import sys, struct
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
for v in (int(x, 16) for x in sys.argv[1:]):
    h1 = 0xf240 | ((v >> 11) & 1) << 10 | (v >> 12)
    out = []
    for off in range(0, END - BASE - 4, 2):
        a, b = struct.unpack_from('<HH', B, off)
        if a == h1 and (b & 0x8000) == 0 and ((b >> 12) & 7) == ((v >> 8) & 7) and (b & 0xff) == (v & 0xff):
            out.append(f'{BASE + off:x}:r{(b >> 8) & 0xf}')
    print(hex(v), len(out), ' '.join(out))
