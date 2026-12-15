import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn.arm_const import *
m = CoMcu()
m.uc.reg_write(UC_ARM_REG_SP, 0x20001200)
for r0 in (0x200139fa, 0x20013a6f, 0x20013a6f):
    m.next_pc = 0x08000000
    r, end = synthetic_call(m, 0x0802052e, r0, 0x75)
    print(hex(r0), 'end %x' % end)
