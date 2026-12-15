# SPDX-License-Identifier: GPL-3.0-or-later
"""S28-diag: S24 capture + a time-series sampler that does no card I/O while recording.

Hardware S27 (2026-10-31): WK/WT were closed only when DSC_0036 ended, so the
log open waited for the card and the "1 s apart, 0 bytes changed" snapshot
was taken after recording, with no in-use 0x1b descriptors. S24 DSC_0035 and
S27 DSC_0036 show the same stream: a new good frame about every 6th encoded
frame for ~3 s, a vertically smeared frame on every odd frame, then a frozen
picture. S27 also read frame memory through the data cache without maintenance.

This build keeps S27's verified task lifecycle, but:
  * one task per recording: fixed TA_ONAME 'WLSAMP' (a second create fails);
  * after 200 ms, 128 samples every 33 ms go to a malloc(size, 0) buffer;
    per sample: index, last tk_dly_tsk result, pool words 5..12 of ids
    0x1b/0x20/0x1d/0x22/0x24, the first 0x40 bytes of both in-use 0x1b
    descriptors, and 32-byte fingerprints at three offsets of both slots of
    0x1b and 0x20, each read after native clean+invalidate 0x101db080;
  * 16 KiB windows from the middle of both 0x1b slots at samples 30 and 90;
  * only then A:\\WS<s>.BIN is written, the buffer freed (0x1017235a) and the
    task exits with tk_exd_tsk. If malloc fails a 32-byte header is written.
Decode with tools/read_diag_s28.py.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
from video_profiles_lab import assemble, constant
from build_diag_s26 import arm, SOURCE, POOL, ID_STRIDE, DESC_IDS
from build_diag_s27 import CRE, STA, DEL, EXD, DLY

MALLOC, FREE, CACHE_CI = 0x10172348, 0x1017235a, 0x101db080   # Thumb
PATH = b'A:\\WS0.BIN\0\0\0\0\0\0'
NAME = b'WLSAMP\0\0'
FIRST_DELAY_MS, INTERVAL_MS, SAMPLES = 200, 33, 128
HEADER, RECORD = 0x40, 0x2b0
POOL_AT, DESC_AT, FP_AT, FP_BYTES = 0x10, 0xb0, 0x130, 0x20
POOL_WORDS = (5, 13)                 # words 5..12 of each pool entry
FP_POOLS = ((0x1b, (0x22000, 0xa0000, 0x110000)), (0x20, (0x10000, 0xa0000, 0x180000)))
WINDOW, WINDOW_OFFSET, WINDOW_SAMPLES = 0x4000, 0xa0000, (30, 90)
WINDOWS_AT = HEADER + SAMPLES * RECORD
TOTAL = WINDOWS_AT + len(WINDOW_SAMPLES) * 2 * WINDOW
CHUNK = 0x10000
MAGIC, FAIL_MAGIC = 0x33534c57, 0x46534c57   # 'WLS3', 'WLSF'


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
            mov r0,sp;{arm(CRE)}cmp r0,#0;ble out;mov r5,r0;
            mov r1,r6;{arm(STA)}cmp r0,#0;bge out;
            mov r6,r0;mov r0,r5;{arm(DEL)}mov r0,r6;
            out:add sp,#0x38;pop {{r4,r5,r6,pc}};''', logger_at)

    def body(task_at, strings_at):
        def write(src, n):
            # Native ER=0 and the exact byte count are both required.
            return (f'movs r0,#0;str r0,[sp,#0x60];ldr r0,[sp,#8];{src}'
                    f'{constant("r2",n)}add r3,sp,#0x60;{s20.call(s20.WRITE)}'
                    f'cmp r0,#0;bne close_done;ldr r0,[sp,#0x60];{constant("r1",n)}cmp r0,r1;bne close_done;')

        def openfile(fail):
            return (f'mov r0,sp;movs r1,#0x30;{s20.call(s20.MEMSET)}mvn r0,#0;str r0,[sp,#8];'
                    f'mov r0,sp;add r1,sp,#0x30;{s20.call(s20.PATH_SET)}'
                    f'mov r0,sp;movw r1,#{s20.OPEN_FLAGS};movs r2,#0;{s20.call(s20.OPEN)}'
                    f'{constant("r1",s20.FILE_OK)}cmp r0,r1;bne {fail};')

        def copy(dst, n):
            # r12 = source; 8-byte copies into the current record (r6).
            return ''.join(f'ldrd r0,r1,[r12,#{o}];strd r0,r1,[r6,#{dst+o}];' for o in range(0, n, 8))

        def pool(bid, base, slot, minimum, tag):
            # Same plausibility rules as S27 for frame memory; invalid -> slot reg 0.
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

        record = ''
        for j, bid in enumerate(DESC_IDS):
            start, end = POOL_WORDS
            record += f'{constant("r12",POOL+bid*ID_STRIDE+start*4)}' + copy(POOL_AT+j*0x20, (end-start)*4)
        for k, word in enumerate((9, 10)):
            tag = f'dsc{k}'
            record += (f'{constant("r12",POOL+0x1b*ID_STRIDE+word*4)}ldr.w r12,[r12];'
                       f'{constant("r0",0xc0000000)}cmp r12,r0;blo {tag}skip;'
                       f'{constant("r0",0xdfffffc0)}cmp r12,r0;bhi {tag}skip;'
                       f'tst r12,#3;bne {tag}skip;' + copy(DESC_AT+k*0x40, 0x40) + f'{tag}skip:')
        slot_regs = {0x1b: ('r8', 'r9'), 0x20: ('r10', 'r11')}
        n = 0
        for bid, offsets in FP_POOLS:
            base, slot = slot_regs[bid]
            record += f'cmp {slot},#0;beq fp{bid:x}skip;'
            for k in (0, 1):
                for off in offsets:
                    record += (f'mov r0,{base};' + (f'add r0,{slot};' if k else '') +
                               f'{constant("r1",off)}add r0,r1;str r0,[sp,#0x64];movs r1,#64;{s20.call(CACHE_CI)}'
                               f'ldr.w r12,[sp,#0x64];' + copy(FP_AT+n*FP_BYTES, FP_BYTES))
                    n += 1
            record += f'fp{bid:x}skip:'
            n = 6
        windows = ''
        for w, at in enumerate(WINDOW_SAMPLES):
            windows += f'cmp r5,#{at};bne win{w}skip;cmp r9,#0;beq win{w}skip;'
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
        return assemble(f'''
            push {{r3,r4,r5,r6,r7,r8,r9,r10,r11,lr}};sub sp,#0x100;mov r7,r0;
            mov r0,sp;movw r1,#0x100;{s20.call(s20.MEMSET)}
            {constant('r0',strings_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            and r0,r7,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt digit;adds r0,#7;digit:strb r0,[sp,#0x35];
            {constant('r0',FIRST_DELAY_MS)}{arm(DLY)}str r0,[sp,#0x68];cmp r0,#0;bne done;
            {pool(0x1b,'r8','r9',FP_POOLS[0][1][-1]+0x40,'p1b')}
            {pool(0x20,'r10','r11',FP_POOLS[1][1][-1]+0x40,'p20')}
            {constant('r0',TOTAL)}movs r1,#0;{s20.call(MALLOC)}movs r4,r0;bne have;
            {constant('r0',FAIL_MAGIC)}str r0,[sp,#0x40];str r7,[sp,#0x44];
            {constant('r0',TOTAL)}str r0,[sp,#0x48];
            {openfile('done')}{write('add r1,sp,#0x40;',0x20)}b close_nofree;
            have:mov r0,r4;{constant('r1',TOTAL)}{s20.call(s20.MEMSET)}
            {constant('r0',MAGIC)}str r0,[r4];str r7,[r4,#4];
            movs r0,#{SAMPLES};str r0,[r4,#8];movs r0,#{INTERVAL_MS};str r0,[r4,#12];
            movw r0,#{RECORD};str r0,[r4,#16];
            movs r0,#1;cmp r9,#0;beq h1;orr r0,r0,#2;h1:cmp r11,#0;beq h2;orr r0,r0,#4;h2:str r0,[r4,#20];
            str r8,[r4,#24];str r9,[r4,#28];str r10,[r4,#32];str r11,[r4,#36];
            movs r0,#{WINDOW_SAMPLES[0]};str r0,[r4,#40];movs r0,#{WINDOW_SAMPLES[1]};str r0,[r4,#44];
            {constant('r0',WINDOW)}str r0,[r4,#48];{constant('r0',TOTAL)}str r0,[r4,#56];
            movs r5,#0;
            loop:movw r0,#{RECORD};mul r6,r5,r0;adds r6,#{HEADER};add r6,r4;
            str r5,[r6];ldr r0,[sp,#0x68];str r0,[r6,#4];
            {record}
            {windows}
            {constant('r0',INTERVAL_MS)}{arm(DLY)}str r0,[sp,#0x68];
            adds r5,#1;cmp r0,#0;bne sampled;cmp r5,#{SAMPLES};blt.w loop;
            sampled:str r5,[r4,#52];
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


LAYOUT = dict(magic='WLS3', failure_magic='WLSF (32-byte header, malloc failed)', header_bytes=HEADER,
              header_words=['magic', 'stacd', 'samples', 'interval_ms', 'record_bytes', 'flags(1 ok,2 0x1b,4 0x20)',
                            '0x1b base', '0x1b slot', '0x20 base', '0x20 slot', 'window sample 0', 'window sample 1',
                            'window bytes', 'samples completed', 'total bytes'],
              record_bytes=RECORD, samples=SAMPLES, interval_ms=INTERVAL_MS, first_delay_ms=FIRST_DELAY_MS,
              pool_words_at=POOL_AT, pool_words=list(range(*POOL_WORDS)), pool_ids=[hex(i) for i in DESC_IDS],
              descriptors_at=DESC_AT, descriptor_bytes=0x40, fingerprints_at=FP_AT, fingerprint_bytes=FP_BYTES,
              fingerprint_order=[f'{hex(bid)} slot{k} +{hex(o)}' for bid, offs in FP_POOLS for k in (0, 1) for o in offs],
              windows_at=WINDOWS_AT, window_bytes=WINDOW, window_offset=hex(WINDOW_OFFSET),
              window_samples=list(WINDOW_SAMPLES), total_bytes=TOTAL)


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    raw, report = s20.build(source, 'fhd', (), False, False, payload)
    report.update(step='S28-diag', camera_verified=False,
                  log_gate='1080p record buffer 0x1b; first descriptor spawns, second create fails on name',
                  log_files='WS<s>.BIN written after sampling; no card I/O during the sampling window',
                  log_layout=LAYOUT,
                  task={'cre': hex(CRE), 'sta': hex(STA), 'delete_on_start_failure': hex(DEL),
                        'exit_and_delete': hex(EXD), 'delay': hex(DLY), 'malloc': hex(MALLOC), 'free': hex(FREE),
                        'cache_clean_invalidate': hex(CACHE_CI), 'name': NAME.rstrip(b'\0').decode(),
                        'priority': 38, 'stack': 8192},
                  limitations=['Capture remains S24: hardware shows ~5 fps good frames, odd smeared frames, freeze after ~3 s',
                               'Sampling is not synchronised to frame completion; fingerprints show when bytes changed',
                               'Cache maintenance uses the native routine; DMA ownership protocol is still unknown'])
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
