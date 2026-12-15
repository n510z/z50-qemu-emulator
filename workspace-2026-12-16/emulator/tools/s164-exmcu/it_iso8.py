from unicorn import *
from unicorn.arm_const import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
def trial(name, setup, seq=(0x200139fa, 0x20013a6f)):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
    uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, fw[:0x80000]); uc.mem_map(0x20000000, 0x20000)
    setup(uc)
    out = []
    for r0 in seq:
        uc.reg_write(UC_ARM_REG_SP, 0x200011e0); uc.reg_write(UC_ARM_REG_R0, r0); uc.reg_write(UC_ARM_REG_R1, 0x75)
        uc.reg_write(UC_ARM_REG_LR, 0x08000101); uc.mem_write(0x200011d8, b'\x07\0\0\0' * 4)
        try:
            uc.emu_start(0x0802052f, 0x08000100, count=5000); out.append('ok' if uc.reg_read(UC_ARM_REG_PC) == 0x08000100 and uc.reg_read(UC_ARM_REG_SP) == 0x200011e0 else 'BAD pc %x' % uc.reg_read(UC_ARM_REG_PC))
        except UcError as e:
            out.append('ERR %s pc %x' % (e, uc.reg_read(UC_ARM_REG_PC)))
    print(name, out)
trial('none', lambda uc: None)
trial('code-all', lambda uc: uc.hook_add(UC_HOOK_CODE, lambda *a: None))
trial('block-all', lambda uc: uc.hook_add(UC_HOOK_BLOCK, lambda *a: None))
trial('code+block', lambda uc: (uc.hook_add(UC_HOOK_CODE, lambda *a: None), uc.hook_add(UC_HOOK_BLOCK, lambda *a: None)))
trial('code-range', lambda uc: uc.hook_add(UC_HOOK_CODE, lambda *a: None, begin=0x0802052e, end=0x080205c0))
trial('single-2nd', lambda uc: None, seq=(0x20013a6f,))
trial('code-all-2nd', lambda uc: uc.hook_add(UC_HOOK_CODE, lambda *a: None), seq=(0x20013a6f,))
