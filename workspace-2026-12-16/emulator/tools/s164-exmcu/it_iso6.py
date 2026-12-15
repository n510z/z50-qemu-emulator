from unicorn import *
from unicorn.arm_const import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, fw[:0x80000]); uc.mem_map(0x20000000, 0x20000)
# run memclr(0x20013a6f) but stop with count landing right after 'it ge' (0802054e) and resume
for stop_after in range(8, 14):
    uc.reg_write(UC_ARM_REG_SP, 0x200011e0); uc.reg_write(UC_ARM_REG_R0, 0x20013a6f); uc.reg_write(UC_ARM_REG_R1, 0x75)
    uc.reg_write(UC_ARM_REG_LR, 0x08000101)
    uc.emu_start(0x0802052f, 0x08000100, count=stop_after)
    pc = uc.reg_read(UC_ARM_REG_PC); x = uc.reg_read(UC_ARM_REG_XPSR)
    uc.emu_start(pc | 1, 0x08000100, count=2000)
    print(stop_after, 'stopped at %x xpsr %08x -> end pc %x sp %x' % (pc, x, uc.reg_read(UC_ARM_REG_PC), uc.reg_read(UC_ARM_REG_SP)))
