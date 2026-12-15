# SPDX-License-Identifier: GPL-3.0-or-later
"""S77 IMP callback logging wrappers: run the selected EG bytes in Unicorn.

Each wrapper must reach its original callback with every register (except scratch r12) and the
stack exactly as the caller left them; armed, it appends one 16-byte entry and stops at 40.
IMP registers are synthetic fixtures.
"""
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'python-libs')]
import build_z50 as b  # noqa: E402
import build_open_gate_s73 as s73  # noqa: E402
import build_open_gate_s77 as s77  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: E402
import unicorn.arm_const as rc  # noqa: E402

S77 = ROOT/'output/open-gate-s77/EG1630UJ.BIN'
STACK = 0x30000000
REGS = [getattr(rc, f'UC_ARM_REG_R{i}') for i in range(13)] + [rc.UC_ARM_REG_SP, rc.UC_ARM_REG_LR]


def run(literal, armed, count=0, group=1, status=0x00008000, firmware=S77, dual=0):
    image = firmware.read_bytes()
    target = struct.unpack_from('<I', image, literal - b.BASE)[0]
    original = s77.LITERALS[literal][0]
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    u.mem_map(0x20380000, 0x1000); u.mem_write(0x20380360, struct.pack('<I', 0x08dc03a0))
    u.mem_map(0x203c0000, 0x1000); u.mem_write(0x203c0360, struct.pack('<I', 0x08dc0386))
    u.mem_map(s73.OVR & ~0xfff, 0x1000)
    u.mem_map(0xc180a000,0x1000);u.mem_write(0xc180afec,struct.pack('<I',dual))
    u.mem_write(s73.OVR, struct.pack('<I', s73.OVR_MAGIC if armed else 0))
    u.mem_write(s73.OVR + s77.COUNT_OFFSET, struct.pack('<I', count))
    u.mem_map(STACK, 0x10000); u.mem_write(STACK, bytes((i*5) & 0xff for i in range(0x10000)))
    for i, reg in enumerate(REGS[:13]):
        u.reg_write(reg, 0x2000 + i)
    u.reg_write(rc.UC_ARM_REG_R0, group); u.reg_write(rc.UC_ARM_REG_R1, status)
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, 0x10111001)
    u.emu_start(target, original & ~1, count=500)
    regs = [u.reg_read(r) for r in REGS]
    count_now = struct.unpack('<I', u.mem_read(s73.OVR + s77.COUNT_OFFSET, 4))[0]
    return regs, bytes(u.mem_read(STACK+0x8000, 0x40)), (count_now, bytes(u.mem_read(s77.LOG, 16*s77.LOG_MAX))), u


class S77Wrappers(unittest.TestCase):
    def test_reaches_original_with_same_state(self):
        for literal in s77.LITERALS:
            for armed, count in ((0, 0), (1, 0), (1, s77.LOG_MAX)):
                regs, stack, _, _ = run(literal, armed, count)
                expect = [0x2000+i for i in range(13)] + [STACK+0x8000, 0x10111001]
                expect[0], expect[1] = 1, 0x8000
                regs[12] = expect[12]
                self.assertEqual(regs, expect, (hex(literal), armed, count))
                self.assertEqual(stack, bytes(((0x8000+i)*5) & 0xff for i in range(0x40)))

    def test_log_entry(self):
        for literal, (_, tag) in s77.LITERALS.items():
            _, _, (count, log), _ = run(literal, 1, 3, group=1, status=0x00200004)
            self.assertEqual(count, 4)
            self.assertEqual(struct.unpack_from('<4I', log, 3*16),
                             (tag << 24 | 1, 0x00200004, 0x08dc03a0, 0x08dc0386))
            self.assertEqual(log[:3*16] + log[4*16:], bytes(len(log) - 16))
            for armed, count0 in ((0, 3), (1, s77.LOG_MAX)):
                _, _, (count, log), _ = run(literal, armed, count0)
                self.assertEqual(count, count0)
                self.assertEqual(log, bytes(len(log)))

    def test_only_literals_changed(self):
        s76 = s77.S76[0].read_bytes(); image = S77.read_bytes()
        changed = {i + b.BASE for i in range(len(s76)-2) if s76[i] != image[i]}
        self.assertEqual(changed, {a+i for a in s77.LITERALS for i in range(4)
                                   if s76[a-b.BASE+i] != image[a-b.BASE+i]})
        self.assertTrue(changed <= {a+i for a in s77.LITERALS for i in range(4)})
        layout = json.loads(S77.with_suffix('.json').read_text(encoding='utf-8'))['debug_layout']
        self.assertEqual(len([k for k in layout if k.startswith('s77_wrapper')]), 3)


if __name__ == '__main__':
    unittest.main()
