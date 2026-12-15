"""Execute native IMP callbacks with captured group/status and explicit state fixtures.

Only event-set and completion-service boundaries are intercepted. No whole RAM
dump is loaded; this proves branch handling, not the meaning of an IMP status bit.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_PC,UC_ARM_REG_SP,UC_ARM_REG_LR
from read_s77_irq import load_sequence_capture

ROOT=Path(__file__).resolve().parents[1]
BASE=0x10020000
CALLBACKS={'IMP0 callback 0x100e167e':0x100e167e,
           'IMP1 dual 0x100e159e':0x100e159e,
           'IMP1 single 0x100e15fc':0x100e15fc}


def run_isr(image,unit,status,driver_flag=0):
    """Native ISR including its real MMIO reader; replace callback endpoint only."""
    if unit not in (0,1):raise ValueError('Expected IMP0 or IMP1')
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    u.mem_map(BASE,(len(image)+4095)&~4095);u.mem_write(BASE,image)
    u.mem_map(0xc1801000,0x1000);u.mem_map(0x30000000,0x10000)
    for base in (0x20380000,0x203c0000):u.mem_map(base,0x1000)
    address=0x20380024+unit*0x40000
    u.mem_write(address,struct.pack('<I',status))
    u.mem_write(0xc1801ce0+unit,bytes([driver_flag]))
    target=0x30008100;stop=0x30008000
    u.mem_write(0xc1801ce4+unit*4,struct.pack('<I',target|1))
    u.reg_write(UC_ARM_REG_SP,0x30004000);u.reg_write(UC_ARM_REG_LR,stop|1)
    calls=[];writes=[]
    def callback(uc,pc,size,data):
        if pc==target:
            calls.append(dict(group=uc.reg_read(UC_ARM_REG_R0),status=hex(uc.reg_read(UC_ARM_REG_R1))))
            uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
    u.hook_add(UC_HOOK_CODE,callback)
    u.hook_add(UC_HOOK_MEM_WRITE,lambda uc,access,addr,size,value,data:writes.append(dict(address=hex(addr),value=hex(value))),begin=address,end=address+3)
    u.emu_start((0x1011078c if unit==0 else 0x10110750)|1,stop,count=500)
    if u.reg_read(UC_ARM_REG_PC)!=stop:raise RuntimeError('ISR did not return')
    return dict(unit=unit,status_register=hex(address),callback_calls=calls,acknowledgement_writes=writes,
                classification_mask='0x27ef2080',driver_flag=driver_flag,
                scope='Native read/classification/ack-write; physical write-to-clear semantics not emulated')


def run(image,address,group,status):
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    u.mem_map(BASE,(len(image)+4095)&~4095);u.mem_write(BASE,image)
    # Service state explicitly zeroed: no extra forwarding callback masks,
    # no preaccumulated done bits. This isolates the group/status branch.
    u.mem_map(0xc180a000,0x2000)
    u.mem_map(0x30000000,0x10000)
    stop=0x30008000
    u.reg_write(UC_ARM_REG_SP,0x30004000);u.reg_write(UC_ARM_REG_LR,stop|1)
    u.reg_write(UC_ARM_REG_R0,group);u.reg_write(UC_ARM_REG_R1,status)
    calls=[]
    def boundary(uc,pc,size,data):
        if pc in (0x10110144,0x10110dea):
            calls.append(dict(address=hex(pc),r0=hex(uc.reg_read(UC_ARM_REG_R0)),r1=hex(uc.reg_read(UC_ARM_REG_R1))))
            uc.reg_write(UC_ARM_REG_R0,0);uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
    u.hook_add(UC_HOOK_CODE,boundary)
    u.emu_start(address|1,stop,count=2000)
    if u.reg_read(UC_ARM_REG_PC)!=stop:raise RuntimeError('Callback did not return within instruction bound')
    return dict(callback=hex(address),group=group,status=hex(status),boundary_calls=calls,
                event_masks=[c['r1'] for c in calls if c['address']=='0x10110144'],
                fixture='Zeroed service state; event setter and completion boundary return 0',
                physical_status_bit_meaning='unknown')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT):p.error('Output outside workspace')
    image=a.firmware.read_bytes();manifest=json.loads(a.firmware.with_suffix('.json').read_text(encoding='utf8'))
    if hashlib.sha256(image).hexdigest()!=manifest['sha256']:raise ValueError('Firmware manifest mismatch')
    capture=load_sequence_capture(a.capture)
    if manifest['step']!=capture['firmware_match']:raise ValueError('Capture/build mismatch')
    cases=[]
    for entry in capture['entries']:
        case=run(image,CALLBACKS[entry['callback']],entry['group'],int(entry['status'],0))
        case.update(capture_index=entry['index'],potentially_partial=entry['potentially_partial'])
        cases.append(case)
    report=dict(firmware_sha256=manifest['sha256'],capture=str(a.capture),cases=cases,
                native_isr_cases=[run_isr(image,unit,0x2000) for unit in (0,1)],
                whole_ram_replay=False,hardware_root_cause_verified=False,autonomous_recording=False)
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print(json.dumps(report))


if __name__=='__main__':main()
