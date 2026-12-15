# SPDX-License-Identifier: GPL-3.0-or-later
"""S27: S24 capture configuration, corrected native task lifecycle and bounded logging.

WK<slot>.BIN is closed before waiting or reading frame memory. WT<slot>.BIN
uses WLT2: the old S26 layout with header word 4 indicating validated pixel
pool bounds. Invalid pools produce metadata only. No fake capture completion.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
from video_profiles_lab import assemble, constant
from build_diag_s26 import arm, SOURCE, POOL, ID_STRIDE, DESC_IDS, WINDOW, MIDDLE

CRE, STA, DEL, EXD, DLY = 0x10035fdc, 0x10036444, 0x10036048, 0x1005223c, 0x10036094
PATH = b'A:\\WK0.BIN\0\0\0\0\0\0'
NAME = b'WLDIAG0\0'


def payload(logger_at, template_at):
    def spawner(task_at, strings_at):
        return assemble(f'''
            push {{r4,r5,r6,lr}};sub sp,#0x38;mov r4,r0;
            mov r0,sp;movs r1,#0x38;{s20.call(s20.MEMSET)}
            movs r0,#0x41;str r0,[sp,#4];
            {constant('r0', task_at|1)}str r0,[sp,#8];
            movs r0,#0x26;str r0,[sp,#12];movw r0,#0x2000;str r0,[sp,#16];
            {constant('r0', strings_at+len(PATH))}ldm r0,{{r0,r1}};str r0,[sp,#0x30];str r1,[sp,#0x34];
            ldr r6,[r4,#0x2c];lsrs r6,r6,#20;and r6,r6,#0xf;
            adds r0,r6,#0x30;cmp r0,#0x3a;blt nameok;adds r0,#7;nameok:strb r0,[sp,#0x36];
            mov r0,sp;{arm(CRE)}cmp r0,#0;ble out;mov r5,r0;
            mov r1,r6;{arm(STA)}cmp r0,#0;bge out;
            mov r6,r0;mov r0,r5;{arm(DEL)}mov r0,r6;
            out:add sp,#0x38;pop {{r4,r5,r6,pc}};''',logger_at)

    def body(task_at, strings_at):
        # write() checks both native ER=0 and actual byte count; any failure closes the file.
        def write(src,n):
            return (f'movs r0,#0;str r0,[sp,#0x60];ldr r0,[sp,#8];{src}'
                    f'{constant("r2",n)}add r3,sp,#0x60;{s20.call(s20.WRITE)}'
                    f'cmp r0,#0;bne close_done;ldr r0,[sp,#0x60];{constant("r1",n)}cmp r0,r1;bne close_done;')
        def openfile():
            return (f'mov r0,sp;movs r1,#0x30;{s20.call(s20.MEMSET)}mvn r0,#0;str r0,[sp,#8];'
                    f'mov r0,sp;add r1,sp,#0x30;{s20.call(s20.PATH_SET)}'
                    f'mov r0,sp;movw r1,#{s20.OPEN_FLAGS};movs r2,#0;{s20.call(s20.OPEN)}'
                    f'{constant("r1",s20.FILE_OK)}cmp r0,r1;bne done;')
        descs = ''
        for bid in DESC_IDS:
            for k in (9,10):
                tag=f'd{bid:x}{k}'
                descs += (f'{constant("r1",POOL+bid*ID_STRIDE+k*4)}ldr r1,[r1];'
                          f'{constant("r2",0xc0000000)}cmp r1,r2;blo {tag}zero;'
                          f'{constant("r2",0xdfffff80)}cmp r1,r2;bhi {tag}zero;'
                          f'tst r1,#3;beq {tag}ok;{tag}zero:add r1,sp,#0x80;{tag}ok:' + write('',0x80))
        snaps=''.join(write(f'ldr r1,[sp,#0x70];{constant("r2",off)}add r1,r1,r2;', WINDOW)+
                      write(f'ldr r1,[sp,#0x70];ldr r2,[sp,#0x74];add r1,r1,r2;{constant("r2",off)}add r1,r1,r2;', WINDOW)
                      for off in (0,MIDDLE))
        return assemble(f'''
            push {{r4,r5,r6,r7,r8,lr}};sub sp,#0x100;mov r4,r0;
            mov r0,sp;movw r1,#0x100;{s20.call(s20.MEMSET)}
            {constant('r0',strings_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            and r0,r4,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt digit;adds r0,#7;digit:strb r0,[sp,#0x35];
            {constant('r0',0x324b4c57)}str r0,[sp,#0x40];str r4,[sp,#0x44];
            {openfile()}
            {write('add r1,sp,#0x40;',0x20)}
            mov r0,sp;{s20.call(s20.CLOSE)}{constant('r1',s20.FILE_OK)}cmp r0,r1;bne done;
            {constant('r0',3000)}{arm(DLY)}cmp r0,#0;bne done;
            movs r0,#0x54;strb r0,[sp,#0x34];
            {constant('r0',0x32544c57)}str r0,[sp,#0x40];
            {constant('r1',POOL+0x1b*ID_STRIDE)}
            ldr r5,[r1,#4];ldr r6,[r1,#12];str r5,[sp,#0x48];str r6,[sp,#0x4c];str r5,[sp,#0x70];str r6,[sp,#0x74];
            movs r0,#0;str r0,[sp,#0x50];
            {constant('r2',0xe0000000)}cmp r5,r2;blo pooldone;
            tst r5,#0xf;bne pooldone;
            {constant('r2',MIDDLE+WINDOW)}cmp r6,r2;blo pooldone;
            {constant('r2',0x10000000)}cmp r6,r2;bhi pooldone;
            ldr r2,[r1,#20];cmp r2,#2;blo pooldone;
            lsls r3,r6,#1;ldr r2,[r1,#8];cmp r2,r3;blo pooldone;
            adds r2,r5,r3;bcs pooldone;
            movs r0,#1;str r0,[sp,#0x50];
            pooldone:{openfile()}
            {write('add r1,sp,#0x40;',0x20)}
            {write(constant('r1',POOL),s20.POOL_BYTES)}
            {descs}
            ldr r0,[sp,#0x50];cmp r0,#1;bne close_done;
            {snaps}
            {constant('r0',1000)}{arm(DLY)}cmp r0,#0;bne close_done;
            {snaps}
            close_done:mov r0,sp;{s20.call(s20.CLOSE)}
            done:{arm(EXD)}b done;''',task_at)
    probe=spawner(logger_at+0x1000,logger_at+0x4000)
    task_at=(logger_at+len(probe)+3)&~3
    task_probe=body(task_at,task_at+0x4000)
    strings_at=(task_at+len(task_probe)+3)&~3
    sp=spawner(task_at,strings_at);tk=body(task_at,strings_at)
    if len(sp)!=len(probe) or len(tk)!=len(task_probe):raise ValueError('Unstable assembler layout')
    return sp.ljust(task_at-logger_at,b'\0')+tk.ljust(strings_at-task_at,b'\0')+PATH+NAME


def build(source):
    if b.sha(source)!=s20.S24_SHA:raise ValueError('Requires exact saved S24 EG')
    raw,report=s20.build(source,'fhd',(),False,False,payload)
    report.update(step='S27-diag',camera_verified=False,
                  log_gate='1080p record buffer 0x1b, per descriptor',
                  log_files='WK<s>.BIN early closed checkpoint; WT<s>.BIN bounded WLT2 samples',
                  log_layout={'checkpoint_bytes':32,'magic':'WLT2','header_bytes':32,
                              'pixel_pool_valid_word':4,'pool_bytes':s20.POOL_BYTES,
                              'descriptor_count':10,'descriptor_bytes':128,
                              'pixel_windows':'2 times x 4 windows x 65536, only when pool valid'},
                  task={'cre':hex(CRE),'sta':hex(STA),'delete_on_start_failure':hex(DEL),
                        'exit_and_delete':hex(EXD),'delay':hex(DLY),'name':'WLDIAG<slot>',
                        'priority':38,'stack':8192},
                  limitations=['Capture remains S24 with hardware-observed alternating bad frames',
                               'Live descriptors/pixels are read without a proven DMA ownership protocol',
                               'Bounds checks do not establish cache coherence or frame completeness'])
    return raw,report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=SOURCE)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():p.error('Saved artifacts are immutable')
    raw,report=build(a.source.read_bytes());report['source_path']=str(a.source.resolve())
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('xb') as f:f.write(raw)
    with a.output.with_suffix('.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps({'sha256':b.sha(raw),'size':len(raw),'path':str(a.output)}))


if __name__=='__main__':main()
