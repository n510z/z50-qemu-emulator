"""Find adr/addw/subw pc computations (Thumb) in a range that yield one of the target addresses (+-1)."""
import sys, capstone
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
targets = {int(a, 16) & ~1 for a in sys.argv[3:]}
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB); md.skipdata = True
for start in (lo, lo + 2):
    for i in md.disasm(B[start - BASE:hi - BASE], start):
        if 'pc, #' not in i.op_str or i.mnemonic not in ('adr', 'adr.w', 'addw', 'subw', 'add.w', 'sub.w'):
            continue
        imm = int(i.op_str.split('#')[-1], 16)
        base = (i.address + 4) & ~3
        val = base - imm if i.mnemonic.startswith('sub') else base + imm
        if val & ~1 in targets:
            print(f'{i.address:x}: {i.mnemonic} {i.op_str} -> {val:#x}')
