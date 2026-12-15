import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ex_mcu
from ex_mcu import CoMcu, synthetic_call
from unicorn.arm_const import *
m = CoMcu(); m.boot()
orig = m._slice
stops = []
def sl(count):
    orig(count)
    x = m.uc.reg_read(UC_ARM_REG_XPSR)
    it = ((x >> 25) & 3) | (((x >> 10) & 0x3F) << 2)
    if it or 0x0802052e <= m.pc() < 0x080205c0 or 0x0803231c <= m.pc() < 0x08032340:
        stops.append((m.ms, hex(m.pc()), hex(x)))
m._slice = sl
try:
    for ms in range(400):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('fault', str(e)[:120])
print('slice stops inside IT:', len(stops), stops[-10:])
