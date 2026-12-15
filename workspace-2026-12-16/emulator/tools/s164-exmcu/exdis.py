import sys, struct
from capstone import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi', 'rb').read()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
def dis(a, n):
    off = a - 0x08000000
    for i in md.disasm(fw[off:off + n], a):
        extra = ''
        if i.mnemonic.startswith('ldr') and '[pc, #' in i.op_str:
            imm = int(i.op_str.split('#')[-1].rstrip(']'), 16); la = ((i.address + 4) & ~3) + imm
            extra = '  ; =0x%08x' % struct.unpack_from('<I', fw, la - 0x08000000)[0]
        print('%08x %-7s %s%s' % (i.address, i.mnemonic, i.op_str, extra))
for arg in sys.argv[1:]:
    a, n = arg.split(':'); print('---', a); dis(int(a, 16), int(n, 16))
