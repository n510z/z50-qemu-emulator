# SPDX-License-Identifier: GPL-3.0-or-later
"""Arm the S73+ vertical-filter override and read the S76 dual-IMP release snapshot.

  arm  --b 738 [--firmware EG]  write OVR (identity from the 4K T2 record, one patch b), clear
                                hit counter, S76 snapshot flag and S77 IRQ-log count (OVR+0x34);
                                magic is written last
  read --out DIR                save OVR (0xd0396000, 0x40) and SNAP (0xd0396100, 0xa00) and
                                print caller lr, dual flag, IMP0/IMP1 key registers
Writes go only through FEE3 (RAM override area, movie mode); reads through FEE0.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BASE, RECORD_4K = 0x10020000, 0x1136e0dc
OVR, SNAP, MAGIC = 0xd0396000, 0xd0396100, 0x5452564f
# Release call sites of 0x10110c30 (return addresses), see build_open_gate_s76.py.
CALLERS = {0x100e14aa: 'abort 0x100e14aa', 0x100e1718: 'run 0x100e1718', 0x100e1f4e: 'run 0x100e1f4e'}


def caller(lr):
    best = max((a for a in CALLERS if a <= (lr & ~1)), default=None)
    return f'{CALLERS[best]} +{(lr & ~1) - best:#x}' if best else 'unknown'


def arm(client, firmware, b_value):
    image = firmware.read_bytes()
    word = lambda a: struct.unpack_from('<I', image, a - BASE)[0]
    client.override_word(0, 0)
    for offset, value in ((4, word(RECORD_4K + 0x64)), (8, word(RECORD_4K + 0x68)), (0xc, 1),
                          (0x10, 0x68 | b_value << 16), (0x34, 0), (0x38, 0), (0x3c, 0), (0, MAGIC)):
        client.override_word(offset, value)
    return client.ram(OVR, 0x40)


def read(client, out):
    out.mkdir(parents=True, exist_ok=True)
    ovr, snap = client.ram(OVR, 0x40), client.ram(SNAP, 0xa00)
    (out/'ovr.bin').write_bytes(ovr); (out/'snapshot.bin').write_bytes(snap)
    words = lambda off, n: struct.unpack_from(f'<{n}I', snap, off)
    lr, r0, sp, dual = words(0, 4)
    imp = lambda base, reg: words(base + reg, 1)[0]
    report = dict(hits=struct.unpack_from('<I', ovr, 0x3c)[0], snapshot_taken=struct.unpack_from('<I', ovr, 0x38)[0],
                  caller_lr=hex(lr), caller=caller(lr), unit=hex(r0), sp=hex(sp), dual=dual,
                  imp0={hex(0x20380000 + r): hex(imp(0x1a0, r)) for r in (0x8, 0xc, 0x10, 0x18, 0x20, 0x48, 0xbc, 0xe8, 0xec, 0x360)},
                  imp1={hex(0x203c0000 + r): hex(imp(0x5a0, r)) for r in (0x8, 0xc, 0x10, 0x18, 0x20, 0x48, 0xbc, 0xe8, 0xec, 0x360)},
                  service=[hex(x) for x in words(0x9a0, 24)])
    (out/'snapshot.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('arm'); a.add_argument('--b', type=int, required=True)
    a.add_argument('--firmware', type=Path, default=ROOT/'output/open-gate-s77/EG1630UJ.BIN')
    r = sub.add_parser('read'); r.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera)
        client.ram_via_words = True      # FEE0 hung the PTP stack on S76 (2026-11-02)
        client.probe()
        if args.cmd == 'arm':
            print('ovr', arm(client, args.firmware, args.b).hex())
        else:
            print(json.dumps(read(client, args.out), indent=2))


if __name__ == '__main__':
    main()
