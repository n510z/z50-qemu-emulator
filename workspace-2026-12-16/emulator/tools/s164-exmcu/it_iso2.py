from unicorn import *
from unicorn.arm_const import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, fw[:0x80000])
uc.mem_map(0x20000000, 0x20000)
log=[]
uc.hook_add(UC_HOOK_CODE, lambda u,a,s,d: log.append(a), begin=0x08020570, end=0x0802057a)
for r0 in (0x200139fa, 0x20013a6f, 0x200139fb, 0x200139f9):
    log.clear()
    uc.reg_write(UC_ARM_REG_SP, 0x200011e0)
    uc.reg_write(UC_ARM_REG_R0, r0); uc.reg_write(UC_ARM_REG_R1, 0x75)
    uc.reg_write(UC_ARM_REG_LR, 0x08000101)
    try: uc.emu_start(0x0802052f, 0x08000100, count=2000)
    except UcError as e: print('err', e)
    print(hex(r0), 'pc %x sp %x xpsr %x' % (uc.reg_read(UC_ARM_REG_PC), uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_XPSR)), [hex(a) for a in log])
