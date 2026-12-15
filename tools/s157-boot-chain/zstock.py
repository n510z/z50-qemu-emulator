"""Show N Thumb instructions before each address (argument bits get loaded right before bl), with literals."""
import sys, struct, capstone
B = open(r'Z:/proshivka/emulator/firmware/extracted/z50-eg-stock.bin', 'rb').read(); BASE = 0x10020000
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
for arg in sys.argv[1:]:
    a, back, fwd = arg.split(':'); a = int(a, 16); back = int(back); fwd = int(fwd)
    for i in md.disasm(B[a - back - BASE:a + fwd - BASE], a - back):
        s = f'{i.address:x}: {i.mnemonic} {i.op_str}'
        if i.mnemonic.startswith('ldr') and '[pc' in i.op_str:
            off = int(i.op_str.split('#')[-1].rstrip(']'), 16)
            s += f'  ; ={struct.unpack_from("<I", B, ((i.address + 4) & ~3) + off - BASE)[0]:#x}'
        print(s)
    print('-' * 40)
