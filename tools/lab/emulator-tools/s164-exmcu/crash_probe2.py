import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
m = CoMcu(); m.boot()
log = []; arm = [False]
def h(uc, addr, size, ud):
    if addr == 0x0803232c: arm[0] = True
    if arm[0]:
        log.append('%08x sp %08x r0 %08x r1 %08x ip %08x xpsr %08x' % (addr, uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_R0),
                   uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R12), uc.reg_read(UC_ARM_REG_XPSR)))
        if len(log) > 40: arm[0] = False
m.uc.hook_add(UC_HOOK_CODE, h, begin=0x08020520, end=0x080205c0)
m.uc.hook_add(UC_HOOK_CODE, h, begin=0x0803232c, end=0x0803232e)
try:
    for ms in range(400):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print(str(e)[:100])
print('\n'.join(log))
