# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute Z50 C2.60 AVC parameter construction and register serialization.

Method informed by WonderLantern/wonder-lantern-z30 tools/inspect_hevc_encoder.py
at 0634d591de6f482baa0f97574eed654729ea2645 (MIT). Addresses below are independently
matched in Z50, never imported as Z30 addresses. Allocation/lookup are explicit
fixtures; MMIO is RAM, not a codec. A successful call does not prove a mode works.
"""
import argparse
import json
import struct
from pathlib import Path
import build_z50 as b
from z50_native import Context,RAM
from unicorn import UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_PC,UC_ARM_REG_LR

CONSTRUCTOR,SERIALIZER,WRITE,LEVEL=0x102aa8b2,0x102aac10,0x102bed04,0x102bf728
LOOKUP,ALLOC=0x102bf608,0x1036b60c
PARAM_GLOBAL=0xc180a7e8


def trace(image,width,height,fps):
    if image[WRITE-b.BASE:WRITE-b.BASE+6]!=bytes.fromhex('484a81507047'):
        raise ValueError('Z50 register writer signature mismatch')
    if struct.unpack_from('<I',image,0x102bee28-b.BASE)[0]!=0x24070000:
        raise ValueError('Encoder MMIO base literal changed')
    if struct.unpack_from('<I',image,0x10293944-b.BASE)[0]+0x24!=PARAM_GLOBAL:
        raise ValueError('Constructor output global changed')
    c=Context(image);c.map(0x24070000,0x2000);writes=[];substitutions=[]
    def fixture(u,a,s,_):
        substitutions.append(hex(a));u.reg_write(UC_ARM_REG_R0,RAM)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for address in (LOOKUP,ALLOC):c.u.hook_add(UC_HOOK_CODE,fixture,begin=address,end=address)
    def write(u,access,address,size,value,_):
        if 0x24070000<=address<0x24072000:
            writes.append(dict(address=hex(address),value=value,bytes=size,pc=hex(u.reg_read(UC_ARM_REG_PC))))
    c.u.hook_add(UC_HOOK_MEM_WRITE,write)
    args=(15,1,width,height,144000000>>10,144000000>>10,fps,1,20,1,0,0,0,5,1,1,1,1,RAM+0x2000)
    result=c.call(CONSTRUCTOR,args)
    if result or c.read_word(RAM+0x2000)!=RAM:raise ValueError('Constructor failed')
    params=bytes(c.u.mem_read(RAM,0x1a0))
    c.call(SERIALIZER,(RAM,));limit=c.call(LEVEL,(params[0x61],))
    return dict(width=width,height=height,synthetic_fps_code=fps,profile=params[0x60],level=params[0x61],
        native_level_macroblocks_per_second=limit,macroblocks_per_frame=((width+15)//16)*((height+15)//16),
        params_hex=params.hex(),mmio_writes=writes,substitutions=substitutions,
        recording_verified=False,hardware_acceptance='unknown')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();image=a.firmware.read_bytes()
    if not 31404090<=len(image)<=0x2000000:raise ValueError('Decoded EG required')
    rows=[trace(image,*case) for case in ((1920,1080,29),(3840,2160,29),(3840,2560,23),(3840,2560,29))]
    report=dict(firmware_sha256=b.sha(image),scope='native configuration only; allocator fixtures and RAM-backed MMIO',
        addresses=dict(constructor=hex(CONSTRUCTOR),serializer=hex(SERIALIZER),register_writer=hex(WRITE),
                       parameter_pointer_global=hex(PARAM_GLOBAL)),scenarios=rows)
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps([{k:r[k] for k in ('width','height','level','native_level_macroblocks_per_second')} for r in rows]))


if __name__=='__main__':main()
