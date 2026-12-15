# SPDX-License-Identifier: GPL-3.0-or-later
"""HISTORICAL BROKEN S26: preserved for exact reproduction, use build_diag_s27.py.

Hardware 2026-10-31: no logs. Native QEMU reproduces the error: 0x10035e70
changes the time slice (800a0200), it does not start a task. The actual start
is 0x10036444 (80030200). The code below intentionally reproduces saved S26.

Original intended design: S24 plus a background task sampling frames.

S20-S24-diag logged from inside the capture configuration path: the camera
often hung right after the file write, and nothing could be observed after the
recording started. Here the S19 buffer hook only spawns a task (1080p record
branch, buffer 0x1b, once per descriptor build = per ping-pong slot) and
returns. The task (research/TKERNEL-RU.md):

  tk_dly_tsk(3000)                   0x10036094 (0x80520100, as 0x10172d3e)
  open A:\\WT<s>.BIN, s = (descriptor base >> 20) & 0xf (stacd)
  header 'WLT1', stacd, pool[0x1b] base/slot
  pool table 0xc1f1dbe4 (0x32 x 0x68)
  for ids 0x1b,0x20,0x1d,0x22,0x24: in-use descriptors pool[9],[10] (0x80 each,
                                    zeros written from a null pointer as table bytes)
  snapshot A: 64 KiB at slot0/slot1 start and slot0/slot1 + 0xa0000
  tk_dly_tsk(1000), snapshot B: same four windows
  close, tk_ext_tsk                  0x100360e4 (0x80040000)

Task creation copies the T_CTSK layout filled by the stock helper 0x10172c6a:
exinf, attr 0x41 (named), entry, priority, stack size, zeros, name at +0x30;
tk_cre_tsk 0x10035fdc (0x80010100), tk_sta_tsk 0x10035e70 (0x800a0200,
reached by the stock helper via 0x10172c64). File API as S20 (ha1vk).
Diagnostic only; reading pixel memory is a plain CPU read of DDR.
"""
import argparse
import binascii
import json
from pathlib import Path
import struct

import build_z50 as b
import build_diag_s20 as s20
import build_open_gate_s19 as s19
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
CRE_TSK, STA_TSK, EXT_TSK, DLY_TSK = 0x10035fdc, 0x10035e70, 0x100360e4, 0x10036094  # ARM
TASK_PRIORITY, TASK_STACK = 0x26, 0x2000
TASK_NAME = b'WLDIAG\0\0'
POOL, ID_STRIDE = s20.POOL_TABLE, 0x68
DESC_IDS = (0x1b, 0x20, 0x1d, 0x22, 0x24)
WINDOW, MIDDLE = 0x10000, 0xa0000
FIRST_DELAY_MS, SECOND_DELAY_MS = 3000, 1000
PATH = b'A:\\WT0.BIN\0\0\0\0\0\0'


def arm(address):
    """blx to an ARM wrapper (bit 0 clear switches to ARM state)."""
    return f"{constant('r12', address & ~1)}blx r12;"


def payload(logger_at, template_at):
    # Layout of the appended payload: spawner, then task body, then path/name.
    def body(task_at, strings_at):
        write = lambda src, n: (f"ldr r0,[sp,#8];{src}{constant('r2', n)}add r3,sp,#0x60;{s20.call(s20.WRITE)}")
        snaps = ''.join(write(f"ldr r1,[sp,#0x70];{constant('r2', off)}add r1,r1,r2;", WINDOW) +
                        write(f"ldr r1,[sp,#0x70];ldr r2,[sp,#0x74];add r1,r1,r2;{constant('r2', off)}add r1,r1,r2;", WINDOW)
                        for off in (0, MIDDLE))
        descs = ''.join(
            f"{constant('r1', POOL + bid * ID_STRIDE + 4 * k)}ldr r1,[r1];cmp r1,#0;bne d{bid:x}{k};"
            f"{constant('r1', POOL)}d{bid:x}{k}:" + write('', 0x80)
            for bid in DESC_IDS for k in (9, 10))
        return assemble(f'''
            push {{r4,r5,r6,r7,lr}};sub sp,#0x7c;mov r4,r0;
            {constant('r0', FIRST_DELAY_MS)}{arm(DLY_TSK)}
            mov r0,sp;movs r1,#0x30;{s20.call(s20.MEMSET)}
            mvn r0,#0;str r0,[sp,#8];
            {constant('r0', strings_at)}ldm r0,{{r0,r1,r2,r3}};add.w r12,sp,#0x30;stm r12,{{r0,r1,r2,r3}};
            and r0,r4,#0xf;adds r0,#0x30;cmp r0,#0x3a;blt dg;adds r0,#7;dg:strb r0,[sp,#0x35];
            mov r0,sp;add r1,sp,#0x30;{s20.call(s20.PATH_SET)}
            mov r0,sp;movw r1,#{s20.OPEN_FLAGS};movs r2,#0;{s20.call(s20.OPEN)}
            {constant('r1', s20.FILE_OK)}cmp r0,r1;bne done;
            {constant('r1', POOL + 0x1b * ID_STRIDE)}ldr r0,[r1,#4];str r0,[sp,#0x70];ldr r0,[r1,#12];str r0,[sp,#0x74];
            {constant('r0', 0x31544c57)}str r0,[sp,#0x40];str r4,[sp,#0x44];
            ldr r0,[sp,#0x70];str r0,[sp,#0x48];ldr r0,[sp,#0x74];str r0,[sp,#0x4c];
            movs r0,#0;str r0,[sp,#0x50];str r0,[sp,#0x54];str r0,[sp,#0x58];str r0,[sp,#0x5c];
            {write('add r1,sp,#0x40;', 0x20)}
            {write(constant('r1', POOL), s20.POOL_BYTES)}
            {descs}
            {snaps}
            {constant('r0', SECOND_DELAY_MS)}{arm(DLY_TSK)}
            {snaps}
            mov r0,sp;{s20.call(s20.CLOSE)}
            done:add sp,#0x7c;{arm(EXT_TSK)}
            pop {{r4,r5,r6,r7,pc}};''', task_at)

    def spawner(task_at, strings_at):
        # r0 descriptor (r4 kept), stacd = (descriptor base >> 20) & 0xf.
        return assemble(f'''
            push {{r4,r5,lr}};sub sp,#0x3c;mov r4,r0;
            mov r0,sp;movs r1,#0x38;{s20.call(s20.MEMSET)}
            movs r0,#0;str r0,[sp];movs r0,#0x41;str r0,[sp,#4];
            {constant('r0', task_at | 1)}str r0,[sp,#8];
            movs r0,#{TASK_PRIORITY};str r0,[sp,#12];{constant('r0', TASK_STACK)}str r0,[sp,#16];
            {constant('r0', strings_at + len(PATH))}ldm r0,{{r0,r1}};str r0,[sp,#0x30];str r1,[sp,#0x34];
            mov r0,sp;{arm(CRE_TSK)}
            cmp r0,#0;ble out;
            ldr r1,[r4,#0x2c];lsrs r1,r1,#20;and r1,r1,#0xf;{arm(STA_TSK)}
            out:add sp,#0x3c;pop {{r4,r5,pc}};''', logger_at)

    probe = spawner(logger_at + 0x1000, logger_at + 0x2000)
    task_at = (logger_at + len(probe) + 3) & ~3
    task_probe = body(task_at, task_at + 0x1000)
    strings_at = (task_at + len(task_probe) + 3) & ~3
    sp = spawner(task_at, strings_at)
    tk = body(task_at, strings_at)
    if len(sp) != len(probe) or len(tk) != len(task_probe):
        raise ValueError('Payload size changed between passes')
    out = sp.ljust(task_at - logger_at, b'\0') + tk.ljust(strings_at - task_at, b'\0') + PATH + TASK_NAME
    return out


def build(source):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 decoded EG')
    return s20.build(source, 'fhd', (), False, False, payload)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes())
    report.update(step='S26-diag', log_gate='1080p record, buffer 0x1b: spawn background task (per slot)',
                  task=dict(cre_tsk=hex(CRE_TSK), sta_tsk=hex(STA_TSK), ext_tsk=hex(EXT_TSK), dly_tsk=hex(DLY_TSK),
                            priority=TASK_PRIORITY, stack=TASK_STACK, name=TASK_NAME.rstrip(b'\0').decode(),
                            delays_ms=[FIRST_DELAY_MS, SECOND_DELAY_MS]),
                  task_file='A:\\WT<s>.BIN: 0x20 header, pool table, 10 x 0x80 descriptors, 2 x 4 x 64 KiB pixels',
                  source_path=str(args.source.resolve()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
