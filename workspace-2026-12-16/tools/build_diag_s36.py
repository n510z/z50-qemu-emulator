# SPDX-License-Identifier: GPL-3.0-or-later
"""S36-diag: S35's 4K changes + a hook on the RAW-block writer 0x101159d8.

Hardware S34/S35-diag (2026-10-31): the TG runs sensor mode 21 (3728 rows),
but the RAW block keeps 0x20068508 = 0x00ba0038 / 0x2006850c = 5600x3174.
0x101159d8(r0, r1, r2) writes those registers straight from *r1 / *r2; no
bl/blx or pointer to it exists in the EG, so the caller is found only at run time.

Hook: the first 8 bytes of 0x101159d8 (push; mov r4,r2; ldr r2,=0x20068500;
ldrh r3,[r1,#2]) become `ldr.w pc,[pc]` + trampoline address (the EG is
>16 MiB from the appended block). The trampoline, when ARMED, appends one
0x40-byte entry to a scratch ring: LR (caller), r0, r1, r2, 32 bytes of *r1,
16 bytes of *r2 (pointers dereferenced only if 0xc0000000..0xdfffffff and
word aligned), then replays the four displaced instructions and returns to
0x101159e0. Unarmed it only reads the arm word.

Scratch = last 4 KiB of pool 0x1f slot 2 (0xd0395e00): never written in the
S31/S32 hardware logs in 4K, 1080p or after stop; guest stores there succeed
in QEMU (reports/guest-store-probe-scratch.json), whereas the EG image region
is read-only (data abort at 0x11e13860, reports/guest-store-probe.json).

Arm/dump (gate 'movie_any', buffer 0x1b): preview branch ([state+4] != 0) arms
(once) and clears the count; record branch at stop ([state+4] == 0) cleans the
scratch from the data cache, writes A:\\WHK<z>0.BIN (4 KiB) and disarms. Photo
mode never arms. 4K = S35; 1080p = S24 (diagnostic only).
Decode: tools/read_diag_s36.py.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34
import build_open_gate_s35 as s35
from video_profiles_lab import assemble, constant
from build_diag_s29 import CACHE_CLEAN

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
HOOK = 0x101159d8
HOOK_PROLOGUE = bytes.fromhex('70b51446d74a4b88')   # push {r4-r6,lr}; mov r4,r2; ldr r2,[pc,#0x35c]; ldrh r3,[r1,#2]
RAW_BLOCK = 0x20068500                               # literal loaded by the displaced ldr
RESUME = 0x101159e0
SCRATCH, SCRATCH_BYTES = 0xd0395e00, 0x1000
ARMED = 0x41524d36                                   # 'ARM6' little endian-ish tag
ENTRY, ENTRIES, HEAD = 0x40, 60, 0x10
PATH = b'A:\\WHK00.BIN\0\0\0\0'


LAYOUT = {}


def payload(logger_at, template_at):
    def logger_code(path_at):
        write =(f'movs r0,#0;str r0,[sp,#0x60];ldr r0,[sp,#8];{constant("r1",SCRATCH)}'
                 f'{constant("r2",SCRATCH_BYTES)}add r3,sp,#0x60;{s20.call(s20.WRITE)}')
        logger = f'''
            push {{r3,r4,r5,r6,r7,lr}};sub sp,#0x80;mov r5,r1;
            {constant('r4',SCRATCH)}{constant('r6',ARMED)}
            ldr r0,[r5,#4];cbz r0,dump;
            ldr r0,[r4];cmp r0,r6;beq out;
            movs r0,#0;str r0,[r4,#4];str r6,[r4];b out;
            dump:ldr r0,[r4];cmp r0,r6;bne out;
            ldrb.w r0,[r5,#0x491];str r0,[r4,#8];
            mov r0,r4;{constant('r1',SCRATCH_BYTES)}{s20.call(CACHE_CLEAN)}
            mov r0,sp;movs r1,#0x30;{s20.call(s20.MEMSET)}mvn r0,#0;str r0,[sp,#8];
            {constant('r0',path_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            ldrb.w r0,[r5,#0x491];and r0,r0,#0xf;adds r0,#0x30;strb r0,[sp,#0x36];
            mov r0,sp;add r1,sp,#0x30;{s20.call(s20.PATH_SET)}
            mov r0,sp;movw r1,#{s20.OPEN_FLAGS};movs r2,#0;{s20.call(s20.OPEN)}
            {constant('r1',s20.FILE_OK)}cmp r0,r1;bne disarm;
            {write}
            mov r0,sp;{s20.call(s20.CLOSE)}
            disarm:movs r0,#0;str r0,[r4];
            out:add sp,#0x80;pop {{r3,r4,r5,r6,r7,pc}};'''
        return logger

    def tramp_code():
        def guarded(sp_off, dst, words, tag):
            # r0 = saved pointer; copied only when 0xc0000000..0xdfffffff and word aligned
            return (f'ldr r0,[sp,#{sp_off}];lsrs r1,r0,#28;cmp r1,#0xc;blo {tag};cmp r1,#0xd;bhi {tag};'
                    f'tst r0,#3;bne {tag};' +
                    ''.join(f'ldr r1,[r0,#{4*i}];str r1,[r3,#{dst+4*i}];' for i in range(words)) + f'{tag}:')
        return f'''
            push {{r0,r1,r2,r3,r4,r5,r12,lr}};
            {constant('r4',SCRATCH)}ldr r5,[r4];{constant('r3',ARMED)}cmp r5,r3;bne hskip;
            ldr r5,[r4,#4];cmp r5,#{ENTRIES};bhs hskip;
            lsls r3,r5,#6;add r3,r4;adds r3,#{HEAD};
            ldr r0,[sp,#28];str r0,[r3];ldr r0,[sp];str r0,[r3,#4];
            ldr r0,[sp,#4];str r0,[r3,#8];ldr r0,[sp,#8];str r0,[r3,#12];
            {guarded(4, 0x10, 8, 'g1')}
            {guarded(8, 0x30, 4, 'g2')}
            adds r5,#1;str r5,[r4,#4];
            hskip:pop {{r0,r1,r2,r3,r4,r5,r12,lr}};
            push {{r4,r5,r6,lr}};mov r4,r2;{constant('r2',RAW_BLOCK)}ldrh r3,[r1,#2];
            {constant('r12',RESUME|1)}bx r12;'''

    # Layout: logger, trampoline, path string; two passes so literal addresses are final.
    probe_logger = assemble(logger_code(logger_at+0x1000), logger_at)
    tramp_at = (logger_at + len(probe_logger) + 3) & ~3
    tramp = assemble(tramp_code(), tramp_at)
    path_at = (tramp_at + len(tramp) + 3) & ~3
    logger = assemble(logger_code(path_at), logger_at)
    if len(logger) != len(probe_logger):
        raise ValueError('Unstable assembler layout')
    LAYOUT.update(tramp=tramp_at, path=path_at, logger=logger_at)
    return logger.ljust(tramp_at-logger_at, b'\0') + tramp.ljust(path_at-tramp_at, b'\0') + PATH


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    if source[HOOK-b.BASE:HOOK-b.BASE+8] != HOOK_PROLOGUE:
        raise ValueError('0x101159d8 prologue changed')
    lit = ((HOOK+4+2+4) & ~3) + 0x35c            # ldr r2,[pc,#0x35c] at 0x101159dc
    if int.from_bytes(source[lit-b.BASE:lit-b.BASE+4], 'little') != RAW_BLOCK:
        raise ValueError('Displaced literal is not 0x20068500')
    if source[s35.TBB-b.BASE:s35.TBB-b.BASE+10] != s35.STOCK_TBB:
        raise ValueError('0x1011b6c0 tbb changed')
    s33.check_firmware_facts(source)
    raw, report = s20.build(source, 'movie_any', (), False, False, payload)
    edits = [b.Edit(s33.MODE_TABLE+row*s33.ROW+column-b.BASE, bytes([column]), bytes([mode]),
                    f'S33 sensor mode table row {row}: column {column} -> mode {mode}')
             for row in range(3) for column, mode in s33.COLUMNS.items()]
    edits.append(b.Edit(s34.SITE-b.BASE, s34.OLD, s34.NEW, 'S34: 4K types 4/8 full size -> 5600x3728'))
    edits.append(b.Edit(s35.TBB+s35.REQUEST-b.BASE, bytes([s35.OLD]), bytes([s35.NEW]),
                        'S35: request 5 sensor setting block -> blob+0xbece0'))
    hook = bytes.fromhex('dff800f0') + (LAYOUT['tramp'] | 1).to_bytes(4, 'little')   # ldr.w pc,[pc,#0]; .word tramp|1
    edits.append(b.Edit(HOOK-b.BASE, HOOK_PROLOGUE, hook, 'RAW-block writer hook -> trampoline'))
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S36-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw),
                  changed_offsets=[hex(e.offset+b.BASE+i) for e in edits for i in range(len(e.expected))],
                  hook=dict(site=hex(HOOK), trampoline=hex(LAYOUT['tramp']), resume=hex(RESUME),
                            scratch=hex(SCRATCH), scratch_bytes=SCRATCH_BYTES, armed=hex(ARMED),
                            entry_bytes=ENTRY, entries=ENTRIES, head_bytes=HEAD,
                            entry_layout=['lr', 'r0', 'r1', 'r2', '*r1[0:32]', '*r2[0:16]']),
                  log_file='A:\\WHK<z>0.BIN (4 KiB scratch, z = state[0x491]) at record stop',
                  question='which caller passes the RAW window 186/3174 to 0x101159d8')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, indent=2)
    print(json.dumps({'sha256': b.sha(image), 'size': len(image), 'path': str(a.output)}))


if __name__ == '__main__':
    main()
