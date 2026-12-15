"""All literal users of ctx 0xc18bea74 in WO and every store/load of +0x28/+0x30/+0x08/+0x00 by that register
within 0x200 bytes (register reloads stop the scan)."""
import struct, re, capstone
B = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read(); BASE = 0x10020000; END = 0x10560000
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB); md.skipdata = True
import sys; CTX = int(sys.argv[1], 16)
lits = [BASE + m.start() for m in re.finditer(re.escape(struct.pack('<I', CTX)), B[:END - BASE]) if m.start() % 4 == 0]
print('literals', [hex(x) for x in lits])
seen = set()
for lit in lits:
    for s0 in range(lit - 0x1000, lit - 0xff0, 2):
        for i in md.disasm(B[s0 - BASE:lit - BASE], s0):
            if not (i.mnemonic.startswith('ldr') and '[pc' in i.op_str):
                continue
            off = int(i.op_str.split('#')[-1].rstrip(']'), 16)
            if ((i.address + 4) & ~3) + off != lit or i.address in seen:
                continue
            seen.add(i.address)
            reg = i.op_str.split(',')[0]
            out = []
            for j in md.disasm(B[i.address - BASE + i.size:i.address - BASE + 0x200], i.address + i.size):
                if f'[{reg}, #0x' in j.op_str or f'[{reg}]' in j.op_str:
                    out.append(f'{j.address:x} {j.mnemonic} {j.op_str}')
                if j.op_str.split(',')[0] == reg and not j.mnemonic.startswith(('str', 'cmp', 'tst', 'push', 'cb')):
                    break
            print(f'{i.address:x} -> {reg}:', '; '.join(out))
