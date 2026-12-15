# SPDX-License-Identifier: GPL-3.0-or-later
"""S31-diag: S24 capture + per-slot memory fingerprints of every frame-buffer pool.

Hardware S30 (2026-10-31): pool words 9/10 are not descriptor pointers for most
ids, so S30 took almost no fingerprints; the pools that stay in use in both 4K
and 1080p (0x23, 0x27, 0x28, 0x2c) have bases 0x8xxxxxxx, never read so far.
emulator/mmu_probe.py (reports/mmu-probe-control.json): with the firmware's own
page tables 0x80000000-0xbfffffff is mapped, 0x50000000-0x7ffff000 and
0xfffff000 are not (E14).

Every ~0.65 s, 30 snapshots (~20 s):
  * words 0..12 of all 50 pool entries (table 0xc1f1dbe4, stride 0x68);
  * for each pool with base >= 0x80000000, base+bytes <= 0xfff00000, slot >= 64,
    count >= 1 and min(count,4)*slot <= bytes: 16-byte fingerprints of slots
    0..min(count,4)-1 at slot start and slot middle (rounded to 64), each after
    native clean+invalidate 0x101db080. Nothing outside the pool is read.
Gate 'movie_any' (1080p or 4K, preview or record, buffer 0x1b): the logger only
runs in movie mode; photo mode executes the S24 code. File A:\\WH<k><z>.BIN,
k = P/R branch, z = state[0x491] at spawn (NOT the recorded size). Buffer cleaned
with 0x101db010 before the card write. Decode with tools/read_diag_s31.py.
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

PATH = b'A:\\WH00.BIN\0\0\0\0\0'
FIRST_DELAY_MS, INTERVAL_MS, SNAPS, IDS = 100, 650, 30, 0x32
HEADER, ENTRY_WORDS, ENT_AT = 0x40, 13, 0x10
SLOTS, OFFSETS, FP_BYTES = 4, 2, 0x10            # offsets: slot start, slot middle
FP_AT = ENT_AT + IDS * ENTRY_WORDS * 4
SNAP = FP_AT + IDS * SLOTS * OFFSETS * FP_BYTES
TOTAL = HEADER + SNAPS * SNAP
CHUNK = 0x10000
MIN_BASE, MAX_END = 0x80000000, 0xfff00000
MAGIC, FAIL_MAGIC = 0x35534c57, 0x46534c57      # 'WLS5', 'WLSF'


def spawner(logger_at, task_at, strings_at, path=PATH):
    """Hardware-run S29/S30 spawner (gate context packed into stacd); reused by later diags."""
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
            {constant('r0', strings_at+len(path))}ldm r0,{{r0,r1}};str r0,[sp,#0x30];str r1,[sp,#0x34];
            mov r0,sp;{arm(CRE)}cmp r0,#0;ble out;mov r5,r0;
            mov r1,r6;{arm(STA)}cmp r0,#0;bge out;
            mov r6,r0;mov r0,r5;{arm(DEL)}mov r0,r6;
            out:add sp,#0x38;pop {{r4,r5,r6,pc}};''', logger_at)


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

        # Pool plausibility: reads stay inside [base, base+bytes) of a mapped pool.
        per_pool = (f'ldr r0,[r8,#4];{constant("r2",MIN_BASE)}cmp r0,r2;blo nextid;'
                    f'ldr r1,[r8,#8];adds r3,r0,r1;bcs nextid;{constant("r2",MAX_END)}cmp r3,r2;bhi nextid;'
                    f'ldr r2,[r8,#12];cmp r2,#64;blo nextid;'
                    f'ldr r3,[r8,#20];cmp r3,#0;beq nextid;cmp r3,#{SLOTS};bls cok;movs r3,#{SLOTS};cok:'
                    f'mul r12,r2,r3;cmp r12,r1;bhi nextid;'
                    f'str r0,[sp,#0x70];str r2,[sp,#0x74];str r3,[sp,#0x78];')
        for k in range(SLOTS):
            per_pool += f'ldr r0,[sp,#0x78];cmp r0,#{k+1};blo nextid;'
            for o in range(OFFSETS):
                per_pool += 'ldr r0,[sp,#0x70];ldr r1,[sp,#0x74];'
                if k:
                    per_pool += f'movs r2,#{k};mla r0,r1,r2,r0;'
                if o:
                    per_pool += 'lsrs r1,r1,#1;bic r1,r1,#63;add r0,r1;'
                per_pool += (f'str r0,[sp,#0x7c];movs r1,#64;{s20.call(CACHE_CI)}'
                             f'ldr r0,[sp,#0x7c];add.w r1,r11,#{(k*OFFSETS+o)*FP_BYTES};movs r2,#{FP_BYTES};bl wcopy;')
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
            movs r0,#{SNAPS};str r0,[r4,#8];movw r0,#{INTERVAL_MS};str r0,[r4,#12];
            movw r0,#{SNAP};str r0,[r4,#16];movs r0,#{IDS};str r0,[r4,#20];
            {constant('r0',TOTAL)}str r0,[r4,#28];
            movs r5,#0;
            snap:movw r0,#{SNAP};mul r6,r5,r0;adds r6,#{HEADER};add r6,r4;
            str r5,[r6];ldr r0,[sp,#0x68];str r0,[r6,#4];
            movs r7,#0;{constant('r8',POOL)}
            add.w r9,r6,#{ENT_AT};{constant('r11',FP_AT)}add r11,r6;
            idl:mov r0,r8;mov r1,r9;movs r2,#{ENTRY_WORDS*4};bl wcopy;
            {per_pool}
            nextid:adds r7,#1;add r8,r8,#{ID_STRIDE};add r9,r9,#{ENTRY_WORDS*4};
            add r11,r11,#{SLOTS*OFFSETS*FP_BYTES};
            cmp r7,#{IDS};blt.w idl;
            movw r0,#{INTERVAL_MS};{arm(DLY)}str r0,[sp,#0x68];
            adds r5,#1;cmp r0,#0;bne sampled;cmp r5,#{SNAPS};blt.w snap;
            sampled:str r5,[r4,#24];
            mov r0,r4;{constant('r1',TOTAL)}{s20.call(CACHE_CLEAN)}
            {openfile('freebuf')}
            {chunks}
            close_done:mov r0,sp;{s20.call(s20.CLOSE)}
            freebuf:mov r0,r4;{s20.call(FREE)}b done;
            close_nofree:mov r0,sp;{s20.call(s20.CLOSE)}
            done:{arm(EXD)}b done;
            wcopy:ldr r3,[r0],#4;str r3,[r1],#4;subs r2,#4;bne wcopy;bx lr;''', task_at)

    probe = spawner(logger_at, logger_at+0x1000, logger_at+0x8000)
    task_at = (logger_at+len(probe)+3) & ~3
    task_probe = body(task_at, task_at+0x8000)
    strings_at = (task_at+len(task_probe)+3) & ~3
    sp = spawner(logger_at, task_at, strings_at); tk = body(task_at, strings_at)
    if len(sp) != len(probe) or len(tk) != len(task_probe):
        raise ValueError('Unstable assembler layout')
    return sp.ljust(task_at-logger_at, b'\0')+tk.ljust(strings_at-task_at, b'\0')+PATH+NAME


LAYOUT = dict(magic='WLS5', failure_magic='WLSF (32-byte header, malloc failed)', header_bytes=HEADER,
              header_words=['magic', 'stacd', 'snaps', 'interval_ms', 'snap_bytes', 'ids', 'completed', 'total_bytes'],
              stacd_bits='0-3 slot nibble, 8 preview branch, 9 S19 condition, 16-23 state[0x491] at spawn',
              snaps=SNAPS, interval_ms=INTERVAL_MS, first_delay_ms=FIRST_DELAY_MS, ids=IDS, snap_bytes=SNAP,
              entries_at=ENT_AT, entry_words=ENTRY_WORDS, fingerprints_at=FP_AT, slots=SLOTS,
              offsets=['slot start', 'slot middle (slot/2 & ~63)'], fingerprint_bytes=FP_BYTES,
              read_rule=f'pool base >= {MIN_BASE:#x}, base+bytes <= {MAX_END:#x}, slot >= 64, count >= 1, '
                        f'min(count,{SLOTS})*slot <= bytes; otherwise no read', total_bytes=TOTAL)


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    raw, report = s20.build(source, 'movie_any', (), False, False, payload)
    report.update(step='S31-diag', camera_verified=False,
                  log_gate='1080p or 4K movie, preview or record branch, buffer 0x1b; one live task (WLSAMP)',
                  log_files='WH<P|R><z>.BIN after ~20 s of RAM snapshots',
                  log_layout=LAYOUT,
                  task={'cre': hex(CRE), 'sta': hex(STA), 'delete_on_start_failure': hex(DEL),
                        'exit_and_delete': hex(EXD), 'delay': hex(DLY), 'malloc': hex(MALLOC), 'free': hex(FREE),
                        'cache_clean_invalidate': hex(CACHE_CI), 'cache_clean': hex(CACHE_CLEAN),
                        'name': NAME.rstrip(b'\0').decode(), 'priority': 38, 'stack': 8192},
                  limitations=['Capture remains S24 (hardware: ~5 fps, odd smeared frames, frozen after ~3.5 s)',
                               'Pool words 1/2/3/5 = base/bytes/slot/count are inferred from S24-diag',
                               '0x8xxxxxxx mapping shown in QEMU page tables, not yet read on camera'])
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
