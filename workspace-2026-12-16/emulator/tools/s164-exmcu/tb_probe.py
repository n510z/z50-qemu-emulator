import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import *
from unicorn.arm_const import *
m = CoMcu(); m.boot()
blocks = {}
def bh(uc, a, s, d):
    k = (a, s)
    if k not in blocks: blocks[k] = (m.ms, uc.reg_read(UC_ARM_REG_LR))
m.uc.hook_add(UC_HOOK_BLOCK, bh, begin=0x08020520, end=0x080205c0)
try:
    for ms in range(300):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('FAULT ms', m.ms)
for (a, s), (ms, lr) in sorted(blocks.items()): print('%08x size %3d first ms %d lr %08x' % (a, s, ms, lr))
