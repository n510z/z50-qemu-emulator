import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import *
from unicorn.arm_const import *
m = CoMcu(); m.boot()
snap = {}
def h(uc, a, s, d):
    if m.ms == 231 and 'ctx' not in snap and uc.reg_read(UC_ARM_REG_R0) == 0x20013a6f:
        snap['ctx'] = uc.context_save()
        snap['ram'] = bytes(uc.mem_read(0x20000000, 0x40000))
        snap['regs'] = {n: uc.reg_read(getattr(sys.modules['unicorn.arm_const'], 'UC_ARM_REG_' + n)) for n in ('R0','R1','R2','R3','R4','SP','LR','PC','XPSR','CONTROL','BASEPRI','PRIMASK')}
m.uc.hook_add(UC_HOOK_CODE, h, begin=0x0803232c, end=0x0803232c)
try:
    for ms in range(240):
        if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        m.run_ms(1)
except Exception as e:
    print('FAULT ms', m.ms)
print({k: hex(v) for k, v in snap['regs'].items()})
raw = snap['ctx'].__dict__ if hasattr(snap['ctx'], '__dict__') else None
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
for variant in ('ctx', 'regs'):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
    uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, bytes(m.uc.mem_read(0x08000000, 0x80000)))
    uc.mem_map(0x20000000, 0x40000); uc.mem_write(0x20000000, snap['ram'])
    if variant == 'ctx':
        uc.context_restore(snap['ctx'])
    else:
        for n, v in snap['regs'].items():
            if n in ('PC', 'CONTROL'): continue
            uc.reg_write(getattr(sys.modules['unicorn.arm_const'], 'UC_ARM_REG_' + n), v)
    try:
        uc.emu_start(0x0803232d, 0x08032330, count=3000)
        print(variant, 'pc %x sp %x' % (uc.reg_read(UC_ARM_REG_PC), uc.reg_read(UC_ARM_REG_SP)))
    except UcError as e:
        print(variant, 'ERR', e, 'pc %x' % uc.reg_read(UC_ARM_REG_PC))
