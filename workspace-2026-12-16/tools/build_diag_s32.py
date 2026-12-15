# SPDX-License-Identifier: GPL-3.0-or-later
"""S32-diag: S24 capture + 33 ms per-stage write-rate sampler for the live pools.

Hardware S31 (2026-10-31, reports/s31-camera-*): reading 0x8xxxxxxx pools is
safe on the camera. In 1080p open gate every sampled buffer (0x11..0x19, 0x1b,
0x1c, 0x22..0x25, 0x27) changes in snapshots 1-9 and then ALL stop changing
together until record stop (snapshot 19): the whole capture pipeline stalls,
not only the encoder. Stop signature in both modes: 0x26/0x2d/0x2f/0x30/0x31.
4K keeps the same pools live. S31's 0.65 s snapshots cannot show per-stage
frame rate (good 1080p frames arrive at ~5/s, 4K at 29.97/s).

This build samples, every 33 ms for 240 samples (~8-9 s from movie entry), the
16-byte start of slots 0..3 of pools 0x11 0x12 0x13 0x14 0x15 0x16 0x17 0x18
0x19 0x1b 0x1c 0x22 0x23 0x24 0x27 0x28 (base/slot/count from the pool table at
each sample, same plausibility rule as S31, native clean+invalidate before
each read) plus word 11 of each pool. The write rate of each pool then shows
where 29.97 fps becomes ~5 fps and when each stage stops. Gate 'movie_any';
spawner identical to S29-S31. File A:\\WR<k><z>.BIN after sampling; buffer
cleaned (0x101db010) before the card write. Decode with tools/read_diag_s32.py.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
from video_profiles_lab import assemble, constant
from build_diag_s26 import arm, SOURCE, POOL, ID_STRIDE
from build_diag_s27 import CRE, STA, DEL, EXD, DLY
from build_diag_s28 import MALLOC, FREE, CACHE_CI, NAME
from build_diag_s29 import CACHE_CLEAN
from build_diag_s31 import MIN_BASE, MAX_END, spawner

PATH = b'A:\\WR00.BIN\0\0\0\0\0'
FIRST_DELAY_MS, INTERVAL_MS, SAMPLES = 50, 33, 240
POOLS = (0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1b, 0x1c, 0x22, 0x23, 0x24, 0x27, 0x28)
SLOTS, FP_BYTES = 4, 0x10
HEADER = 0x40
INUSE_AT = 0x08
FP_AT = INUSE_AT + 4*len(POOLS)
RECORD = FP_AT + len(POOLS)*SLOTS*FP_BYTES
TOTAL = HEADER + SAMPLES*RECORD
CHUNK = 0x10000
MAGIC, FAIL_MAGIC = 0x36534c57, 0x46534c57      # 'WLS6', 'WLSF'


def payload(logger_at, template_at):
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

        record = ''
        for j, bid in enumerate(POOLS):
            nxt = f'p{bid:x}next'
            record += (f'{constant("r8",POOL+bid*ID_STRIDE)}ldr r0,[r8,#44];str r0,[r6,#{INUSE_AT+4*j}];'
                       f'ldr r0,[r8,#4];{constant("r2",MIN_BASE)}cmp r0,r2;blo {nxt};'
                       f'ldr r1,[r8,#8];adds r3,r0,r1;bcs {nxt};{constant("r2",MAX_END)}cmp r3,r2;bhi {nxt};'
                       f'ldr r2,[r8,#12];cmp r2,#64;blo {nxt};'
                       f'ldr r3,[r8,#20];cmp r3,#0;beq {nxt};cmp r3,#{SLOTS};bls p{bid:x}cok;movs r3,#{SLOTS};p{bid:x}cok:'
                       f'mul r12,r2,r3;cmp r12,r1;bhi {nxt};'
                       f'str r0,[sp,#0x70];str r2,[sp,#0x74];str r3,[sp,#0x78];')
            for k in range(SLOTS):
                record += (f'ldr r0,[sp,#0x78];cmp r0,#{k+1};blo {nxt};'
                           f'ldr r0,[sp,#0x70];ldr r1,[sp,#0x74];' + (f'movs r2,#{k};mla r0,r1,r2,r0;' if k else '') +
                           f'str r0,[sp,#0x7c];movs r1,#64;{s20.call(CACHE_CI)}'
                           f'ldr r0,[sp,#0x7c];add.w r1,r6,#{FP_AT+(j*SLOTS+k)*FP_BYTES};movs r2,#{FP_BYTES};bl wcopy;')
            record += f'{nxt}:'
        chunks = ''
        for at in range(0, TOTAL, CHUNK):
            chunks += write(f'{constant("r1",at)}add r1,r4;', min(CHUNK, TOTAL-at))
        return assemble(f'''
            push {{r3,r4,r5,r6,r7,r8,r9,r10,r11,lr}};sub sp,#0x100;mov r7,r0;
            mov r0,sp;movw r1,#0x100;{s20.call(s20.MEMSET)}
            {constant('r0',strings_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            movs r0,#0x52;tst r7,#0x100;beq kind;movs r0,#0x50;kind:strb r0,[sp,#0x35];
            lsrs r0,r7,#16;and r0,r0,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt digit;adds r0,#7;digit:strb r0,[sp,#0x36];
            str r7,[sp,#0x6c];
            {constant('r0',FIRST_DELAY_MS)}{arm(DLY)}str r0,[sp,#0x68];cmp r0,#0;bne done;
            {constant('r0',TOTAL)}movs r1,#0;{s20.call(MALLOC)}movs r4,r0;bne have;
            {constant('r0',FAIL_MAGIC)}str r0,[sp,#0x40];ldr r0,[sp,#0x6c];str r0,[sp,#0x44];
            {constant('r0',TOTAL)}str r0,[sp,#0x48];
            {openfile('done')}{write('add r1,sp,#0x40;',0x20)}b close_nofree;
            have:mov r0,r4;{constant('r1',TOTAL)}{s20.call(s20.MEMSET)}
            {constant('r0',MAGIC)}str r0,[r4];ldr r0,[sp,#0x6c];str r0,[r4,#4];
            movs r0,#{SAMPLES};str r0,[r4,#8];movs r0,#{INTERVAL_MS};str r0,[r4,#12];
            movw r0,#{RECORD};str r0,[r4,#16];movs r0,#{len(POOLS)};str r0,[r4,#20];
            {constant('r0',TOTAL)}str r0,[r4,#28];
            movs r5,#0;
            loop:movw r0,#{RECORD};mul r6,r5,r0;adds r6,#{HEADER};add r6,r4;
            str r5,[r6];ldr r0,[sp,#0x68];str r0,[r6,#4];
            {record}
            {constant('r0',INTERVAL_MS)}{arm(DLY)}str r0,[sp,#0x68];
            adds r5,#1;cmp r0,#0;bne sampled;cmp r5,#{SAMPLES};blt.w loop;
            sampled:str r5,[r4,#24];
            mov r0,r4;{constant('r1',TOTAL)}{s20.call(CACHE_CLEAN)}
            {openfile('freebuf')}
            {chunks}
            close_done:mov r0,sp;{s20.call(s20.CLOSE)}
            freebuf:mov r0,r4;{s20.call(FREE)}b done;
            close_nofree:mov r0,sp;{s20.call(s20.CLOSE)}
            done:{arm(EXD)}b done;
            wcopy:ldr r3,[r0],#4;str r3,[r1],#4;subs r2,#4;bne wcopy;bx lr;''', task_at)

    # Spawner = hardware-run S29-S31 code; only the body and path differ.
    probe = spawner(logger_at, logger_at+0x1000, logger_at+0x8000, PATH)
    task_at = (logger_at+len(probe)+3) & ~3
    task_probe = body(task_at, task_at+0x8000)
    strings_at = (task_at+len(task_probe)+3) & ~3
    sp = spawner(logger_at, task_at, strings_at, PATH); tk = body(task_at, strings_at)
    if len(sp) != len(probe) or len(tk) != len(task_probe):
        raise ValueError('Unstable assembler layout')
    return sp.ljust(task_at-logger_at, b'\0')+tk.ljust(strings_at-task_at, b'\0')+PATH+NAME


LAYOUT = dict(magic='WLS6', failure_magic='WLSF (32-byte header, malloc failed)', header_bytes=HEADER,
              header_words=['magic', 'stacd', 'samples', 'interval_ms', 'record_bytes', 'pools', 'completed', 'total_bytes'],
              stacd_bits='0-3 slot nibble, 8 preview branch, 9 S19 condition, 16-23 state[0x491] at spawn',
              samples=SAMPLES, interval_ms=INTERVAL_MS, first_delay_ms=FIRST_DELAY_MS,
              pools=[hex(p) for p in POOLS], slots=SLOTS, record_bytes=RECORD, inuse_at=INUSE_AT,
              fingerprints_at=FP_AT, fingerprint_bytes=FP_BYTES, fingerprint_where='slot start',
              read_rule=f'pool base >= {MIN_BASE:#x}, base+bytes <= {MAX_END:#x}, slot >= 64, count >= 1, '
                        f'min(count,{SLOTS})*slot <= bytes; otherwise no read', total_bytes=TOTAL)


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    raw, report = s20.build(source, 'movie_any', (), False, False, payload)
    report.update(step='S32-diag', camera_verified=False,
                  log_gate='1080p or 4K movie, preview or record branch, buffer 0x1b; one live task (WLSAMP)',
                  log_files='WR<P|R><z>.BIN after ~8-9 s of 33 ms samples',
                  log_layout=LAYOUT,
                  task={'cre': hex(CRE), 'sta': hex(STA), 'delete_on_start_failure': hex(DEL),
                        'exit_and_delete': hex(EXD), 'delay': hex(DLY), 'malloc': hex(MALLOC), 'free': hex(FREE),
                        'cache_clean_invalidate': hex(CACHE_CI), 'cache_clean': hex(CACHE_CLEAN),
                        'name': NAME.rstrip(b'\0').decode(), 'priority': 38, 'stack': 8192},
                  limitations=['Capture remains S24 (hardware: ~5 fps, odd smeared frames, frozen after ~4 s)',
                               'Only slot starts of 16 pools; ring pools with more than 4 slots are partly covered',
                               'A 16-byte change marks a write, not a complete frame'])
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
