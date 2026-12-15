# SPDX-License-Identifier: GPL-3.0-or-later
"""S20-diag: S19 plus an SD-card log of the real capture state in movie mode.

S14B, S18 and S19 fail on hardware with an identical green/purple 1080p
recording. The simplest explanation is that the S15-S19 hooks never fire on
the camera: their condition ([0x490]==2, [0x492]>1, [0x1402]==3, ...) was
derived from synthetic emulator state. This build records the real values.

After the S19 frame-buffer builder hook (0x10126074) finishes, whenever
state[0] == 1 (movie), a logger writes A:\\WD<m><id>.BIN:
  m  = '0'+state[0x491] for f4 == 0 (record branch), 'a'+state[0x491] for f4 != 0
  id = buffer id in hex (1B, 20, 2C)
Content: 32-byte header ('WLD1', id, S19 condition result, state and descriptor
pointers), state[0:0x4a0], state[0x1400:0x1410], state[0x2a00:0x2a20],
descriptor[0:0x80]. Each file is overwritten by the latest call.

File API (open 0x102e3646 flags 0x301, write 0x102924fa, close 0x102e36d2,
path 0x102e3642, success 0x04390080) is the one ha1vk's hardware-used Z50
C2.60 patch calls when saving WL-SOUND.CFG.

The gate stays in the hardware-loaded S13 block. The logger and the photo
constants of S19 move to newly appended bytes, reached only in movie mode.
If the camera does not load the appended bytes, movie mode crashes while photo
mode stays stock: return to S13. File I/O inside the capture configuration path
may stall the camera. Diagnostic only, not for normal use.
"""
import argparse
import binascii
import json
from pathlib import Path
import struct

import build_z50 as b
import build_open_gate_s19 as s19
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s19/EG1630SL.BIN'
SOURCE_SHA = 'ebdf01ff797d2480915675286e90ab24d4b18b58aebc517aa5111c3afd050519'
WRAP_AT, WRAP_SIZE = s19.BUFFER_WRAP
MEMSET, PATH_SET, OPEN, WRITE, CLOSE = 0x10173018, 0x102e3642, 0x102e3646, 0x102924fa, 0x102e36d2
OPEN_FLAGS, FILE_OK = 0x301, 0x04390080
STATE_HEAD, STATE_MID, STATE_TAIL, DESC = (0, 0x4a0), (0x1400, 0x10), (0x2a00, 0x20), 0x80
TEMPLATE = b'A:\\WD000.BIN\0\0\0\0'


def call(address):
    return f"{constant('r12', address | 1)}blx r12;"


GATES = {
    'all': '',
    # r1: hardware 2026-10-31 hung after the first log write in movie preview,
    # so log only the 1080p record branch (f4 == 0, size 1), buffer 0x1b.
    'fhd': 'ldr r0,[r5,#4];cbnz r0,out;ldrb.w r0,[r5,#0x491];cmp r0,#1;bne out;cmp r6,#0x1b;bne out;',
    # S21: record branch, buffer 0x1b, 1080p or 4K (4K = working reference).
    'record': 'ldr r0,[r5,#4];cbnz r0,out;ldrb.w r0,[r5,#0x491];cmp r0,#1;beq gok;cmp r0,#2;bne out;'
              'gok:cmp r6,#0x1b;bne out;',
    # S23-diag: S23 fails on entering 1080p movie preview, so log 1080p preview
    # (file WDb1B) and record (WD11B), buffer 0x1b only.
    'fhd_any': 'ldrb.w r0,[r5,#0x491];cmp r0,#1;bne out;cmp r6,#0x1b;bne out;',
    # S24-diag: 1080p record, buffers 0x1b and 0x2c (two files WD11B/WD12C).
    'fhd_pair': 'ldr r0,[r5,#4];cbnz r0,out;ldrb.w r0,[r5,#0x491];cmp r0,#1;bne out;'
                'cmp r6,#0x1b;beq gok;cmp r6,#0x2c;bne out;gok:',
    # S30: 1080p or 4K, preview or record branch, buffer 0x1b (4K = working reference).
    'movie_any': 'ldrb.w r0,[r5,#0x491];cmp r0,#1;beq gok;cmp r0,#2;bne out;gok:cmp r6,#0x1b;bne out;',
}
S23_SHA = '5f993000e945f2a2a178345360b5ac141975653928648899521eae097fd2cb9e'
S24_SHA = '568bd592ed03e9cded386dc5e8fc4756fd88190cc6577d961016b10a6515dbfa'
# S24-diag: frame-buffer pool table (0x100e4dcc/0x100e50d0: base + id*0x68,
# [0] pool, [0x1c] descriptor size, [0x24..] list, [0x64] registered) and a
# 64 KiB heap window around the 0x1b descriptor; header word 6 = window start.
POOL_TABLE, POOL_BYTES = 0xc1f1dbe4, 0x32 * 0x68
HEAP_BEFORE, HEAP_BYTES = 0x8000, 0x10000
REG_CHUNK = 0x100
# S22: sensor-mode chain (0x1010d050 -> 0x1011e0cc -> 0x1011b9c8 -> 0x1011b74c
# -> 0x100d97bc TG 0x20061234..). RAM, not MMIO: request global, sensor cfg
# struct, and all 24 sensor-mode records (0x50 bytes) of the driver blob
# [SENSOR_CTX + 0x14] + 0x8d0, which is not part of the EG module.
SENSOR_REQUEST, SENSOR_CFG, SENSOR_CTX = 0xc18fae0c, 0xc296e8b8, 0xc18faf34
SENSOR_RECORDS, SENSOR_RECORD_SIZE, SENSOR_MODES = 0x8d0, 0x50, 24


def sensor_dump():
    out = ''.join(f"ldr r0,[sp,#8];{constant('r1', a)}mov.w r2,#0x100;add r3,sp,#0x60;{call(WRITE)}"
                  for a in (SENSOR_REQUEST, SENSOR_CFG))
    return out + f'''
        {constant('r1', SENSOR_CTX)}ldr r1,[r1,#0x14];cbz r1,nosens;
        add.w r1,r1,#{SENSOR_RECORDS};ldr r0,[sp,#8];
        mov.w r2,#{SENSOR_RECORD_SIZE * SENSOR_MODES};add r3,sp,#0x60;{call(WRITE)}
        nosens:'''


def register_dump(table_at, count):
    """Copy (address, words) ranges through a stack buffer into the open file."""
    flush = lambda n: f"ldr r0,[sp,#8];add r1,sp,#0x70;{n}add r3,sp,#0x60;{call(WRITE)}"
    return f'''
        {constant('r8', table_at)}{constant('r9', table_at + 8 * count)}mov.w r11,#0;
        rl:cmp r8,r9;bhs rflush;
        ldr r10,[r8],#4;ldr r7,[r8],#4;
        rw:ldr r0,[r10],#4;add r1,sp,#0x70;str.w r0,[r1,r11];add.w r11,r11,#4;
        cmp r11,#{REG_CHUNK};bne rn;
        {flush(f'mov.w r2,#{REG_CHUNK};')}mov.w r11,#0;
        rn:subs r7,#1;bne rw;b rl;
        rflush:cmp r11,#0;beq rdone;
        {flush('mov r2,r11;')}
        rdone:'''


def pool_dump():
    return (f"ldr r0,[sp,#8];{constant('r1', POOL_TABLE)}movw r2,#{POOL_BYTES};add r3,sp,#0x60;{call(WRITE)}"
            f"ldr r0,[sp,#8];ldr r1,[sp,#0x58];mov.w r2,#{HEAP_BYTES};add r3,sp,#0x60;{call(WRITE)}")


def blocks(source, photo, gate='all', ranges=(), sensor=False, pool=False, payload=None, *, archival=False):
    """payload(logger_at, template_at) -> bytes replaces the in-path logger
    (same call ABI: r0 descriptor, r1 state, r2 buffer id, r3 S19 condition)."""
    narrow = GATES[gate]
    append_at = b.BASE + len(source) - 2
    consts_at = append_at
    template_at = consts_at + 0x28
    table_at = template_at + len(TEMPLATE)
    logger_at = table_at + 8 * len(ranges)
    flags = ''.join(f'cmp r2,#{f};beq wide;' for f in s19.WIDE_STRIDE_FLAGS)
    wrap = assemble(f'''
        push {{r4,r5,r6,r7,r8,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {constant('r12', s19.BUFFER_TRAMP[0] | 1)}blx r12;
        mov r0,r5;bl #{s19.COND[0]};mov r8,r0;cbz r0,done;
        {constant('r0', consts_at)}add.w r1,r4,#0x18;
        ldm r0!,{{r2,r3,r7,r12,lr}};stm r1!,{{r2,r3,r7,r12,lr}};
        add.w r1,r4,#0x34;
        ldm r0!,{{r2,r3,r7,r12,lr}};stm r1!,{{r2,r3,r7,r12,lr}};
        movw r7,#{photo['stride']};movw r3,#{photo['height']};
        cmp r6,#0x20;beq calc;
        add.w r2,r5,#0x2000;ldrb.w r2,[r2,#0xa16];{flags}b calc;
        wide:movw r7,#{photo['wide_stride']};movw r3,#{photo['wide_height']};
        calc:strh r7,[r4,#0x1a];strh r7,[r4,#0x1c];
        cmp r6,#0x2c;beq done;
        ldr r2,[r4,#0x2c];mla r2,r7,r3,r2;adds r2,#0xf;bic r2,r2,#0xf;str r2,[r4,#0x30];
        done:ldrb r0,[r5];cmp r0,#1;bne out;{narrow}
        mov r0,r4;mov r1,r5;mov r2,r6;mov r3,r8;{call(logger_at)}
        out:pop {{r4,r5,r6,r7,r8,pc}};''', WRAP_AT)
    if len(wrap) > WRAP_SIZE:
        raise ValueError(f'Gate wrapper needs {len(wrap)} > {WRAP_SIZE} bytes')
    writes = ''.join(
        f"ldr r0,[sp,#8];{src}mov.w r2,#{n};add r3,sp,#0x60;{call(WRITE)}"
        for src, n in ((f'add r1,sp,#0x40;', 0x20),
                       (f'add.w r1,r5,#{STATE_HEAD[0]};', STATE_HEAD[1]),
                       (f'add.w r1,r5,#{STATE_MID[0]};', STATE_MID[1]),
                       (f'add.w r1,r5,#{STATE_TAIL[0]};', STATE_TAIL[1]),
                       ('mov r1,r4;', DESC)))
    regs = register_dump(table_at, len(ranges)) if ranges else ''
    regs += sensor_dump() if sensor else ''
    regs += pool_dump() if pool else ''
    window = (f'lsrs r0,r4,#12;lsls r0,r0,#12;sub.w r0,r0,#{HEAP_BEFORE};str r0,[sp,#0x58];' if pool else
              'movs r0,#0;str r0,[sp,#0x58];')
    # Header word 5: driver blob pointer (0 if absent) when sensor data is logged.
    blob = f"{constant('r0', SENSOR_CTX)}ldr r0,[r0,#0x14];" if sensor else 'movs r0,#0;'
    saved, frame = 'r4,r5,r6,r7,r8,r9,r10,r11', 0x174
    header_tail = f'{blob}str r0,[sp,#0x54];{window}movs r0,#0;str r0,[sp,#0x5c];'
    if archival and not pool:
        # Reproduce archived S20..S23 diagnostics byte-for-byte in native tests.
        # S20 predates the register scratch area, S21 reuses the zero from
        # header word 5. S22/S23 clear r0 only once after the sensor pointer.
        if not ranges and not sensor:
            saved, frame = 'r4,r5,r6,r7', 0x6c
        zero = 'movs r0,#0;' if sensor else ''
        header_tail = f'{blob}str r0,[sp,#0x54];{zero}str r0,[sp,#0x58];str r0,[sp,#0x5c];'
    logger = assemble(f'''
        push {{{saved},lr}};sub sp,#{frame};
        mov r4,r0;mov r5,r1;mov r6,r2;mov r7,r3;
        mov r0,sp;movs r1,#0x30;{call(MEMSET)}
        mvn r0,#0;str r0,[sp,#8];
        {constant('r0', template_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
        ldr r0,[r5,#4];ldrb.w r1,[r5,#0x491];cbz r0,rec;adds r1,#0x61;b mode;
        rec:adds r1,#0x30;
        mode:strb r1,[sp,#0x35];
        lsrs r0,r6,#4;and r0,r0,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt hi;adds r0,#7;
        hi:strb r0,[sp,#0x36];
        and r0,r6,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt lo;adds r0,#7;
        lo:strb r0,[sp,#0x37];
        mov r0,sp;add r1,sp,#0x30;{call(PATH_SET)}
        mov r0,sp;movw r1,#{OPEN_FLAGS};movs r2,#0;{call(OPEN)}
        {constant('r1', FILE_OK)}cmp r0,r1;bne out;
        {constant('r0', 0x31444c57)}str r0,[sp,#0x40];str r6,[sp,#0x44];str r7,[sp,#0x48];
        str r5,[sp,#0x4c];str r4,[sp,#0x50];{header_tail}
        {writes}{regs}
        mov r0,sp;{call(CLOSE)}
        out:add sp,#{frame};pop {{{saved},pc}};''', logger_at)
    if payload is not None:
        logger = payload(logger_at, template_at)
    table = b''.join(struct.pack('<2I', a, n) for a, n in ranges)
    append = (photo['head'] + photo['tail']).ljust(0x28, b'\0') + TEMPLATE + table + logger
    append = append.ljust((len(append) + 3) & ~3, b'\0')
    return wrap, append, dict(consts=hex(consts_at), template=hex(template_at), logger=hex(logger_at),
                              logger_bytes=len(logger), wrap_bytes=len(wrap))


def build(source, gate='all', ranges=(), sensor=False, pool=False, payload=None, *, archival=False):
    source_sha = b.sha(source)
    if source_sha not in (SOURCE_SHA, S23_SHA, S24_SHA) or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S19, S23 or S24 decoded EG (outside the gate they equal S19)')
    photo = s19.photo_outputs(s19.load_image(s19.SOURCE))
    old = source[WRAP_AT-b.BASE:WRAP_AT-b.BASE+WRAP_SIZE]
    wrap, append, layout = blocks(source, photo, gate, ranges, sensor, pool, payload, archival=archival)
    if old[0x80:0x80+0x28] != photo['head'] + photo['tail']:
        raise ValueError('S19 constants not where expected')
    edits = [b.Edit(WRAP_AT-b.BASE, old, wrap.ljust(WRAP_SIZE, b'\0'),
                    'S19 buffer hook + movie-mode log gate (constants moved to appended block)')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=source_sha,
                                 base=b.BASE, capacity=len(source)-2+len(append))
    if len(image) != len(source) + len(append) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    if image[:WRAP_AT-b.BASE] != source[:WRAP_AT-b.BASE]:
        raise ValueError('Unexpected change before the gate block')
    step = 'S24-diag' if source_sha == S24_SHA else 'S23-diag' if source_sha == S23_SHA else 'S22-diag' if sensor else \
        {'all': 'S20-diag', 'fhd': 'S20-diag-r1', 'record': 'S21-diag'}[gate]
    report.update(step=step,
                  sensor_dump=dict(request=hex(SENSOR_REQUEST), cfg=hex(SENSOR_CFG), ctx=hex(SENSOR_CTX),
                                   records=f'[ctx+0x14]+{SENSOR_RECORDS:#x}, {SENSOR_MODES} x {SENSOR_RECORD_SIZE:#x}')
                  if sensor else None,
                  log_gate={'all': 'any movie state', 'fhd': '1080p record branch, buffer 0x1b only',
                            'record': '1080p or 4K record branch, buffer 0x1b only',
                            'fhd_any': '1080p preview or record, buffer 0x1b only',
                            'fhd_pair': '1080p record, buffers 0x1b and 0x2c',
                            'movie_any': '1080p or 4K, preview or record, buffer 0x1b only'}[gate],
                  pool_dump=dict(table=hex(POOL_TABLE), table_bytes=POOL_BYTES, heap_before=hex(HEAP_BEFORE),
                                 heap_bytes=HEAP_BYTES) if pool else None,
                  register_ranges=[[hex(a), n] for a, n in ranges], register_words=sum(n for _, n in ranges),
                  artifact_type='standalone decoded EG module (diagnostic)',
                  source_sha256=source_sha, sha256=b.sha(image), size=len(image),
                  appended_bytes=len(append), layout=layout,
                  log_files='A:\\WD<m><id>.BIN, m=0+size (record) or a+size (f4!=0), id=1B/20/2C',
                  log_layout=dict(header=['WLD1', 'buffer id', 'S19 condition', 'state ptr', 'desc ptr', 0, 0, 0],
                                  state=[hex(STATE_HEAD[0]), STATE_HEAD[1]], state_1400=[hex(STATE_MID[0]), STATE_MID[1]],
                                  state_2a00=[hex(STATE_TAIL[0]), STATE_TAIL[1]], descriptor=DESC),
                  file_api_source='ha1vk wonder-lantern-z50 WL-SOUND.CFG save path (hardware-used)',
                  camera_verified=False, diagnostic_only=True)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--gate', choices=sorted(GATES), default='all')
    p.add_argument('--registers', type=Path, help='JSON with "ranges": [[hex address, words], ...]')
    p.add_argument('--sensor', action='store_true', help='S22: dump sensor request/cfg and 24 mode records')
    p.add_argument('--pool', action='store_true', help='S24-diag: dump buffer pool table and heap window')
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    ranges = [(int(a, 16), n) for a, n in json.loads(args.registers.read_text())['ranges']] if args.registers else ()
    image, report = build(args.source.read_bytes(), args.gate, ranges, args.sensor, args.pool)
    report['source_path'] = str(args.source.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
