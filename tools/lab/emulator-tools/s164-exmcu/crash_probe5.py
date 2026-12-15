import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
m = CoMcu(); m.boot()
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
base = bytes(m.uc.mem_read(0x08000000, 0x80000))
fl = []
m.uc.hook_add(UC_HOOK_MEM_WRITE, lambda u, acc, a, s, v, d: fl.append((m.ms, hex(a), s, hex(v), hex(u.reg_read(UC_ARM_REG_PC)))) if len(fl) < 50 else None, begin=0x08000000, end=0x0807FFFF)
try:
    for ms in range(400):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('fault ms', m.ms)
now = bytes(m.uc.mem_read(0x08000000, 0x80000))
print('flash writes', fl[:20])
print('changed', [hex(0x08000000 + i) for i in range(0, 0x80000, 2) if now[i:i+2] != base[i:i+2]][:20])
