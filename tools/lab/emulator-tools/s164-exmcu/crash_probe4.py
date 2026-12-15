import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
m = CoMcu(); m.boot()
mode = sys.argv[1]
t0 = time.time()
try:
    for ms in range(400):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        if mode == 'flush' and ms >= 200: m.uc.ctl_flush_tb()
        m.run_ms(1)
    print(mode, 'OK 400 ms pc %08x %.0fs' % (m.pc(), time.time() - t0))
except Exception as e:
    print(mode, 'FAULT at ms', m.ms, str(e)[:70])
