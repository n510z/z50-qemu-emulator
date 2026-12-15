import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn.arm_const import *
m = CoMcu(); m.boot()
seen = []
orig_start = m.uc.emu_start
def es(begin, until, timeout=0, count=0):
    x = m.uc.reg_read(UC_ARM_REG_XPSR)
    if x & 0x0600FC00 and len(seen) < 30: seen.append(('pre', m.ms, hex(begin), hex(x), m.in_irq))
    try:
        orig_start(begin, until, timeout, count)
    finally:
        x = m.uc.reg_read(UC_ARM_REG_XPSR)
        if x & 0x0600FC00 and len(seen) < 30: seen.append(('post', m.ms, hex(m.uc.reg_read(UC_ARM_REG_PC)), hex(x), m.in_irq))
m.uc.emu_start = es
try:
    for ms in range(300):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('FAULT ms', m.ms)
for s in seen: print(s)
