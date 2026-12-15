# SPDX-License-Identifier: GPL-3.0-or-later
"""S29-diag: S24 capture + a ~19 s sampler started from ANY 1080p 0x1b builder call.

Hardware S28 (2026-10-31, bright run A and dark run B): WS files were written
~4.6 s after each MOV closed, and during all 4.4 s of sampling 0x1b had no
in-use descriptors and no frame byte changed. The 'fhd' record-branch gate
([state+4]==0, size 1, id 0x1b) therefore fires when recording STOPS; S27's WK
timing agrees. Both runs show the same ~5 fps / smeared / frozen-after-3.5 s
stream, so scene brightness is not the cause.

This build uses gate 'fhd_any' (preview or record branch). The first call in
1080p movie mode (preview entry) starts the single 'WLSAMP' task; later calls
fail on the name while it lives. The task samples 560 times every 33 ms
(~19 s) into malloc RAM, so entering movie mode and then recording catches
the record start and the first seconds of recording. File A:\\WS<k><s>.BIN:
k = 'P' (preview branch, [state+4] != 0) or 'R' (record branch), s = slot nibble.
stacd (header word 1): bits 0-3 slot nibble, bit 8 preview branch, bit 9 S19
condition true, bits 16-23 state[0x491]. Before writing, the buffer is cleaned
from the data cache (0x101db010): S28 WSC headers showed a stale last word.
Decode with tools/read_diag_s28.py --manifest output/diag-s29/EG1630SY.json.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
from video_profiles_lab import assemble, constant
from build_diag_s26 import arm, SOURCE, POOL, ID_STRIDE, DESC_IDS
from build_diag_s27 import CRE, STA, DEL, EXD, DLY
from build_diag_s28 import MALLOC, FREE, CACHE_CI, NAME

CACHE_CLEAN = 0x101db010
PATH = b'A:\\WS00.BIN\0\0\0\0\0'
FIRST_DELAY_MS, INTERVAL_MS, SAMPLES = 100, 33, 560
HEADER, RECORD = 0x40, 0x118
POOL_AT, POOL_WORDS = 0x08, (9, 13)          # words 9..12: in-use ptrs, count, next
DESC_AT, DESC_BYTES = 0x58, 0x30
FP_AT, FP_BYTES = 0xb8, 0x10
FP_POOLS = ((0x1b, (0x22000, 0xa0000)), (0x20, (0xa0000,)))
WINDOW, WINDOW_OFFSET, WINDOW_SAMPLES = 0x4000, 0xa0000, (90, 270, 450)
WINDOWS_AT = HEADER + SAMPLES * RECORD
TOTAL = WINDOWS_AT + len(WINDOW_SAMPLES) * 2 * WINDOW
CHUNK = 0x10000
MAGIC, FAIL_MAGIC = 0x33534c57, 0x46534c57


def payload(logger_at, template_at):
    def spawner(task_at, strings_at):
        # stacd packs the gate context before memset clobbers r1-r3.
        return assemble(f'''
            push {{r4,r5,r6,lr}};sub sp,#0x38;mov r4,r0;
            ldr r6,[r4,#0x2c];lsrs r6,r6,#20;and r6,r6,#0xf;
            ldr r0,[r1,#4];cmp r0,#0;beq rec;orr r6,r6,#0x100;rec:
            cmp r3,#0;beq nocond;orr r6,r6,#0x200;nocond:
            ldrb.w r0,[r1,#0x491];orr r6,r6,r0,lsl #16;
            mov r0,sp;movs r1,#0x38;{s20.call(s20.MEMSET)}
            movs r0,#0x41;str r0,[sp,#4];
            {constant('r0', task_at|1)}str r0,[sp,#8];
            movs r0,#0x26;str r0,[sp,#12];movw r0,#0x2000;str r0,[sp,#16];
            {constant('r0', strings_at+len(PATH))}ldm r0,{{r0,r1}};str r0,[sp,#0x30];str r1,[sp,#0x34];
            mov r0,sp;{arm(CRE)}cmp r0,#0;ble out;mov r5,r0;
            mov r1,r6;{arm(STA)}cmp r0,#0;bge out;
            mov r6,r0;mov r0,r5;{arm(DEL)}mov r0,r6;
            out:add sp,#0x38;pop {{r4,r5,r6,pc}};''', logger_at)

    def body(task_at, strings_at):
        def write(src, n):
            return (f'movs r0,#0;str r0,[sp,#0x60];ldr r0,[sp,#8];{src}'
                    f'{constant("r2",n)}add r3,sp,#0x60;{s20.call(s20.WRITE)}'
                    f'cmp r0,#0;bne close_done;ldr r0,[sp,#0x60];{constant("r1",n)}cmp r0,r1;bne close_done;')

        def openfile(fail):
            return (f'mov r0,sp;movs r1,#0x30;{s20.call(s20.MEMSET)}mvn r0,#0;str r0,[sp,#8];'
                    f'mov r0,sp;add r1,sp,#0x30;{s20.call(s20.PATH_SET)}'
                    f'mov r0,sp;movw r1,#{s20.OPEN_FLAGS};movs r2,#0;{s20.call(s20.OPEN)}'
                    f'{constant("r1",s20.FILE_OK)}cmp r0,r1;bne {fail};')

        def copy(dst, n):
            return ''.join(f'ldrd r0,r1,[r12,#{o}];strd r0,r1,[r6,#{dst+o}];' for o in range(0, n, 8))

        def pool(bid, base, slot, minimum, tag):
            return f'''
                {constant('r1',POOL+bid*ID_STRIDE)}
                ldr {base},[r1,#4];ldr {slot},[r1,#12];
                {constant('r2',0xe0000000)}cmp {base},r2;blo {tag}bad;
                tst {base},#0xf;bne {tag}bad;
                {constant('r2',minimum)}cmp {slot},r2;blo {tag}bad;
                {constant('r2',0x10000000)}cmp {slot},r2;bhi {tag}bad;
                ldr r2,[r1,#20];cmp r2,#2;blo {tag}bad;
                lsls r3,{slot},#1;ldr r2,[r1,#8];cmp r2,r3;blo {tag}bad;
                adds r2,{base},r3;bcs {tag}bad;b {tag}ok;
                {tag}bad:mov.w {slot},#0;{tag}ok:'''

        start, end = POOL_WORDS
        record = ''
        for j, bid in enumerate(DESC_IDS):
            record += f'{constant("r12",POOL+bid*ID_STRIDE+start*4)}' + copy(POOL_AT+j*(end-start)*4, (end-start)*4)
        for k, word in enumerate((9, 10)):
            tag = f'dsc{k}'
            record += (f'{constant("r12",POOL+0x1b*ID_STRIDE+word*4)}ldr.w r12,[r12];'
                       f'{constant("r0",0xc0000000)}cmp r12,r0;blo {tag}skip;'
                       f'{constant("r0",0xdfffffc0)}cmp r12,r0;bhi {tag}skip;'
                       f'tst r12,#3;bne {tag}skip;' + copy(DESC_AT+k*DESC_BYTES, DESC_BYTES) + f'{tag}skip:')
        slot_regs = {0x1b: ('r8', 'r9'), 0x20: ('r10', 'r11')}
        n = 0
        for bid, offsets in FP_POOLS:
            base, slot = slot_regs[bid]
            first = n
            record += f'cmp {slot},#0;beq fp{bid:x}skip;'
            for k in (0, 1):
                for off in offsets:
                    record += (f'mov r0,{base};' + (f'add r0,{slot};' if k else '') +
                               f'{constant("r1",off)}add r0,r1;str r0,[sp,#0x64];movs r1,#64;{s20.call(CACHE_CI)}'
                               f'ldr.w r12,[sp,#0x64];' + copy(FP_AT+n*FP_BYTES, FP_BYTES))
                    n += 1
            record += f'fp{bid:x}skip:'
            n = first + 2*len(offsets)
        windows = ''
        for w, at in enumerate(WINDOW_SAMPLES):
            windows += f'movw r0,#{at};cmp r5,r0;bne win{w}skip;cmp r9,#0;beq win{w}skip;'
            for k in (0, 1):
                dst = WINDOWS_AT + (w*2+k)*WINDOW
                windows += (f'mov r0,r8;' + ('add r0,r9;' if k else '') +
                            f'{constant("r1",WINDOW_OFFSET)}add r0,r1;str r0,[sp,#0x64];'
                            f'{constant("r1",WINDOW)}{s20.call(CACHE_CI)}'
                            f'ldr r0,[sp,#0x64];{constant("r1",dst)}add r1,r4;{constant("r2",WINDOW)}'
                            f'cp{w}{k}:ldr r3,[r0],#4;str r3,[r1],#4;subs r2,#4;bne cp{w}{k};')
            windows += f'win{w}skip:'
        chunks = ''
        for at in range(0, TOTAL, CHUNK):
            chunks += write(f'{constant("r1",at)}add r1,r4;', min(CHUNK, TOTAL-at))
        header_words = ''.join(f'movw r0,#{v};str r0,[r4,#{40+4*i}];' for i, v in enumerate(WINDOW_SAMPLES))
        return assemble(f'''
            push {{r3,r4,r5,r6,r7,r8,r9,r10,r11,lr}};sub sp,#0x100;mov r7,r0;
            mov r0,sp;movw r1,#0x100;{s20.call(s20.MEMSET)}
            {constant('r0',strings_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            movs r0,#0x52;tst r7,#0x100;beq kind;movs r0,#0x50;kind:strb r0,[sp,#0x35];
            and r0,r7,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt digit;adds r0,#7;digit:strb r0,[sp,#0x36];
            {constant('r0',FIRST_DELAY_MS)}{arm(DLY)}str r0,[sp,#0x68];cmp r0,#0;bne done;
            {pool(0x1b,'r8','r9',FP_POOLS[0][1][-1]+0x40,'p1b')}
            {pool(0x20,'r10','r11',FP_POOLS[1][1][-1]+0x40,'p20')}
            {constant('r0',TOTAL)}movs r1,#0;{s20.call(MALLOC)}movs r4,r0;bne have;
            {constant('r0',FAIL_MAGIC)}str r0,[sp,#0x40];str r7,[sp,#0x44];
            {constant('r0',TOTAL)}str r0,[sp,#0x48];
            {openfile('done')}{write('add r1,sp,#0x40;',0x20)}b close_nofree;
            have:mov r0,r4;{constant('r1',TOTAL)}{s20.call(s20.MEMSET)}
            {constant('r0',MAGIC)}str r0,[r4];str r7,[r4,#4];
            movw r0,#{SAMPLES};str r0,[r4,#8];movs r0,#{INTERVAL_MS};str r0,[r4,#12];
            movw r0,#{RECORD};str r0,[r4,#16];
            movs r0,#1;cmp r9,#0;beq h1;orr r0,r0,#2;h1:cmp r11,#0;beq h2;orr r0,r0,#4;h2:str r0,[r4,#20];
            str r8,[r4,#24];str r9,[r4,#28];str r10,[r4,#32];str r11,[r4,#36];
            {header_words}
            {constant('r0',WINDOW)}str r0,[r4,#52];{constant('r0',TOTAL)}str r0,[r4,#60];
            movs r5,#0;
            loop:movw r0,#{RECORD};mul r6,r5,r0;adds r6,#{HEADER};add r6,r4;
            str r5,[r6];ldr r0,[sp,#0x68];str r0,[r6,#4];
            {record}
            {windows}
            {constant('r0',INTERVAL_MS)}{arm(DLY)}str r0,[sp,#0x68];
            adds r5,#1;cmp r0,#0;bne sampled;movw r1,#{SAMPLES};cmp r5,r1;blt.w loop;
            sampled:str r5,[r4,#56];
            mov r0,r4;{constant('r1',TOTAL)}{s20.call(CACHE_CLEAN)}
            {openfile('freebuf')}
            {chunks}
            close_done:mov r0,sp;{s20.call(s20.CLOSE)}
            freebuf:mov r0,r4;{s20.call(FREE)}b done;
            close_nofree:mov r0,sp;{s20.call(s20.CLOSE)}
            done:{arm(EXD)}b done;''', task_at)

    probe = spawner(logger_at+0x1000, logger_at+0x8000)
    task_at = (logger_at+len(probe)+3) & ~3
    task_probe = body(task_at, task_at+0x8000)
    strings_at = (task_at+len(task_probe)+3) & ~3
    sp = spawner(task_at, strings_at); tk = body(task_at, strings_at)
    if len(sp) != len(probe) or len(tk) != len(task_probe):
        raise ValueError('Unstable assembler layout')
    return sp.ljust(task_at-logger_at, b'\0')+tk.ljust(strings_at-task_at, b'\0')+PATH+NAME


HEADER_WORDS = ['magic', 'stacd', 'samples', 'interval_ms', 'record_bytes', 'flags', 'base_1b', 'slot_1b',
                'base_20', 'slot_20'] + [f'window_sample{i}' for i in range(len(WINDOW_SAMPLES))] + \
               ['window_bytes', 'completed', 'total_bytes']
LAYOUT = dict(magic='WLS3', failure_magic='WLSF (32-byte header, malloc failed)', header_bytes=HEADER,
              header_words=HEADER_WORDS,
              stacd_bits='0-3 slot nibble, 8 preview branch, 9 S19 condition, 16-23 state[0x491]',
              record_bytes=RECORD, samples=SAMPLES, interval_ms=INTERVAL_MS, first_delay_ms=FIRST_DELAY_MS,
              pool_words_at=POOL_AT, pool_words=list(range(*POOL_WORDS)), pool_ids=[hex(i) for i in DESC_IDS],
              descriptors_at=DESC_AT, descriptor_bytes=DESC_BYTES, fingerprints_at=FP_AT, fingerprint_bytes=FP_BYTES,
              fingerprint_order=[f'{hex(bid)} slot{k} +{hex(o)}' for bid, offs in FP_POOLS for k in (0, 1) for o in offs],
              windows_at=WINDOWS_AT, window_bytes=WINDOW, window_offset=hex(WINDOW_OFFSET),
              window_samples=list(WINDOW_SAMPLES), total_bytes=TOTAL)


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    raw, report = s20.build(source, 'fhd_any', (), False, False, payload)
    report.update(step='S29-diag', camera_verified=False,
                  log_gate='1080p movie, preview or record branch, buffer 0x1b; one live task (name WLSAMP)',
                  log_files='WS<P|R><s>.BIN written after ~19 s of RAM sampling',
                  log_layout=LAYOUT,
                  task={'cre': hex(CRE), 'sta': hex(STA), 'delete_on_start_failure': hex(DEL),
                        'exit_and_delete': hex(EXD), 'delay': hex(DLY), 'malloc': hex(MALLOC), 'free': hex(FREE),
                        'cache_clean_invalidate': hex(CACHE_CI), 'cache_clean': hex(CACHE_CLEAN),
                        'name': NAME.rstrip(b'\0').decode(), 'priority': 38, 'stack': 8192},
                  limitations=['Capture remains S24 (hardware: ~5 fps, odd smeared frames, frozen after ~3.5 s)',
                               'Sampling is not synchronised to frame completion',
                               'Hook entry on preview is inferred from earlier S20/S23 logs, not yet observed with S24'])
    return raw, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    raw, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(raw)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(json.dumps({'sha256': b.sha(raw), 'size': len(raw), 'path': str(a.output)}))


if __name__ == '__main__':
    main()
