import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
m = CoMcu(); m.boot()
log = []
def h(uc, a, s, d):
    if m.ms >= 231:
        log.append((a, s, uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_XPSR)))
        del log[:-3000]
m.uc.hook_add(UC_HOOK_CODE, h)
try:
    for ms in range(300):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('FAULT ms', m.ms)
import pickle; pickle.dump(log, open(r'C:/Users/admin/AppData/Local/Temp/claude/d033d0dd1ef5f015/f9bd28ef-d714-45fb-8293-e4b9dc4f14bd/scratchpad/trace231.pkl', 'wb'))
# find IT instructions and check the next executed addresses
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
from capstone import *
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
def ins(a):
    o = a - 0x08000000
    if not (0 <= o < 0x80000): return None
    return next(md.disasm(fw[o:o+4], a), None)
# report places where consecutive executed addresses skip over an instruction not explained by branches/IT
odd = []
for (a, s, sp, x), (b, *_ ) in zip(log, log[1:]):
    i = ins(a)
    if i is None: continue
    if b != a + i.size and not (i.mnemonic.startswith(('b', 'c', 'pop', 'ldm', 'it', 'tb', 'mov', 'ldr', 'add', 'sub', 'svc'))):
        odd.append((hex(a), i.mnemonic, i.op_str, hex(b)))
print('odd', odd[-20:])
print('last 30:')
for a, s, sp, x in log[-30:]:
    i = ins(a); print('%08x %-8s %-28s sp %08x xpsr %08x' % (a, i.mnemonic if i else '?', i.op_str if i else '', sp, x))
