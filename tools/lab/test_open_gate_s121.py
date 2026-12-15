# SPDX-License-Identifier: GPL-3.0-or-later
"""S121 IMP0 window stub: unit/value-gated rect substitution, executed in Unicorn.

The stub replaces the S88 imp_rect tail-call target (literal 0x10111930) and
must behave exactly like the camera-proven S88 stub for every input except
one: when not armed, unit 0 (LCD pipeline) and the stock 4K-record rect
0x0f8c000a (x=10, w=3980) become w=3180 — so the LCD never shows the
unritten 3200..3999 columns of the 7/4 T1 output. IMP1 (encoder path) keeps
the full stock window (S114-r1 evidence: the final stage crops/rescales the
live width cleanly). Photo/preview rects and the armed path pass through.

The helper call at the stub entry (0x1020673c, reads the rect from a message)
is byte-identical to the S88 stub and is skipped here: execution starts right
after `blx ip` with r0 already holding the rect, the same contract the S88
stub had at that point.
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_ALL
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R4
from z50_native import RAM, STACK, STOP

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / 'output/open-gate-s121/EG1630VS.BIN'
BASE = 0x10020000
STOCK_RECT = 0x0f8c000a
CUT_RECT = 0x0c6c000a
PHOTO_RECT = 0x05700004
PARAMS = 0xd038c000


def load():
    raw = FIRMWARE.read_bytes()
    manifest = json.loads(FIRMWARE.with_suffix('.json').read_text(encoding='utf-8'))
    stub = int(manifest['imp0_window']['stub'], 16)
    return raw, manifest, stub


def run_case(raw, stub, start_offset, rect, unit, armed=None):
    """armed: None (unarmed) or dict(flag, value) for the param block."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(BASE, (len(raw) + 0xfff) & ~0xfff, UC_PROT_ALL)
    uc.mem_write(BASE, raw)
    uc.mem_map(RAM, 0x200000, UC_PROT_ALL)          # descriptors
    uc.mem_map(PARAMS & ~0xffff, 0x100000, UC_PROT_ALL)  # armed param block 0xd038c000
    uc.mem_map(STACK - 0x10000, 0x110000, UC_PROT_ALL)  # stack + STOP page
    uc.mem_map(0x20380000, 0x200000, UC_PROT_ALL)   # IMP0 + IMP1 (stride 0x40000)
    sp = STACK
    uc.mem_write(sp, struct.pack('<6I', *([STOP | 1] * 6)))  # pop {r4,r5,r6,pc}: pc slot = sp+0x14
    desc = RAM + 0x800
    uc.mem_write(desc + 4, bytes([unit]))
    if armed is not None:
        uc.mem_write(PARAMS, struct.pack('<I', 0x314d5250))
        uc.mem_write(PARAMS + 4, struct.pack('<I', armed['flag']))
        uc.mem_write(PARAMS + 0x34, struct.pack('<I', armed['value']))
        uc.mem_write(PARAMS + 0x38, struct.pack('<I', 0))
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_R0, rect)
    uc.reg_write(UC_ARM_REG_R4, desc)
    uc.emu_start(stub + start_offset + 1, STOP, timeout=2_000_000, count=1000)
    imp0 = struct.unpack('<I', uc.mem_read(0x2038040c, 4))[0]
    imp1 = struct.unpack('<I', uc.mem_read(0x203c040c, 4))[0]
    hits = struct.unpack('<I', uc.mem_read(PARAMS + 0x38, 4))[0]
    return imp0, imp1, hits


def main():
    raw, manifest, stub = load()
    # entry point = right after `movw ip,#0x673d ; movt ip,#0x1020 ; blx ip` (4+4+2)
    head = raw[stub - BASE:stub - BASE + 10]
    off = head.find(bytes.fromhex('e047'))          # blx ip
    assert off == 8, f'unexpected stub head {head.hex()}'
    start = off + 2

    checks = []
    # 1. unit 0, stock 4K rect -> cut to 3180 (the S121 behaviour)
    imp0, imp1, hits = run_case(raw, stub, start, STOCK_RECT, unit=0)
    checks.append(('unit0 stock rect -> IMP0 cut', imp0 == CUT_RECT and imp1 == 0 and hits == 0, hex(imp0)))
    # 2. unit 1, stock rect -> unchanged (encoder path keeps the full window)
    imp0, imp1, hits = run_case(raw, stub, start, STOCK_RECT, unit=1)
    checks.append(('unit1 stock rect -> IMP1 unchanged', imp1 == STOCK_RECT and imp0 == 0, hex(imp1)))
    # 3. unit 0, photo preview rect -> passthrough
    imp0, imp1, hits = run_case(raw, stub, start, PHOTO_RECT, unit=0)
    checks.append(('unit0 photo rect -> passthrough', imp0 == PHOTO_RECT, hex(imp0)))
    # 4. armed flag 0x40 with armed rect -> armed value wins on any unit, hit bumped
    armed = dict(flag=0x40, value=0x0c7e0005)
    imp0, imp1, hits = run_case(raw, stub, start, STOCK_RECT, unit=0, armed=armed)
    checks.append(('armed rect applies (unit0)', imp0 == armed['value'] and hits == 1, hex(imp0)))
    imp0, imp1, hits = run_case(raw, stub, start, STOCK_RECT, unit=1, armed=armed)
    checks.append(('armed rect applies (unit1)', imp1 == armed['value'] and hits == 1, hex(imp1)))
    # 5. armed magic but flag 0 -> static path still applies for unit 0
    imp0, imp1, hits = run_case(raw, stub, start, STOCK_RECT, unit=0, armed=dict(flag=0, value=0x123))
    checks.append(('armed magic w/o flag -> static cut', imp0 == CUT_RECT, hex(imp0)))

    failed = [name for name, ok, _ in checks if not ok]
    for name, ok, got in checks:
        print(('PASS' if ok else 'FAIL'), name, got)
    if failed:
        raise SystemExit(f'{len(failed)} stub checks failed')
    print(f'{len(checks)} stub checks passed')


if __name__ == '__main__':
    main()
