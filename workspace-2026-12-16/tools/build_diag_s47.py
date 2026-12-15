# SPDX-License-Identifier: GPL-3.0-or-later
"""S47-diag: S45's 4K chain + journal of every sensor serial (channel 8) command.

Hardware S45 (2026-10-31): the whole ISP chain carries 3728 rows but input
rows >= ~3174 are empty (pink band); S46-diag showed the blob2 "setting
blocks" are per-column black-level calibration, not the readout window. The
sensor is programmed over serial channel 8 (0x2c0a0800): frames 0x81, address
hi, address lo, data... The FIFO filler 0x1006990c(ctx) sends halfwords from
[ctx+0x28], count [ctx+0x2c], position [ctx+0x30], data register [ctx+0x1c].

Hook 0x1006990c (8 PC-independent bytes: push {r4-r6,lr}; ldrd r2,r1,[r0,#0x2c];
movs r5,#0 -> ldr.w pc,[pc] + trampoline): when [ctx+0x30] == 0 and
[ctx+0x1c] == 0x2c0a0800, store one 16-byte slot (length byte + first 15 low
bytes of the halfwords) in scratch 0xd0395e00 (4 KiB, used safely by S36-diag
on camera). Header: magic, total count, event index+1, unused. Slots 0..127 =
ring of the latest commands; once the S37 RAW-window hook rewrites the 4K
window (event), slots 128..252 record the next 125 commands linearly.
At 4K record stop (gate 'record', size 2) the logger cleans the scratch from
the data cache and writes A:\\WSN20.BIN (4096 bytes). Decode
tools/read_diag_s47.py. 4K = S45 chain (S33/34/35/37/38/40/45), 1080p = S24.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_diag_s36 as s36
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34
import build_open_gate_s35 as s35
import build_open_gate_s37 as s37
import build_open_gate_s38 as s38
import build_open_gate_s40 as s40
import build_open_gate_s45 as s45
from video_profiles_lab import assemble, constant
from build_diag_s29 import CACHE_CLEAN

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
SIO_HOOK, SIO_PROLOGUE, SIO_RESUME = 0x1006990c, bytes.fromhex('70b5d0e90b210025'), 0x10069914
SIO_DATA = 0x2c0a0800
SCRATCH, SCRATCH_BYTES = s36.SCRATCH, s36.SCRATCH_BYTES
MAGIC = 0x384e5357                                   # 'WSN8'
PRE, POST, SLOT, HEAD = 128, 125, 16, 16
PATH = b'A:\\WSN00.BIN\0\0\0\0'
LAYOUT = {}


def sio_tramp():
    return f'''
        push {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        ldr r1,[r0,#0x30];cmp r1,#0;bne sdone;
        ldr r1,[r0,#0x1c];{constant('r2', SIO_DATA)}cmp r1,r2;bne sdone;
        {constant('r4', SCRATCH)}{constant('r6', MAGIC)}
        ldr r1,[r4];cmp r1,r6;beq shok;
        movs r1,#0;str r6,[r4];str r1,[r4,#4];str r1,[r4,#8];str r1,[r4,#12];
        shok:ldr r5,[r4,#4];ldr r6,[r4,#8];cmp r6,#0;beq spre;
        subs r7,r5,r6;adds r7,#1;cmp r7,#{POST};bhs sdone;adds r7,#{PRE};b sslot;
        spre:and r7,r5,#{PRE-1};
        sslot:lsls r7,r7,#4;adds r7,#{HEAD};add r7,r4;
        ldr r1,[r0,#0x2c];cmp r1,#255;bls slen;movs r1,#255;slen:strb r1,[r7];
        ldr r2,[r0,#0x28];cmp r2,#0;beq scnt;movs r3,#0;
        scl:cmp r3,r1;bhs scnt;cmp r3,#{SLOT-1};bhs scnt;ldrh.w r6,[r2,r3,lsl #1];adds r3,#1;strb r6,[r7,r3];b scl;
        scnt:adds r5,#1;str r5,[r4,#4];
        sdone:pop {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        push {{r4,r5,r6,lr}};ldrd r2,r1,[r0,#0x2c];movs r5,#0;
        {constant('r12', SIO_RESUME | 1)}bx r12;'''


def raw_tramp():
    """S37 trampoline plus the journal event on the 4K-window match path."""
    copy = lambda src, dst: ''.join(f'ldrh r3,[{src},#{o}];strh r3,[sp,#{dst+o}];' for o in range(0, 16, 2))  # noqa: E731
    x0, y0, w, rows = s37.MODE13
    return f'''
        push {{r0,r1,r2,r3,r4,r5,r12,lr}};sub sp,#32;
        ldrb r3,[r1];cmp r3,#{x0};bne rpass;
        ldrh r3,[r1,#2];cmp r3,#{y0};bne rpass;
        ldrh r3,[r1,#4];movw r4,#{w};cmp r3,r4;bne rpass;
        ldrh r3,[r1,#6];movw r4,#{rows};cmp r3,r4;bne rpass;
        {constant('r4', SCRATCH)}ldr r3,[r4];{constant('r5', MAGIC)}cmp r3,r5;bne rnoev;
        ldr r3,[r4,#8];cmp r3,#0;bne rnoev;ldr r3,[r4,#4];adds r3,#1;str r3,[r4,#8];
        rnoev:ldr r1,[sp,#36];
        {copy('r1', 0)}
        movs r3,#{s37.MODE21_Y0};strh r3,[sp,#2];movw r3,#{s37.MODE21_ROWS};strh r3,[sp,#6];
        mov r1,sp;
        ldr r2,[sp,#40];tst r2,#1;bne r2keep;ldrh r3,[r2,#2];cmp r3,#{y0};bne r2keep;
        mov r5,r2;{copy('r5', 16)}movs r3,#{s37.MODE21_Y0};strh r3,[sp,#18];add r2,sp,#16;
        r2keep:ldr r0,[sp,#32];
        bl rcallorig;
        str r0,[sp,#32];add sp,#32;pop {{r0,r1,r2,r3,r4,r5,r12,pc}};
        rpass:add sp,#32;pop {{r0,r1,r2,r3,r4,r5,r12,lr}};
        rcallorig:push {{r4,r5,r6,lr}};mov r4,r2;{constant('r2', s36.RAW_BLOCK)}ldrh r3,[r1,#2];
        {constant('r12', s36.RESUME | 1)}bx r12;'''


def payload(logger_at, template_at):
    def logger_code(path_at):
        write = (f'movs r0,#0;str r0,[sp,#0x60];ldr r0,[sp,#8];{constant("r1", SCRATCH)}'
                 f'{constant("r2", SCRATCH_BYTES)}add r3,sp,#0x60;{s20.call(s20.WRITE)}')
        return f'''
            push {{r3,r4,r5,r6,r7,lr}};sub sp,#0x80;mov r5,r1;
            ldrb.w r0,[r5,#0x491];cmp r0,#2;bne lout;
            {constant('r4', SCRATCH)}{constant('r6', MAGIC)}ldr r0,[r4];cmp r0,r6;bne lout;
            mov r0,r4;{constant('r1', SCRATCH_BYTES)}{s20.call(CACHE_CLEAN)}
            mov r0,sp;movs r1,#0x30;{s20.call(s20.MEMSET)}mvn r0,#0;str r0,[sp,#8];
            {constant('r0', path_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            movs r0,#0x32;strb r0,[sp,#0x36];
            mov r0,sp;add r1,sp,#0x30;{s20.call(s20.PATH_SET)}
            mov r0,sp;movw r1,#{s20.OPEN_FLAGS};movs r2,#0;{s20.call(s20.OPEN)}
            {constant('r1', s20.FILE_OK)}cmp r0,r1;bne lout;
            {write}
            mov r0,sp;{s20.call(s20.CLOSE)}
            lout:add sp,#0x80;pop {{r3,r4,r5,r6,r7,pc}};'''

    probe = assemble(logger_code(logger_at + 0x1000), logger_at)
    sio_at = (logger_at + len(probe) + 3) & ~3
    sio = assemble(sio_tramp(), sio_at)
    raw_at = (sio_at + len(sio) + 3) & ~3
    rawt = assemble(raw_tramp(), raw_at)
    path_at = (raw_at + len(rawt) + 3) & ~3
    logger = assemble(logger_code(path_at), logger_at)
    if len(logger) != len(probe):
        raise ValueError('Unstable assembler layout')
    LAYOUT.update(logger=logger_at, sio=sio_at, raw=raw_at, path=path_at)
    return (logger.ljust(sio_at - logger_at, b'\0') + sio.ljust(raw_at - sio_at, b'\0')
            + rawt.ljust(path_at - raw_at, b'\0') + PATH)


def build(source, z6):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    if source[SIO_HOOK-b.BASE:SIO_HOOK-b.BASE+8] != SIO_PROLOGUE:
        raise ValueError('0x1006990c prologue changed')
    if source[s36.HOOK-b.BASE:s36.HOOK-b.BASE+8] != s36.HOOK_PROLOGUE:
        raise ValueError('0x101159d8 prologue changed')
    if source[s35.TBB-b.BASE:s35.TBB-b.BASE+10] != s35.STOCK_TBB:
        raise ValueError('0x1011b6c0 tbb changed')
    s33.check_firmware_facts(source)
    raw, report = s20.build(source, 'record', (), False, False, payload)
    jump = lambda at: bytes.fromhex('dff800f0') + (at | 1).to_bytes(4, 'little')  # noqa: E731
    edits = [b.Edit(s33.MODE_TABLE+row*s33.ROW+column-b.BASE, bytes([column]), bytes([mode]),
                    f'S33 sensor mode table row {row}: column {column} -> mode {mode}')
             for row in range(3) for column, mode in s33.COLUMNS.items()]
    edits.append(b.Edit(s34.SITE-b.BASE, s34.OLD, s34.NEW, 'S34: 4K types 4/8 full size -> 5600x3728'))
    edits.append(b.Edit(s35.TBB+s35.REQUEST-b.BASE, bytes([s35.OLD]), bytes([s35.NEW]), 'S35 request 5 block'))
    edits.append(b.Edit(s36.HOOK-b.BASE, s36.HOOK_PROLOGUE, jump(LAYOUT['raw']), 'S37 RAW-window hook + journal event'))
    edits.append(b.Edit(SIO_HOOK-b.BASE, SIO_PROLOGUE, jump(LAYOUT['sio']), 'sensor serial FIFO filler hook (journal)'))
    edits += [b.Edit(s38.TABLE+r*s38.RECORD+4-b.BASE, s38.OLD_H.to_bytes(2, 'little'), s38.NEW_H.to_bytes(2, 'little'),
                     f'S38 record {r} height 3728') for r in s38.RECORDS]
    edits += [b.Edit(a-b.BASE, s40.OLD_H.to_bytes(2, 'little'), s40.NEW_H.to_bytes(2, 'little'), f'S40 {k}')
              for k, a in s40.SITES.items()]
    edits += [b.Edit(s45.Z50_REC+lo-b.BASE, raw[s45.Z50_REC+lo-b.BASE:s45.Z50_REC+hi-b.BASE],
                     z6[s45.Z6_REC+lo-b.BASE:s45.Z6_REC+hi-b.BASE], f'S45 T2 type 8 +{lo:#x}..{hi:#x} <- Z6')
              for lo, hi in s45.RANGES]
    image, _ = b.apply_patch(raw, edits, b'', expected_sha256=b.sha(raw), base=b.BASE, capacity=len(raw)-2)
    if len(image) != len(raw) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S47-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw),
                  changed_offsets=[hex(i+b.BASE) for i, (x, y) in enumerate(zip(raw[:-2], image[:-2])) if x != y],
                  hooks=dict(sio=dict(site=hex(SIO_HOOK), trampoline=hex(LAYOUT['sio']), resume=hex(SIO_RESUME)),
                             raw=dict(site=hex(s36.HOOK), trampoline=hex(LAYOUT['raw']))),
                  journal=dict(scratch=hex(SCRATCH), bytes=SCRATCH_BYTES, magic=hex(MAGIC), head=HEAD, slot=SLOT,
                               pre_ring=PRE, post=POST, header=['magic', 'total', 'event_index_plus_1', 'unused'],
                               slot_layout='byte 0 = halfword count (cap 255), bytes 1..15 = low bytes of halfwords'),
                  log_file='A:\\WSN20.BIN (4096 bytes) at 4K record stop',
                  question='which sensor serial commands set the vertical readout window in 4K')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--z6', type=Path, default=s45.Z6)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    z6 = a.z6.read_bytes()
    if b.sha(z6) != s45.Z6_SHA:
        p.error('Z6 EG hash mismatch')
    image, report = build(a.source.read_bytes(), z6); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
