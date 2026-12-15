import struct, sys
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
lo, hi = int(sys.argv[1],16), int(sys.argv[2],16)
for o in range(0, len(fw)-3, 2):
    v = struct.unpack_from('<I', fw, o)[0]
    if lo <= v < hi and o % 4 == 0:
        print('%08x: %08x' % (0x08000000+o, v))
