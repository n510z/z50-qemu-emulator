# SPDX-License-Identifier: GPL-3.0-or-later
"""S58: video-only RAM/resource diagnostic on the camera-tested S54 capture path.

No guessed codec MMIO reads, photo capture, geometry edits or aspect-ratio patch.
The native buffer builder runs first. Only movie buffer 0x1b creates a named
background task; state/descriptor are copied before returning from the hook.
The task uses the native filesystem and a private heap buffer, cleaned before
every SD write. Resource 0x3b length and pointer come from its native descriptor.
The resource is a loaded RAM/ROM image, NOT a claimed complete physical NOR dump.
"""
import argparse
import binascii
import json
from pathlib import Path
import build_z50 as b
import build_diag_s20 as api
from build_diag_s26 import arm
from build_diag_s27 import CRE, STA, DEL, EXD, DLY
from build_diag_s28 import MALLOC, FREE
from build_diag_s29 import CACHE_CLEAN
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
SOURCE_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'
HOOK, PREFIX = 0x10126074, bytes.fromhex('2de9f05f04464ff00008')
WRAP, WRAP_SIZE, TRAMP = 0x11e13778, 0xc0, 0x11e13410
HEAP, HEADER, STATE_SIZE, DESC_SIZE = 0x20000, 0x40, 0x2a20, 0x80
STATE_AT, DESC_AT = HEADER, HEADER+STATE_SIZE
PATH = b'A:\\W58P2.BIN\0\0\0\0'
NAME = b'W58DIAG\0'
RESOURCE = 0xc1889338 + 0x3b*28
ENCODER_GLOBAL, PARAM_BYTES = 0xc180a7e8, 0x1a0
CHUNK, CHUNK_AT = 0x10000, 0x10000
MAGIC, FOOTER = 0x44383557, 0x45383557  # W58D, W58E
# All are RAM objects observed by existing probes. No peripheral block is scanned.
REGIONS = [
    ('pools', 0xc1f1dbe4, 0x32*0x68),
    ('sensor_context', 0xc18faf34, 0x30),
    ('sensor_request', 0xc18fae0c, 0x100),
    ('sensor_config', 0xc296e8b8, 0x100),
    ('resource_table', 0xc1889338, 0x3c*28),
    ('bank_table', 0xc1888eec, 0x19*44),
    ('recorder_config', 0xc288fe10, 0x54),
    ('record_start_state', 0xc1f76ec0, 0x400),
    # 102936a6 -> 102aa8b2 writes its allocated parameter pointer here.
    ('encoder_owner', 0xc180a7c4, 0x80),
]
PARAM_AT = DESC_AT + DESC_SIZE + sum(n for _, _, n in REGIONS)
FIXED = PARAM_AT + PARAM_BYTES


def jump(at):
    return bytes.fromhex('dff800f0') + (at|1).to_bytes(4, 'little')


def spawner(at, task, strings):
    return assemble(f'''
        push {{r4,r5,r6,r7,r8,lr}};sub sp,#0x38;
        mov r4,r0;mov r5,r1;
        ldrb r0,[r5];cmp r0,#1;bne out;
        cmp r2,#0x1b;bne out;
        ldrb.w r0,[r5,#0x491];cmp r0,#1;beq accepted;cmp r0,#2;bne out;
        accepted:mov r0,sp;movs r1,#0x38;{api.call(api.MEMSET)}
        movs r0,#0x41;str r0,[sp,#4];
        {constant('r0',task|1)}str r0,[sp,#8];movs r0,#38;str r0,[sp,#12];
        movw r0,#8192;str r0,[sp,#16];
        {constant('r0',strings+len(PATH))}ldm r0,{{r0,r1}};str r0,[sp,#0x30];str r1,[sp,#0x34];
        mov r0,sp;{arm(CRE)}cmp r0,#0;ble out;mov r6,r0;
        {constant('r0',HEAP)}movs r1,#0;{api.call(MALLOC)}cmp r0,#0;beq delete_task;mov r7,r0;
        mov r0,r7;{constant('r1',HEAP)}{api.call(api.MEMSET)}
        {constant('r0',MAGIC)}str r0,[r7];movs r0,#2;str r0,[r7,#4];
        {constant('r0',FIXED)}str r0,[r7,#8];str r5,[r7,#12];str r4,[r7,#16];
        ldrb.w r0,[r5,#0x491];str r0,[r7,#20];ldr r0,[r5,#4];str r0,[r7,#24];
        mov r0,r5;add.w r1,r7,#{STATE_AT};{constant('r2',STATE_SIZE)}bl copy;
        mov r0,r4;{constant('r1',DESC_AT)}add r1,r7;movs r2,#{DESC_SIZE};bl copy;
        mov r0,r6;mov r1,r7;{arm(STA)}cmp r0,#0;bge out;
        mov r0,r7;{api.call(FREE)}
        delete_task:mov r0,r6;{arm(DEL)}
        out:add sp,#0x38;pop {{r4,r5,r6,r7,r8,pc}};
        copy:ldrb r3,[r0],#1;strb r3,[r1],#1;subs r2,#1;bne copy;bx lr;''', at)


def task_body(at, strings):
    offset = DESC_AT+DESC_SIZE
    copies = ''
    for _, address, length in REGIONS:
        copies += f"{constant('r0',address)}{constant('r1',offset)}add r1,r4;{constant('r2',length)}bl copy;"
        offset += length
    # write() only consumes private, immutable data. No cache invalidation of a
    # live DMA buffer or write into an EG code page is used anywhere.
    return assemble(f'''
        push {{r3,r4,r5,r6,r7,r8,r9,r10,r11,lr}};sub sp,#0x80;mov r4,r0;
        mov r0,sp;movs r1,#0x80;{api.call(api.MEMSET)}
        {copies}
        {constant('r0',ENCODER_GLOBAL)}ldr r0,[r0];str r0,[r4,#40];
        {constant('r1',0xc0000000)}cmp r0,r1;blo no_param;
        {constant('r1',0xe0000000-PARAM_BYTES)}cmp r0,r1;bhi no_param;
        {constant('r1',PARAM_AT)}add r1,r4;movw r2,#{PARAM_BYTES};bl copy;
        movs r0,#1;str r0,[r4,#44];
        no_param:
        {constant('r0',RESOURCE)}ldrb r1,[r0];cmp r1,#0x3b;bne invalid;
        ldr r8,[r0,#8];ldr r9,[r0,#12];ldr r1,[r0,#20];cmp r1,#0x19;bhs invalid;
        cmp r9,#0;beq invalid;{constant('r1',0x400000)}cmp r9,r1;bhi invalid;
        adds r2,r8,r9;bcs invalid;
        {constant('r1',0xc0000000)}cmp r8,r1;blo rom;
        {constant('r1',0xe0000000)}cmp r2,r1;bls valid;b invalid;
        rom:{constant('r1',b.BASE)}cmp r8,r1;blo invalid;
        {constant('r1',0x14000000)}cmp r2,r1;bhi invalid;b valid;
        invalid:mov.w r8,#0;mov.w r9,#0;movs r0,#1;str r0,[r4,#36];
        valid:str.w r8,[r4,#28];str.w r9,[r4,#32];
        {constant('r0',strings)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
        ldr r0,[r4,#20];adds r0,#0x30;strb r0,[sp,#0x37];
        movs r0,#0x50;ldr r1,[r4,#24];cmp r1,#0;bne preview;movs r0,#0x52;
        preview:strb r0,[sp,#0x36];mvn r0,#0;str r0,[sp,#8];
        mov r0,sp;add r1,sp,#0x30;{api.call(api.PATH_SET)}
        mov r0,sp;movw r1,#{api.OPEN_FLAGS};movs r2,#0;{api.call(api.OPEN)}
        {constant('r1',api.FILE_OK)}cmp r0,r1;bne free;
        mov r1,r4;{constant('r2',FIXED)}bl write_checked;cmp r0,#0;bne close;
        mov.w r10,#0;
        chunk:cmp r10,r9;bhs completed;
        sub.w r11,r9,r10;{constant('r0',CHUNK)}cmp r11,r0;bls sized;mov r11,r0;
        sized:add.w r0,r8,r10;{constant('r1',CHUNK_AT)}add r1,r4;mov r2,r11;bl copy;
        {constant('r1',CHUNK_AT)}add r1,r4;mov r2,r11;bl write_checked;cmp r0,#0;bne close;
        add r10,r11;movs r0,#1;{arm(DLY)}cmp r0,#0;bne close;b chunk;
        completed:{constant('r0',FOOTER)}str r0,[r4];str.w r10,[r4,#4];mov r1,r4;movs r2,#8;bl write_checked;
        close:mov r0,sp;{api.call(api.CLOSE)}
        free:mov r0,r4;{api.call(FREE)}
        done:{arm(EXD)}b done;
        copy:ldrb r3,[r0],#1;strb r3,[r1],#1;subs r2,#1;bne copy;bx lr;
        write_checked:push {{r5,r6,r7,lr}};mov r5,r1;mov r6,r2;
        mov r0,r5;mov r1,r6;{api.call(CACHE_CLEAN)}
        movs r0,#0;str r0,[sp,#0x70];ldr r0,[sp,#0x18];mov r1,r5;mov r2,r6;add r3,sp,#0x70;
        {api.call(api.WRITE)}cmp r0,#0;bne wrdone;
        ldr r0,[sp,#0x70];cmp r0,r6;ite eq;moveq r0,#0;movne r0,#1;
        wrdone:pop {{r5,r6,r7,pc}};''', at)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact S54 EG')
    logger = (b.BASE+len(source)-2+3)&~3
    probe = spawner(logger, logger+0x1000, logger+0x8000)
    task = (logger+len(probe)+3)&~3
    body = task_body(task, task+0x8000)
    strings = (task+len(body)+3)&~3
    sp, tk = spawner(logger, task, strings), task_body(task, strings)
    if len(sp) != len(probe) or len(tk) != len(body):
        raise ValueError('Assembler size changed')
    wrap = assemble(f'''
        push {{r4,r5,r6,r7,r8,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {api.call(TRAMP)}mov r7,r0;
        ldrb r0,[r5];cmp r0,#1;bne out;cmp r6,#0x1b;bne out;
        mov r0,r4;mov r1,r5;mov r2,r6;{api.call(logger)}
        out:mov r0,r7;pop {{r4,r5,r6,r7,r8,pc}};''', WRAP)
    tramp = PREFIX + assemble(f'nop', TRAMP+len(PREFIX)) + jump(HOOK+len(PREFIX))
    if len(wrap)>WRAP_SIZE:
        raise ValueError('Wrapper overflow')
    append = (bytes(logger-(b.BASE+len(source)-2)) + sp.ljust(task-logger,b'\0')
              + tk.ljust(strings-task,b'\0') + PATH + NAME)
    edits = [b.Edit(HOOK-b.BASE,PREFIX,jump(WRAP)+bytes.fromhex('00bf'),'video-only buffer observer'),
             b.Edit(WRAP-b.BASE,bytes(WRAP_SIZE),wrap.ljust(WRAP_SIZE,b'\0'),'native call then movie gate'),
             b.Edit(TRAMP-b.BASE,bytes(len(tramp)),tramp,'unchanged native prologue')]
    image, report = b.apply_patch(source,edits,append,expected_sha256=SOURCE_SHA,
                                  base=b.BASE,capacity=len(source)-2+len(append))
    allowed={e.offset+i for e in edits for i in range(len(e.expected))}
    changed=[i for i in range(len(source)-2) if source[i]!=image[i]]
    if not set(changed)<=allowed or binascii.crc_hqx(image,0):
        raise ValueError('Unexpected image diff/CRC')
    offset=DESC_AT+DESC_SIZE; regions=[]
    for name,address,length in REGIONS:
        regions.append(dict(name=name,address=hex(address),offset=offset,bytes=length));offset+=length
    report.update(step='S58-diag',source_path=str(SOURCE.resolve()),source_sha256=SOURCE_SHA,
        sha256=b.sha(image),size=len(image),camera_verified=False,
        changed_offsets=[hex(b.BASE+i) for i in changed],
        layout=dict(wrapper=hex(WRAP),logger=hex(logger),logger_bytes=len(sp)+len(tk)+8,task=hex(task)),
        log_gate='state[0]==1, buffer id 0x1b, size 1/2; one live named task',
        log_files='W58P1/W58R1 (FHD), W58P2/W58R2 (4K); overwritten on next same branch',
        log_layout=dict(magic='W58D',version=2,header_bytes=HEADER,fixed_bytes=FIXED,
            state_offset=STATE_AT,state_bytes=STATE_SIZE,descriptor_offset=DESC_AT,descriptor_bytes=DESC_SIZE,
            regions=regions,encoder_parameter_offset=PARAM_AT,encoder_parameter_bytes=PARAM_BYTES,
            resource='0x3b loaded image, variable length at header+32',footer='W58E + resource bytes written'),
        limitations=['Not a complete physical NOR dump','Not a sensor/codec model or real-resolution patch',
                     'State is captured at buffer construction; RAM regions are sequential snapshots',
                     'No capture is triggered in photo mode; remain in video mode while the task writes'])
    return image,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():p.error('Saved artifacts are immutable')
    image,report=build(SOURCE.read_bytes());a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_bytes(image);a.output.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(path=str(a.output),sha256=b.sha(image))))


if __name__=='__main__':main()
