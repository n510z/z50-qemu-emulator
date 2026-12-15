from unicorn import *
from unicorn.arm_const import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, fw[:0x80000]); uc.mem_map(0x20000000, 0x20000)
st = {'arm': False}
def bh(u, a, s, d):
    if a == 0x08020576 and st['arm']:
        st['arm'] = False; u.emu_stop()
uc.hook_add(UC_HOOK_BLOCK, bh)
uc.hook_add(UC_HOOK_CODE, lambda *a: None, begin=0x0803232c, end=0x0803232e)
for r0, arm in ((0x200139fa, False), (0x200139fa, False), (0x20013a6f, True), (0x200139fa, True)):
    st['arm'] = arm
    uc.reg_write(UC_ARM_REG_SP, 0x200011e0); uc.reg_write(UC_ARM_REG_R0, r0); uc.reg_write(UC_ARM_REG_R1, 0x75)
    uc.reg_write(UC_ARM_REG_LR, 0x08000101)
    uc.emu_start(0x0802052f, 0x08000100, count=2000)
    print(hex(r0), arm, 'pc %x sp %x' % (uc.reg_read(UC_ARM_REG_PC), uc.reg_read(UC_ARM_REG_SP)))
