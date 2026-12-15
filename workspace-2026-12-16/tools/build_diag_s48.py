# SPDX-License-Identifier: GPL-3.0-or-later
"""S48-diag: full-length sensor serial command journal (setup frames only).

Hardware S47-diag (2026-10-31, reports/s47-diag-camera): channel-8 frames are
0x81, register hi, register lo, data. The 4K mode setup (journal 1088-1122:
registers 0x0000, 0x0024, 0x0038, 0x003d, 0x0042, 0x0054, 0x0093, 0x011b,
0x0251, 0x02b2, 0x0402, 0x042a, 0x0463, 0x04dc, ..., 0x0800, 0x081d, 0x0887,
0x089d, 0x0a2b) was truncated to 15 bytes (0x0000: 24, 0x0054: 32, 0x042a: 27),
and a 13-register group repeats every frame (exposure/gain) and floods a ring.

S48 journals every channel-8 transaction start except those 13 per-frame
registers (0x0003 0x0007 0x001d 0x002c 0x0040 0x0056 0x0402 0x0408 0x059c
0x0880 0x0893 0x08bd 0x08bf, counted only), LINEARLY from boot, 64-byte slots
(byte 0 count, bytes 1..63 low bytes), 1023 slots in 64 KiB at 0xd0386e00
(unused pool 0x1f: never in use in the S31 camera logs; contains S36's proven
scratch). Header slot: 'WSN9', stored, event index + 1 (S37 4K RAW hook),
skipped. Dump A:\\WSN20.BIN (65536 bytes) at 4K record stop.
Decode tools/read_diag_s48.py. 4K = S45 chain, 1080p = S24.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_diag_s36 as s36
import build_diag_s47 as s47
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34
import build_open_gate_s35 as s35
import build_open_gate_s37 as s37
import build_open_gate_s38 as s38
import build_open_gate_s40 as s40
import build_open_gate_s45 as s45
from video_profiles_lab import assemble, constant
from build_diag_s29 import CACHE_CLEAN

SOURCE = s47.SOURCE
SCRATCH, SCRATCH_BYTES = 0xd0386e00, 0x10000
MAGIC = 0x394e5357                                   # 'WSN9'
SLOT, MAX_SLOTS = 64, 1023
AE_REGS = (0x0003, 0x0007, 0x001d, 0x002c, 0x0040, 0x0056, 0x0402, 0x0408, 0x059c, 0x0880, 0x0893, 0x08bd, 0x08bf)
PATH = b'A:\\WSN00.BIN\0\0\0\0'
LAYOUT = {}


def sio_tramp(table_at):
    return f'''
        push {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        ldr r1,[r0,#0x30];cmp r1,#0;bne sdone;
        ldr r1,[r0,#0x1c];{constant('r2', s47.SIO_DATA)}cmp r1,r2;bne sdone;
        {constant('r4', SCRATCH)}{constant('r6', MAGIC)}
        ldr r1,[r4];cmp r1,r6;beq shok;
        movs r1,#0;str r6,[r4];str r1,[r4,#4];str r1,[r4,#8];str r1,[r4,#12];
        shok:ldr r2,[r0,#0x28];cmp r2,#0;beq sdone;ldr r1,[r0,#0x2c];cmp r1,#3;blo sstore;
        ldrb r3,[r2,#2];ldrb r6,[r2,#4];orr r3,r6,r3,lsl #8;
        {constant('r6', table_at)}movs r7,#{len(AE_REGS)};
        stl:ldrh r5,[r6],#2;cmp r5,r3;beq sskip;subs r7,#1;bne stl;
        sstore:ldr r5,[r4,#4];movw r6,#{MAX_SLOTS};cmp r5,r6;bhs sdone;
        adds r7,r5,#1;lsls r7,r7,#6;add r7,r4;
        cmp r1,#255;bls slen;movs r1,#255;slen:strb r1,[r7];
        movs r3,#0;
        scl:cmp r3,r1;bhs scnt;cmp r3,#{SLOT-1};bhs scnt;ldrh.w r6,[r2,r3,lsl #1];adds r3,#1;strb r6,[r7,r3];b scl;
        scnt:adds r5,#1;str r5,[r4,#4];b sdone;
        sskip:ldr r5,[r4,#12];adds r5,#1;str r5,[r4,#12];
        sdone:pop {{r0,r1,r2,r3,r4,r5,r6,r7,lr}};
        push {{r4,r5,r6,lr}};ldrd r2,r1,[r0,#0x2c];movs r5,#0;
        {constant('r12', s47.SIO_RESUME | 1)}bx r12;'''


def raw_tramp():
    return s47.raw_tramp().replace(constant('r4', s47.SCRATCH), constant('r4', SCRATCH)) \
                          .replace(constant('r5', s47.MAGIC), constant('r5', MAGIC))


def payload(logger_at, template_at):
    def _logger(path_at):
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

    table = b''.join(r.to_bytes(2, 'little') for r in AE_REGS)
    probe = assemble(_logger(logger_at + 0x1000), logger_at)
    sio_at = (logger_at + len(probe) + 3) & ~3
    sio_probe = assemble(sio_tramp(sio_at + 0x1000), sio_at)
    raw_at = (sio_at + len(sio_probe) + 3) & ~3
    rawt = assemble(raw_tramp(), raw_at)
    table_at = (raw_at + len(rawt) + 3) & ~3
    path_at = (table_at + len(table) + 3) & ~3
    sio = assemble(sio_tramp(table_at), sio_at)
    logger = assemble(_logger(path_at), logger_at)
    if len(logger) != len(probe) or len(sio) != len(sio_probe):
        raise ValueError('Unstable assembler layout')
    LAYOUT.update(logger=logger_at, sio=sio_at, raw=raw_at, table=table_at, path=path_at)
    return (logger.ljust(sio_at - logger_at, b'\0') + sio.ljust(raw_at - sio_at, b'\0')
            + rawt.ljust(table_at - raw_at, b'\0') + table.ljust(path_at - table_at, b'\0') + PATH)


def build(source, z6):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    if source[s47.SIO_HOOK-b.BASE:s47.SIO_HOOK-b.BASE+8] != s47.SIO_PROLOGUE:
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
    edits.append(b.Edit(s47.SIO_HOOK-b.BASE, s47.SIO_PROLOGUE, jump(LAYOUT['sio']), 'sensor serial FIFO filler hook'))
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
    report.update(step='S48-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw),
                  changed_offsets=[hex(i+b.BASE) for i, (x, y) in enumerate(zip(raw[:-2], image[:-2])) if x != y],
                  hooks={k: hex(v) for k, v in LAYOUT.items()},
                  journal=dict(scratch=hex(SCRATCH), bytes=SCRATCH_BYTES, magic=hex(MAGIC), slot=SLOT, slots=MAX_SLOTS,
                               header=['magic', 'stored', 'event_index_plus_1', 'skipped_per_frame'],
                               skipped_registers=[hex(r) for r in AE_REGS], order='linear from boot'),
                  log_file='A:\\WSN20.BIN (65536 bytes) at 4K record stop',
                  question='full sensor setup frames (photo LV vs 4K) to find the vertical window registers')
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
