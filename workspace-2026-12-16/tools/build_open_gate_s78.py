# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline diagnostic S78: keep IRQ slots for group 1 of a dual IMP job.

S77 hardware trial 20261103-083558 filled all 40 slots with preview group 0.
This changes only callback literals and appended wrappers, not image geometry.
Reservation-before-store semantics remain; the final entry may be partial.
No claim of camera verification, working open gate or concurrent atomic logging.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
import build_open_gate_s77 as s77
from video_profiles_lab import assemble, constant

SOURCE=b.ROOT/'output/open-gate-s77/EG1630UJ.BIN'
EXPECTED='03c1867f7050fa9feea3f7ea65d7cea8379b573b850041ca56657b3e2270e442'
DUAL=0xc180afec


def wrapper_code(at,original,tag):
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        cmp r0,#1;bne done;
        {constant('r3',s73.OVR)}
        ldr r2,[r3];{constant('r12',s73.OVR_MAGIC)}cmp r2,r12;bne done;
        {constant('r12',DUAL)}ldr r2,[r12];cmp r2,#0;beq done;
        ldr r2,[r3,#{s77.COUNT_OFFSET}];cmp r2,#{s77.LOG_MAX};bhs done;
        adds r2,#1;str r2,[r3,#{s77.COUNT_OFFSET}];
        {constant('r3',s77.LOG-16)}add r12,r3,r2,lsl #4;
        orr r0,r0,#{tag<<24};str r0,[r12];str r1,[r12,#4];
        {constant('r1',0x20380360)}ldr r1,[r1];str r1,[r12,#8];
        {constant('r1',0x203c0360)}ldr r1,[r1];str r1,[r12,#12];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        {constant('r12',original)}bx r12;''',at)


def build():
    source=SOURCE.read_bytes()
    if b.sha(source)!=EXPECTED or binascii.crc_hqx(source,0):raise ValueError('Require exact S77')
    previous=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body=source[:-2];start=(b.BASE+len(body)+3)&~3
    blobs=[];edits=[];layout={}
    for literal,(original,tag) in s77.LITERALS.items():
        old=int(previous['debug_layout'][f's77_wrapper_{literal:#x}'],0)|1
        if struct.unpack_from('<I',source,literal-b.BASE)[0]!=old:raise ValueError('Unexpected S77 literal')
        at=start+sum(map(len,blobs));layout[f's78_wrapper_{literal:#x}']=hex(at)
        blobs.append(dbg.pad4(wrapper_code(at,original,tag)))
        edits.append(b.Edit(literal-b.BASE,struct.pack('<I',old),struct.pack('<I',at|1),'Group 1 dual-job IRQ wrapper'))
    append=bytes(start-b.BASE-len(body))+b''.join(blobs)
    image,patch=b.apply_patch(source,edits,append,expected_sha256=EXPECTED,base=b.BASE,capacity=len(body)+len(append))
    allowed={e.offset+i for e in edits for i in range(4)}
    changed={i for i in range(len(body)) if body[i]!=image[i]}
    if not changed<=allowed or binascii.crc_hqx(image,0):raise ValueError('Invalid output changes or CRC')
    report=dict(previous)
    report.update(patch)
    report.update(step='S78',base='S77 EG1630UJ',base_sha256=EXPECTED,
                  source_path=str(SOURCE),source_sha256=EXPECTED,
                  sha256=b.sha(image),size=len(image),camera_verified=False,
                  debug_layout=dict(previous['debug_layout'],**layout),
                  changed_offsets=sorted(set(previous['changed_offsets'])|{hex(b.BASE+i) for i in changed}),
                  irq_log=dict(previous['irq_log'],gate='OVRT and group == 1 and dual flag != 0',
                               dual_flag=hex(DUAL),count_is_reservation=True,
                               concurrent_callbacks_serialized=False),
                  hardware_trial_required=True,open_gate_verified=False)
    return image,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()):p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists():p.error('Refusing overwrite')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(artifact=str(out),sha256=report['sha256'],camera_verified=False)))


if __name__=='__main__':main()
