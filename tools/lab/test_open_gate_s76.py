# SPDX-License-Identifier: GPL-3.0-or-later
"""S76 dual-IMP release snapshot: run the selected EG bytes in Unicorn.

From the release entry 0x10110c30 to the first original call 0x10110c38: S76 must leave every
register and the stack exactly as S75 (stock prologue) does, whether or not it snapshots. The
snapshot is written only when the S73 override is armed, the job is dual and OVR+0x38 == 0.
IMP registers are synthetic fixtures (patterns), not camera values.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'python-libs')]
import build_z50 as b  # noqa: E402
import build_open_gate_s73 as s73  # noqa: E402
import build_open_gate_s76 as s76  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0  # noqa: E402
import unicorn.arm_const as rc  # noqa: E402

S75 = ROOT/'output/open-gate-s75/EG1630UH.BIN'
S76 = ROOT/'output/open-gate-s76/EG1630UI.BIN'
STACK = 0x30000000
REGS = [getattr(rc, f'UC_ARM_REG_R{i}') for i in range(13)] + [UC_ARM_REG_SP, UC_ARM_REG_LR]


def run(path, armed, dual, done=0):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    for base, pattern in ((0x20380000, 0x11000000), (0x203c0000, 0x22000000)):
        u.mem_map(base, 0x1000)
        u.mem_write(base, b''.join(struct.pack('<I', pattern | i) for i in range(0x400)))
    u.mem_map(0xc180a000, 0x2000)                  # 0xc180afc0..+0x60 crosses a page
    u.mem_write(s76.IMP_SERVICE, bytes(range(0x60)))
    u.mem_write(s76.DUAL_FLAG, struct.pack('<I', dual))
    u.mem_map(s73.OVR & ~0xfff, 0x1000)
    u.mem_write(s73.OVR, struct.pack('<I', s73.OVR_MAGIC if armed else 0) + bytes(0x34) + struct.pack('<I', done))
    u.mem_map(STACK, 0x10000)
    u.mem_write(STACK, bytes((i*7) & 0xff for i in range(0x10000)))
    for i, reg in enumerate(REGS[:13]):
        u.reg_write(reg, 0x1000 + i)
    u.reg_write(UC_ARM_REG_R0, 0xc1801cec)
    u.reg_write(UC_ARM_REG_SP, STACK+0x8000); u.reg_write(UC_ARM_REG_LR, 0x100e17ed)
    u.emu_start(s76.HOOK_AT | 1, s76.RESUME, count=20000)
    regs = [u.reg_read(r) for r in REGS]
    sp = u.reg_read(UC_ARM_REG_SP)
    return regs, bytes(u.mem_read(sp, 0x40)), bytes(u.mem_read(s76.SNAP, s76.SNAP_LEN)), u


class S76Snapshot(unittest.TestCase):
    def test_same_state_as_s75(self):
        ref, ref_stack, _, _ = run(S75, armed=False, dual=1)
        for armed, dual, done in ((0, 1, 0), (1, 0, 0), (1, 1, 1), (1, 1, 0)):
            regs, stack, _, _ = run(S76, armed, dual, done)
            regs[12] = ref[12]                      # r12 is scratch (intra-procedure call register)
            self.assertEqual((regs, stack), (ref, ref_stack), (armed, dual, done))

    def test_snapshot_only_when_armed_dual_first(self):
        for armed, dual, done in ((0, 1, 0), (1, 0, 0), (1, 1, 1)):
            _, _, snap, u = run(S76, armed, dual, done)
            self.assertEqual(snap, bytes(s76.SNAP_LEN), (armed, dual, done))
        _, _, snap, u = run(S76, 1, 1, 0)
        lr, r0, sp, dual = struct.unpack_from('<4I', snap)
        self.assertEqual((lr, r0, sp, dual), (0x100e17ed, 0xc1801cec, STACK+0x8000, 1))
        self.assertEqual(struct.unpack_from('<I', snap, 0x1a0)[0], 0x11000000)
        self.assertEqual(struct.unpack_from('<I', snap, 0x1a0+0x3fc)[0], 0x110000ff)
        self.assertEqual(struct.unpack_from('<I', snap, 0x5a0+0x48)[0], 0x22000012)
        service = bytearray(range(0x60)); service[0x2c:0x30] = struct.pack('<I', 1)   # dual flag fixture
        self.assertEqual(snap[0x9a0:0xa00], bytes(service))
        expect_stack = bytearray(((STACK+0x8000-0x80-STACK+i)*7) & 0xff for i in range(0x180))
        # The hook's own push {r0-r3,r12,lr} lies in the window just below the caller's sp.
        expect_stack[0x68:0x80] = struct.pack('<6I', 0xc1801cec, 0x1001, 0x1002, 0x1003, 0x100c, 0x100e17ed)
        self.assertEqual(snap[0x20:0x1a0], expect_stack)
        self.assertEqual(struct.unpack('<I', u.mem_read(s73.OVR+0x38, 4))[0], 1)


if __name__ == '__main__':
    unittest.main()
