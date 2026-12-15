import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call, _regs
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import *
m = CoMcu(); m.boot()
R = _regs() + [UC_ARM_REG_CONTROL]
names = 'r0 r1 r2 r3 r4 r5 r6 r7 r8 r9 r10 r11 r12 sp lr xpsr basepri primask msp psp control'.split()
st = {'snap': None}
bad = []
orig_start = m.uc.emu_start
def es(begin, until, timeout=0, count=0):
    st['snap'] = [m.uc.reg_read(r) for r in R]
    orig_start(begin, until, timeout, count)
def bh(uc, a, s, d):
    if st['snap'] is not None:
        now = [uc.reg_read(r) for r in R]
        diff = [(n, hex(x), hex(y)) for n, x, y in zip(names, st['snap'], now) if x != y and n not in ('xpsr',)]
        if diff and len(bad) < 30: bad.append((m.ms, hex(a), diff))
        st['snap'] = None
m.uc.emu_start = es
m.uc.hook_add(UC_HOOK_BLOCK, bh)
try:
    for ms in range(300):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('FAULT ms', m.ms)
for b in bad[-15:]: print(b)
