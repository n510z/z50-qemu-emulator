"""Find 'ldr rX,[rY,#off]' followed within 3 instrs by 'blx rX' in a Thumb range: zslotcall.py lo hi off..."""
import sys, capstone
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
offs = {int(x, 16) for x in sys.argv[3:]}
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB); md.skipdata = True
seen = set()
for start in (lo, lo + 2):
    ins = list(md.disasm(B[start - BASE:hi - BASE], start))
    for k, i in enumerate(ins):
        if not i.mnemonic.startswith('ldr') or '#0x' not in i.op_str or '[pc' in i.op_str:
            continue
        try:
            off = int(i.op_str.split('#')[-1].rstrip(']!'), 16)
        except ValueError:
            continue
        if off not in offs:
            continue
        reg = i.op_str.split(',')[0]
        for j in ins[k + 1:k + 4]:
            if j.mnemonic == 'blx' and j.op_str == reg and i.address not in seen:
                seen.add(i.address)
                print(f'{i.address:x}: {i.mnemonic} {i.op_str} -> {j.address:x} blx {reg}')
