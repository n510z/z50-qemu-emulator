import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn.arm_const import *
m = CoMcu(); m.boot()
inj = []
orig = m.inject_irq
def wrap(force=False):
    pc, sp = m.uc.reg_read(UC_ARM_REG_PC), m.uc.reg_read(UC_ARM_REG_SP)
    pend = list(m.pending_irqs)
    d = orig(force)
    if d and 0x08020520 <= pc < 0x080205c0:
        inj.append((m.ms, hex(pc), hex(sp), pend, m.in_irq))
    return d
m.inject_irq = wrap
try:
    for ms in range(400):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print(str(e)[:80])
print(inj[-10:])
