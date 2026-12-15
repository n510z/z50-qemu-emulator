from unicorn import *
from unicorn.arm_const import *
fw = open(r'Z:/proshivka/emulator/firmware/extracted/ex1630_021000.bi','rb').read()
for model in (None, UC_CPU_ARM_CORTEX_M4):
  for ctrl in (0, 0xd, 0x4):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    if model is not None: uc.ctl_set_cpu_model(model)
    uc.mem_map(0x08000000, 0x80000); uc.mem_write(0x08000000, fw[:0x80000])
    uc.mem_map(0x20000000, 0x20000)
    log=[]
    uc.hook_add(UC_HOOK_CODE, lambda u,a,s,d: log.append(a), begin=0x08020554, end=0x0802057a)
    try: uc.reg_write(UC_ARM_REG_CONTROL, ctrl)
    except Exception as e: print('ctrl', e)
    res=[]
    for r0 in (0x200139fa, 0x20013a6f):
        log.clear()
        uc.reg_write(UC_ARM_REG_SP, 0x200011e0)
        uc.reg_write(UC_ARM_REG_R0, r0); uc.reg_write(UC_ARM_REG_R1, 0x75)
        uc.reg_write(UC_ARM_REG_LR, 0x08000101)
        try: uc.emu_start(0x0802052f, 0x08000100, count=2000)
        except UcError as e: res.append('err %s pc %x' % (e, uc.reg_read(UC_ARM_REG_PC))); continue
        res.append('%x:%s' % (r0, [hex(a) for a in log][:4]))
    print(model, hex(ctrl), res)
