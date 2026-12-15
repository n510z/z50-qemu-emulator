# SPDX-License-Identifier: GPL-3.0-or-later
"""S69-dbg: S57 + three READ-ONLY service sub-commands on the Nikon PTP service channel.

AUDIT 2026-11-02: camera FEE1 returns A004 before this handler. The original
94FD/+0xc mapping below was incorrect: 94FD uses +0x10/+0x14 behind the global
service precondition. Kept to reproduce S69 exactly; use build_usb_debug_s70r.py
for the corrected private read-only dispatch. Unit success is not USB success.

Why: S62-S68 show the 4K failure only after the fact (loggers fire at record stop).
Reading the resizer/IMP registers while the pipeline is stalled needs a live channel.
Step 1 (tools/z50_usb) proved the PC<->camera link; this build adds the camera side.

Dispatch ABI (research/PTP-DEBUGGER-RU.md, from reports/ghidra-full + atlas):
  op 0x94FD (no data)    veneer 0x1053d682 -> 0x10347bf4 -> record[+0xc](record[+8], ctx)
  op 0x94FF (data out)   veneer 0x1053d69e -> 0x10347c1c -> record[+0x10] begin, then
                         0x10347ca4 -> record[+0x14] data phase
  sub-command code       ctx+0xc; PTP params 2..5 at ctx+0x10, +0x14, +0x18, +0x1c
  lookup                 0x10347d70 -> 0x10328538, linear scan of the table at
                         0x1138a154 (161 records of 0x1c bytes, terminated by code 0)
  send data              0x104198fc(ctx, src, len, 5000)
  send response          0x1041998a(ctx, 0x2001, 5, params[5], mode); params[0] = status
The whole image holds exactly ONE pointer word to that table (0x10328598), so the table
is relocated into the appended block with three records added; no stock record changes.

Sub-commands (all read-only; no write, no call, no service mode, no NVRAM):
  0xFEE1  94FD  identity + gate value. No input, no gate: params = [0x2001, magic, gate]
  0xFEE2  94FD  four 32-bit words at ctx+0x10 (word-aligned, whitelisted, gated).
                MMIO must be read word-wise, which a memcpy data phase would not do.
  0xFEE0  94FF  bulk read of ctx+0x10, length ctx+0x14 (<= 0x8000) into the data phase.
                Restricted to plain-memory ranges because 0x104198fc memcpy's the source.
Gate: setting 0x2100 == 1, the predicate the firmware itself uses for the movie-only
property D1A6 (0x1034eff4 -> 0x10346122 -> 0x10172412(0x2100)). UNVERIFIED as a
photo/movie discriminator: 0xFEE1 is ungated so the value can be compared in photo and
movie mode on the camera. Writes and calls are deliberately NOT in this build; they wait
until the gate is confirmed on hardware.

Whitelists are ranges this project has already read on the camera: EG image, capture/TG/
RAW/ISP 0x2006xxxx (S21/S39/S41/S43/S64/S67), image processors 0x2038xxxx/0x203cxxxx
(S67/S68), pools 0x8xxxxxxx (S31: reads safe on camera), main RAM and the 0xd03xxxxx
scratch used by S36/S47. A refused request is a PTP error only; nothing is written.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
from build_diag_s20 import call
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s57/EG1630TU.BIN'
SOURCE_SHA = '98505d8465cf78e479a5ad98d382062da2cd7c75fb98fed565e0b27a9a6223f7'

TABLE, REC = 0x1138a154, 0x1c
TABLE_PTR = 0x10328598            # the only word in the image holding TABLE
END_HANDLER = 0x10348536          # shared `bx lr` end handler used by the stock read ops
SETTING_GET = 0x10172412          # (id) -> setting value; r3 = fallback
SEND_DATA = 0x104198fc            # (ctx, src, len, timeout_ms)
SEND_RESP = 0x1041998a            # (ctx, code, nparams, params, mode)

GATE_SETTING = 0x2100
MAGIC = 0x53363944                # 'S69D' as a u32, so the PC can confirm the build
CODE_READ, CODE_WORDS, CODE_PROBE = 0xFEE0, 0xFEE2, 0xFEE1
MAX_LEN = 0x8000
OK, ERR_GATE, ERR_PARAM, ERR_SEND = 0x2001, 0xA001, 0x201D, 0x2007

# (lo, hi) half-open. WORD_RANGES are read 32 bits at a time, RAM_RANGES via memcpy.
WORD_RANGES = ((0x10020000, 0x12000000), (0x20060000, 0x20070000),
               (0x20380000, 0x20400000), (0x80000000, 0xc0000000),
               (0xc0000000, 0xd1000000))
RAM_RANGES = ((0x10020000, 0x12000000), (0x80000000, 0xc0000000), (0xc0000000, 0xd1000000))


def ranges_bytes(ranges):
    return b''.join(struct.pack('<2I', lo, hi) for lo, hi in ranges) + struct.pack('<2I', 0, 0)


def pad4(blob):
    """Keep every handler word-aligned so the appended block stays a whole number of words."""
    return blob + bytes(-len(blob) % 4)


def read_table(source):
    """Stock records up to (not including) the zero terminator."""
    out, n = [], 0
    while True:
        off = TABLE - b.BASE + n*REC
        words = struct.unpack_from('<7I', source, off)
        if words[0] == 0:
            return out, n
        if words[0] >> 16:
            raise ValueError(f'Record {n} has a non-zero upper half in word 0')
        out.append(words)
        n += 1
        if n > 400:
            raise ValueError('Sub-command table has no terminator')


def gate_code(fallback_reg='r3', setting=GATE_SETTING):
    """r0 = setting(GATE_SETTING); clobbers r0-r3, r12."""
    return (f'movs {fallback_reg},#0;movs r1,#0;movs r2,#0;'
            f"{constant('r0', setting)}{call(SETTING_GET)}")


def chk_code(at):
    """chk(r0 = addr, r1 = len, r2 = ranges) -> r0 = 1 allowed / 0 refused."""
    return assemble(f'''
        push {{r1,r2,r3,r4,r5,lr}};
        adds r3,r0,r1;bcs bad;
        loop:ldr r4,[r2];cmp r4,#0;beq bad;ldr r5,[r2,#4];
        cmp r0,r4;blo next;cmp r3,r5;bls good;
        next:adds r2,#8;b loop;
        good:movs r0,#1;pop {{r1,r2,r3,r4,r5,pc}};
        bad:movs r0,#0;pop {{r1,r2,r3,r4,r5,pc}};''', at)


def probe_code(at, gate_setting=GATE_SETTING, magic=MAGIC):
    """0xFEE1 on 0x94FD: identity and gate value, no input and no gate."""
    return assemble(f'''
        push {{r4,lr}};sub sp,#0x20;mov r4,r1;
        movs r0,#0;str r0,[sp,#0xc];str r0,[sp,#0x10];str r0,[sp,#0x14];str r0,[sp,#0x18];
        {constant('r0', OK)}str r0,[sp,#8];
        {constant('r0', magic)}str r0,[sp,#0xc];
        {gate_code(setting=gate_setting)}str r0,[sp,#0x10];
        movs r0,#0;str r0,[sp];
        mov r0,r4;{constant('r1', OK)}movs r2,#5;add r3,sp,#8;
        {call(SEND_RESP)}
        movs r0,#0;add sp,#0x20;pop {{r4,pc}};''', at)


def words_code(at, chk_at, ranges_at, gate_setting=GATE_SETTING):
    """0xFEE2 on 0x94FD: four words at ctx+0x10, returned in the response parameters."""
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x20;mov r4,r1;ldr r5,[r4,#0x10];
        movs r0,#0;str r0,[sp,#8];str r0,[sp,#0xc];str r0,[sp,#0x10];
        str r0,[sp,#0x14];str r0,[sp,#0x18];
        {gate_code(setting=gate_setting)}mov r6,r0;cmp r6,#1;bne gatefail;
        ands r0,r5,#3;cmp r0,#0;bne parmfail;
        mov r0,r5;movs r1,#0x10;{constant('r2', ranges_at)}{call(chk_at)}
        cmp r0,#0;beq parmfail;
        {constant('r0', OK)}str r0,[sp,#8];
        ldr r0,[r5];str r0,[sp,#0xc];
        ldr r0,[r5,#4];str r0,[sp,#0x10];
        ldr r0,[r5,#8];str r0,[sp,#0x14];
        ldr r0,[r5,#0xc];str r0,[sp,#0x18];
        b send;
        gatefail:{constant('r0', ERR_GATE)}str r0,[sp,#8];str r6,[sp,#0xc];
        str r5,[sp,#0x10];b send;
        parmfail:{constant('r0', ERR_PARAM)}str r0,[sp,#8];str r5,[sp,#0xc];
        send:mov r0,r4;{constant('r1', OK)}movs r2,#5;add r3,sp,#8;movs r6,#0;str r6,[sp];
        {call(SEND_RESP)}
        movs r0,#0;add sp,#0x20;pop {{r4,r5,r6,pc}};''', at)


def read_begin_code(at, chk_at, ranges_at, gate_setting=GATE_SETTING):
    """0xFEE0 begin: validate, return 1 so the data phase runs, else answer and return 0.

    Five saved registers plus 0x24 keeps the stack 8-byte aligned at the calls, the same
    compensation the stock begin handler 0x103485f4 makes."""
    return assemble(f'''
        push {{r4,r5,r6,r7,lr}};sub sp,#0x24;mov r4,r1;
        ldr r5,[r4,#0x10];ldr r6,[r4,#0x14];
        movs r0,#0;str r0,[sp,#8];str r0,[sp,#0xc];str r0,[sp,#0x10];
        str r0,[sp,#0x14];str r0,[sp,#0x18];
        {gate_code(setting=gate_setting)}mov r7,r0;cmp r7,#1;bne gatefail;
        cmp r6,#0;beq parmfail;
        {constant('r0', MAX_LEN)}cmp r6,r0;bhi parmfail;
        mov r0,r5;mov r1,r6;{constant('r2', ranges_at)}{call(chk_at)}
        cmp r0,#0;beq parmfail;
        movs r0,#1;add sp,#0x24;pop {{r4,r5,r6,r7,pc}};
        gatefail:{constant('r0', ERR_GATE)}str r0,[sp,#8];str r7,[sp,#0xc];
        str r5,[sp,#0x10];b send;
        parmfail:{constant('r0', ERR_PARAM)}str r0,[sp,#8];str r5,[sp,#0xc];
        str r6,[sp,#0x10];
        send:mov r0,r4;{constant('r1', OK)}movs r2,#5;add r3,sp,#8;movs r7,#0;str r7,[sp];
        {call(SEND_RESP)}
        movs r0,#0;add sp,#0x24;pop {{r4,r5,r6,r7,pc}};''', at)


def read_data_code(at):
    """0xFEE0 data phase: same shape as the stock read handler 0x1034858a."""
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x20;mov r4,r1;
        ldr r5,[r4,#0x10];ldr r6,[r4,#0x14];
        mov r0,r4;mov r1,r5;mov r2,r6;{constant('r3', 5000)}{call(SEND_DATA)}
        mov r6,r0;
        movs r0,#0;str r0,[sp,#8];str r0,[sp,#0xc];str r0,[sp,#0x10];
        str r0,[sp,#0x14];str r0,[sp,#0x18];
        cmp r6,#0;beq failed;
        {constant('r0', OK)}str r0,[sp,#8];movs r2,#0;b send;
        failed:{constant('r0', ERR_SEND)}str r0,[sp,#8];movs r2,#1;
        send:str r2,[sp];mov r0,r4;{constant('r1', OK)}movs r2,#5;add r3,sp,#8;
        {call(SEND_RESP)}
        mov r0,r6;add sp,#0x20;pop {{r4,r5,r6,pc}};''', at)


def build(source, *, gate_setting=GATE_SETTING, magic=MAGIC, data_code_builder=None):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires the exact saved S57 decoded EG')
    if struct.unpack_from('<I', source, TABLE_PTR - b.BASE)[0] != TABLE:
        raise ValueError(f'{TABLE_PTR:#x} does not hold the sub-command table pointer')
    stock, count = read_table(source)
    if count != 161 or any(r[0] in (CODE_READ, CODE_WORDS, CODE_PROBE) for r in stock):
        raise ValueError(f'Unexpected stock table ({count} records) or code already present')

    body = bytes(source[:-2])
    append_at = (b.BASE + len(body) + 3) & ~3
    table_at = append_at
    word_ranges_at = table_at + (count + 4)*REC          # +3 records +1 terminator
    ram_ranges_at = word_ranges_at + len(ranges_bytes(WORD_RANGES))
    code_at = ram_ranges_at + len(ranges_bytes(RAM_RANGES))

    # Handler sizes do not depend on their address (movw/movt are fixed width), so one
    # measuring pass is enough to lay them out, then each is assembled at its real address.
    chk_at = code_at
    probe_at = chk_at + len(pad4(chk_code(chk_at)))
    words_at = probe_at + len(pad4(probe_code(probe_at,gate_setting,magic)))
    begin_at = words_at + len(pad4(words_code(words_at, chk_at, word_ranges_at,gate_setting)))
    data_at = begin_at + len(pad4(read_begin_code(begin_at, chk_at, ram_ranges_at,gate_setting)))
    data_code = (data_code_builder(data_at,chk_at,ram_ranges_at,gate_setting)
                 if data_code_builder else read_data_code(data_at))
    blobs = [pad4(chk_code(chk_at)), pad4(probe_code(probe_at,gate_setting,magic)),
             pad4(words_code(words_at, chk_at, word_ranges_at,gate_setting)),
             pad4(read_begin_code(begin_at, chk_at, ram_ranges_at,gate_setting)), pad4(data_code)]
    for blob, at, nxt in zip(blobs, (chk_at, probe_at, words_at, begin_at, data_at),
                             (probe_at, words_at, begin_at, data_at, None)):
        if nxt is not None and at + len(blob) != nxt:
            raise ValueError('Handler layout is not stable between passes')

    records = list(stock)
    records.append((CODE_READ, 1, 0, 0, begin_at | 1, data_at | 1, END_HANDLER | 1))
    records.append((CODE_PROBE, 0, 0, probe_at | 1, 0, 0, END_HANDLER | 1))
    records.append((CODE_WORDS, 0, 0, words_at | 1, 0, 0, END_HANDLER | 1))
    records.append((0,)*7)
    table = b''.join(struct.pack('<7I', *r) for r in records)
    if len(table) != (count + 4)*REC:
        raise ValueError('Table size mismatch')

    append = (bytes(append_at - (b.BASE + len(body))) + table
              + ranges_bytes(WORD_RANGES) + ranges_bytes(RAM_RANGES) + b''.join(blobs))
    edits = [b.Edit(TABLE_PTR - b.BASE, struct.pack('<I', TABLE), struct.pack('<I', table_at),
                    f'service sub-command table pointer {TABLE:#x} -> relocated copy {table_at:#x}')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=SOURCE_SHA, base=b.BASE,
                                  capacity=len(body) + len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(body, image[:len(body)]))):
        raise ValueError('Unexpected binary difference')
    if image[table_at - b.BASE:table_at - b.BASE + count*REC] != source[TABLE - b.BASE:TABLE - b.BASE + count*REC]:
        raise ValueError('Relocated table does not reproduce the stock records')
    report.update(
        step='S69-dbg', artifact_type='standalone decoded EG module', source='S57',
        source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image), appended_bytes=len(append),
        camera_verified=False, read_only=True,
        # Not 'layout': photo_safety_probe reads that key as a logger build.
        debug_layout=dict(table=hex(table_at), word_ranges=hex(word_ranges_at), ram_ranges=hex(ram_ranges_at),
                    chk=hex(chk_at), probe=hex(probe_at), words=hex(words_at),
                    read_begin=hex(begin_at), read_data=hex(data_at)),
        sub_commands={hex(CODE_PROBE): '0x94FD identity + gate value, ungated',
                      hex(CODE_WORDS): '0x94FD four words at param2, gated + whitelisted',
                      hex(CODE_READ): '0x94FF bulk read param2/param3, gated + RAM whitelist'},
        gate=f'setting({gate_setting:#x}) == 1 via {SETTING_GET:#x}',
        max_length=MAX_LEN, word_ranges=[[hex(a), hex(c)] for a, c in WORD_RANGES],
        ram_ranges=[[hex(a), hex(c)] for a, c in RAM_RANGES],
        stock_records=count,
        changed_offsets=sorted(hex(i + b.BASE) for i in allowed if body[i] != image[i]),
        change='Relocated service sub-command table + 3 read-only sub-commands; S57 video chain intact')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes())
    report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f:
        f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image),
                      'layout': report['debug_layout']}))


if __name__ == '__main__':
    main()
