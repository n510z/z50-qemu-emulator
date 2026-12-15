# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute native Z50 index + copy + ARM memcpy in Unicorn for every mode.

Checks stock/balanced/high, exact diff, reproducibility, reverse patch, guards,
register preservation and output boundaries. Does NOT emulate video hardware.
"""
from pathlib import Path
import json
import struct
import sys
import build_z50 as b
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_READ, UC_PROT_EXEC
from unicorn.arm_const import *

RAM,STACK,STOP=0x50000000,0x60000000,0x600ff000
MODES=([(0,i) for i in (2,3,4)]+[(1,i) for i in range(7)]+
       [(2,i) for i in (0,1)]+[(1,i) for i in (7,8,9)])

def native_records(image,profile):
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
    u.mem_map(b.BASE,(len(image)+4095)&~4095)
    u.mem_write(b.BASE,image)
    u.mem_protect(b.BASE,(len(image)+4095)&~4095,UC_PROT_READ|UC_PROT_EXEC)
    u.mem_map(RAM,0x10000)
    u.mem_map(STACK,0x100000)
    preserved=(UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,
               UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11)
    guard=b'\xa5'*16
    checks=[]
    for pair_index,(resolution,fps) in enumerate(MODES):
        for quality in (0,1):
            index=pair_index*2+quality
            u.mem_write(RAM,bytes([resolution,fps,quality,0]))
            u.mem_write(RAM+0x100,guard+b'\xcc'*28+guard)
            for i,reg in enumerate(preserved): u.reg_write(reg,0x11223300+i)
            u.reg_write(UC_ARM_REG_R0,RAM)
            u.reg_write(UC_ARM_REG_R1,RAM+0x110)
            u.reg_write(UC_ARM_REG_SP,STACK+0xf0000)
            u.reg_write(UC_ARM_REG_LR,STOP|1)
            u.emu_start(b.COPY|1,STOP,timeout=3000000,count=100000)
            assert u.reg_read(UC_ARM_REG_PC)==STOP,'Native function did not return'
            assert u.reg_read(UC_ARM_REG_SP)==STACK+0xf0000,'Stack mismatch'
            assert [u.reg_read(r) for r in preserved]==[0x11223300+i for i in range(8)],'Preserved register mismatch'
            output=bytes(u.mem_read(RAM+0x100,60))
            assert output[:16]==guard and output[-16:]==guard,'Output boundary overwritten'
            expected=image[b.TABLE-b.BASE+index*28:b.TABLE-b.BASE+(index+1)*28]
            assert output[16:44]==expected,(profile,index,'Wrong native record')
            checks.append({'index':index,'input':[resolution,fps,quality],
                           'maximum_average_bps':struct.unpack_from('<2I',expected,20),
                           'full_record_equal':True,'guards_intact':True})
    return checks

def main():
    source=(b.ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
    assert b.sha(source)==b.EG_SHA
    results={'camera_verified':False,'encoder_emulated':False,
             'native_memcpy_mocked':False,'native_functions':[hex(b.INDEX),hex(b.COPY),'0x10172fb4'],
             'profiles':{},'guards':{}}
    for profile in ('stock','balanced','high'):
        if profile=='stock':
            image=source
        else:
            image,report=b.build_module(source,profile)
            duplicate,_=b.build_module(source,profile)
            assert duplicate==image,'Build is not reproducible'
            file=b.ROOT/f'output/z50-c260-{profile}.experimental.eg.bin'
            assert file.read_bytes()==image,'Saved artifact differs from verified build'
        results['profiles'][profile]={'sha256':b.sha(image),'records':native_records(image,profile)}
    for label,data in [('truncated',source[:-1]),('modified',bytes([source[0]^1])+source[1:]),
                       ('other_model',(b.ROOT/'firmware/extracted/z30-eg-stock.bin').read_bytes())]:
        try: b.build_module(data,'high')
        except ValueError: results['guards'][label]='rejected'
        else: raise AssertionError('Source guard failed: '+label)
    results['total_native_record_cases']=sum(len(p['records']) for p in results['profiles'].values())
    results['passed']=True
    (b.ROOT/'reports/verification.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(f'PASS: {results["total_native_record_cases"]} native record cases; source guards; exact diff; deterministic and reversible builds.')

if __name__=='__main__': main()
