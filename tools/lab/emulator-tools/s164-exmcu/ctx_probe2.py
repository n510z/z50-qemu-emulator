import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import *
from unicorn.arm_const import *
m = CoMcu(); m.boot()
mode = sys.argv[1]
def h(uc, a, s, d):
    if mode == 'flush': uc.ctl_flush_tb()
    elif mode == 'remove': uc.ctl_remove_cache(0x08020500, 0x080205c0)
m.uc.hook_add(UC_HOOK_CODE, h, begin=0x0803232c, end=0x0803232c)
try:
    for ms in range(300):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
    print(mode, 'OK')
except Exception as e:
    print(mode, 'FAULT ms', m.ms)
