from unicorn import *
from unicorn.arm_const import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, fw[:0x80000]); uc.mem_map(0x20000000, 0x20000)
src = bytes(range(256))
def go(stop):
    uc.mem_write(0x20002000, src); uc.mem_write(0x20003000, b'\0' * 256)
    uc.reg_write(UC_ARM_REG_SP, 0x200011e0); uc.reg_write(UC_ARM_REG_R0, 0x20003000); uc.reg_write(UC_ARM_REG_R1, 0x20002000)
    uc.reg_write(UC_ARM_REG_R2, 0x48); uc.reg_write(UC_ARM_REG_LR, 0x08000101)
    if stop:
        uc.emu_start(0x080204bb, 0x08000100, count=stop)
        pc = uc.reg_read(UC_ARM_REG_PC)
        if pc != 0x08000100:
            uc.emu_start(pc | 1, 0x08000100, count=5000)
    else:
        pc = 0; uc.emu_start(0x080204bb, 0x08000100, count=5000)
    out = bytes(uc.mem_read(0x20003000, 0x50))
    return hex(pc), out == src[:0x48] + b'\0' * 8, hex(uc.reg_read(UC_ARM_REG_SP)), hex(uc.reg_read(UC_ARM_REG_PC))
for s in range(0, 16): print(s, go(s))
