import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
chunk = int(sys.argv[1])
m = CoMcu(); m.boot()
try:
    for ms in range(300):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1, chunk=chunk)
    print(chunk, 'OK')
except Exception as e:
    print(chunk, 'FAULT ms', m.ms, str(e)[:60])
