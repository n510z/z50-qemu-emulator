"""S165: per-instruction trace near the post-POWER-ON crash in memclr (0x08020572..)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
m = CoMcu()
m.boot()
log = []
def h(uc, addr, size, ud):
    if addr in (0x0803231c, 0x08032322, 0x08032326, 0x0803232c, 0x08020572, 0x08020576, 0x08020578, 0x0802059e):
        log.append('%d %08x sp %08x lr %08x r0 %08x r1 %08x ctrl %x irq %s' % (m.ms, addr, uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_LR),
                   uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_CONTROL), m.in_irq))
        del log[:-60]
m.uc.hook_add(UC_HOOK_CODE, h, begin=0x08020570, end=0x0802059f)
m.uc.hook_add(UC_HOOK_CODE, h, begin=0x0803231c, end=0x0803232e)
try:
    for ms in range(400):
        if ms == 200:
            synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print(str(e)[:300])
print('\n'.join(log[-40:]))
