"""Word-aligned occurrences of 32-bit values in WO: zfind.py v1 v2 ...; zfind.py --dump addr n"""
import sys, struct
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000
if sys.argv[1] == '--dump':
    a, n = int(sys.argv[2], 16), int(sys.argv[3])
    for i in range(n):
        print(f'{a + 4 * i:08x}: {struct.unpack_from("<I", B, a + 4 * i - BASE)[0]:08x}')
    sys.exit()
for v in sys.argv[1:]:
    pat = struct.pack('<I', int(v, 16))
    hits, i = [], B.find(pat)
    while i >= 0:
        if i % 4 == 0: hits.append(hex(BASE + i))
        i = B.find(pat, i + 1)
    print(v, hits[:20])
