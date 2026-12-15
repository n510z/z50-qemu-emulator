# SPDX-License-Identifier: GPL-3.0-or-later
"""Report where an unassisted ROM-start attempt stops in CPU-only Unicorn.

This is a missing-platform diagnostic, NOT a camera boot validation.
No MMIO values are invented and no boot branches are bypassed.
"""
import json
import build_z50 as b
from unicorn import Uc,UcError,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_INVALID,UC_HOOK_BLOCK,UC_PROT_READ,UC_PROT_EXEC
from unicorn.arm_const import UC_CPU_ARM_CORTEX_A15,UC_ARM_REG_PC

def attempt(image):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
    size=(len(image)+4095)&~4095
    u.mem_map(b.BASE,size);u.mem_write(b.BASE,image)
    u.mem_protect(b.BASE,size,UC_PROT_READ|UC_PROT_EXEC)
    result={'boot_completed':False,'cpu_only':True,'initial_pc':hex(b.BASE),'recent_blocks':[]}
    def block(u,address,size,data):
        result['recent_blocks'].append(hex(address))
        result['recent_blocks']=result['recent_blocks'][-12:]
    def missing(u,access,address,size,value,data):
        result['unsupported_memory_access']={'pc':hex(u.reg_read(UC_ARM_REG_PC)),
                                              'address':hex(address),'size':size,'access':access}
        return False
    u.hook_add(UC_HOOK_BLOCK,block);u.hook_add(UC_HOOK_MEM_INVALID,missing)
    try:
        u.emu_start(b.BASE,0,timeout=3000000,count=1000000)
        result['stop_reason']='instruction/time bound or CPU stop'
    except UcError as exc:result['stop_reason']=str(exc)
    result['final_pc']=hex(u.reg_read(UC_ARM_REG_PC))
    return result

def main():
    report={'scope':'Unassisted ARM entry diagnostic; no complete Z50 platform model',
            'conclusion':'A missing platform prevents full boot validation; this is not evidence that the firmware cannot boot on hardware.',
            'images':{}}
    for name,path in (('stock','firmware/extracted/z50-eg-stock.bin'),
                      ('video-v3','output/video-v3/z50-c260-video-v3.experimental.eg.bin')):
        image=(b.ROOT/path).read_bytes()
        report['images'][name]={'sha256':b.sha(image),**attempt(image)}
    (b.ROOT/'reports/boot-probe.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
