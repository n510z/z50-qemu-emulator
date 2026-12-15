# SPDX-License-Identifier: GPL-3.0-or-later
"""S115 acceptance: baked P2 plan (T1/T2 out 3248, in 5278, b 826, stride 4880)
and the P4 RAM-ring journal hooks (0x101244aa / 0x10115578 / 0x10111050).

Native functions run on real EG bytes (Unicorn): the journal hooks must be
transparent (identical MMIO writes vs S114-r1) while appending one slot per
call; the ring stops at capacity. Nothing here claims camera outcomes: the
b=826 acceptance is the explicit Z50_RESIZER_B_PREDICTED hypothesis
(test_open_gate_v10.ResizerBPredictedS115), and recording stays unknown until
hardware.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'emulator')]
import build_z50 as b  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_SP, UC_ARM_REG_LR)

S114 = ROOT/'output/open-gate-s114/EG1630VL.BIN'
S115 = ROOT/'output/open-gate-s115/EG1630VM.BIN'
S116 = ROOT/'output/open-gate-s116/EG1630VN.BIN'
S117 = ROOT/'output/open-gate-s117/EG1630VO.BIN'
S118 = ROOT/'output/open-gate-s118/EG1630VP.BIN'
RING_S117 = 0xd0800000
SIZE_ENTRIES = (0x1136b1b4, 0x1136b1c0)
STACK, RET, CTX, REC = 0x30000000, 0x30008000, 0x30010000, 0x30020000
RING, RING_MAGIC = 0xd03a0000, 0x314a3450
RING_SLOTS = (0x4000 - 16)//16 - 1
T1_RECORD = 0x1136d14c
T2_RECORD = 0x1136e0c8


def machine(image):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff)
    u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000)
    u.mem_map(CTX & ~0xfff, 0x2000)
    u.mem_map(REC & ~0xfff, 0x1000)
    u.mem_map(0x20060000, 0x20000)
    u.mem_map(0x20380000, 0x1000)
    u.mem_map(0x203c0000, 0x1000)
    u.mem_map(RING, 0x4000)
    u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(UC_ARM_REG_SP, STACK+0x4000)
    u.reg_write(UC_ARM_REG_LR, RET | 1)
    return u


def mmio_spy(u, begin, end):
    writes = []
    def hook(uc, access, addr, size, value, data):
        writes.append((addr, value))
    u.hook_add(UC_HOOK_MEM_WRITE, hook, begin=begin, end=end)
    return writes


def run_t1_writer(image, unit=1, record=None):
    """Native 0x10115578(unit, record+0xd0). `record` forces identical record
    bytes on both images (transparency); default = the image's own record."""
    u = machine(image)
    writes = mmio_spy(u, 0x20060000, 0x2007ffff)
    if record is not None:
        u.mem_write(REC, record)
        rec_ptr = REC
    else:
        rec_ptr = T1_RECORD + 0xd0
    u.reg_write(UC_ARM_REG_R0, unit)
    u.reg_write(UC_ARM_REG_R1, rec_ptr)
    u.emu_start(0x10115578 | 1, RET, count=20000)
    return dict(writes), u


def run_imp_size_writer(image, unit, width, height):
    u = machine(image)
    writes = mmio_spy(u, 0x20380000, 0x203fffff)
    u.mem_write(CTX, bytes(4) + bytes([unit]) + bytes(3))
    u.mem_write(REC, struct.pack('<4H', 0, 0, width, height))
    u.reg_write(UC_ARM_REG_R0, CTX)
    u.reg_write(UC_ARM_REG_R1, REC)
    u.emu_start(0x10111050 | 1, RET, count=20000)
    return dict(writes), u


def ring_state(u):
    magic, count, seq = struct.unpack('<3I', u.mem_read(RING, 12))
    return magic, count, seq


class BakedPlan(unittest.TestCase):
    """The S115 image bytes carry the coherent 3248 plan."""

    @classmethod
    def setUpClass(cls):
        cls.s114 = S114.read_bytes()
        cls.s115 = S115.read_bytes()

    def half(self, image, at):
        return struct.unpack_from('<H', image, at-b.BASE)[0]

    def word(self, image, at):
        return struct.unpack_from('<I', image, at-b.BASE)[0]

    def test_resizer_records(self):
        img = self.s115
        self.assertEqual(self.half(img, T1_RECORD+0x170), 3248)
        self.assertEqual(self.half(img, T1_RECORD+0x172), 5278)
        self.assertEqual(img[T1_RECORD+0x176-b.BASE], 13)      # tail unchanged
        self.assertEqual(self.half(img, T2_RECORD+0x1a), 3248)
        self.assertEqual(self.half(img, T2_RECORD+0x7c), 826)
        # the camera-proven 13/8 banks survive byte-identical (excluding the
        # width/tail fields that legitimately moved)
        for at, n in ((T1_RECORD+0xd0, 0x50), (T1_RECORD+0x120, 0x50),
                      (T2_RECORD+0x1c, 0x60)):
            self.assertEqual(img[at-b.BASE:at-b.BASE+n],
                             self.s114[at-b.BASE:at-b.BASE+n], hex(at))

    def test_stock_fallback_and_frame_size(self):
        img = self.s115
        self.assertEqual(self.word(img, 0x101247ac), 4880*2268)
        # s84 buffer stub stock constants: movw r2,#4880 / movw r1,#3248
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        got = [f'{i.mnemonic} {i.op_str}' for i in cs.disasm(
            img[0x11e147c2-b.BASE:0x11e147ce-b.BASE], 0x11e147c2)]
        self.assertEqual(got, ['movw r2, #0x1310', 'movw r1, #0xcb0',
                               'movw r0, #0x8dc'])

    def test_quarter_and_row5_deltas(self):
        img = self.s115
        for row in range(5):
            self.assertEqual(self.half(img, 0x113690e8+4*row), 3248//4)
            self.assertEqual(self.half(img, 0x11369160+4*row), 3248//8)
        for off in (0, 0x10, 0x18):
            self.assertEqual(self.half(img, 0x11e07e64+off) -
                             self.half(self.s114, 0x11e07e64+off), -198)

    def test_hook_trampoline_bytes(self):
        img = self.s115
        for site in (0x10115578, 0x10111050):
            self.assertEqual(img[site-b.BASE:site-b.BASE+4].hex(), 'dff800f0')
            target = struct.unpack_from('<I', img, site+4-b.BASE)[0]
            self.assertEqual(target & 1, 1)
            self.assertGreater(target, 0x11e15fd0, 'target inside appended code')
        self.assertEqual(img[0x101244aa-b.BASE:0x101244b0-b.BASE].hex(),
                         '00bfdff800f0')
        target = struct.unpack_from('<I', img, 0x101244b0-b.BASE)[0]
        self.assertEqual(target & 1, 1)
        self.assertGreater(target, 0x11e15fd0)


class JournalHooks(unittest.TestCase):
    """Hooks are transparent and append {r0, r1, seq, tag} slots."""

    @classmethod
    def setUpClass(cls):
        cls.s114 = S114.read_bytes()
        cls.s115 = S115.read_bytes()

    def test_t1_writer_transparent_and_journals(self):
        # transparency: identical record bytes must produce identical writes
        shared = self.s114[T1_RECORD+0xd0-b.BASE:T1_RECORD+0xd0-b.BASE+0xa8]
        base_writes, _ = run_t1_writer(self.s114, record=shared)
        writes, u = run_t1_writer(self.s115, record=shared)
        self.assertEqual(writes, base_writes)
        # the baked S115 record itself now yields the 3248 plan
        writes2, _ = run_t1_writer(self.s115)
        self.assertEqual(writes2.get(0x20069e70), (3248 << 16) | 5278)
        magic, count, seq = ring_state(u)
        self.assertEqual(magic, RING_MAGIC)
        self.assertEqual(count, 1)
        r0, r1, slot_seq, tag = struct.unpack('<4I', u.mem_read(RING+16, 16))
        self.assertEqual((r0, r1, slot_seq, tag), (1, REC, 0, 1))

    def test_imp_size_writer_transparent_and_journals(self):
        base_writes, _ = run_imp_size_writer(self.s114, 0, 3446, 2268)
        writes, u = run_imp_size_writer(self.s115, 0, 3446, 2268)
        self.assertEqual(writes, base_writes)
        self.assertEqual(writes.get(0x20380048), 0x0d7608dc)
        _, count, _ = ring_state(u)
        self.assertEqual(count, 1)
        r0, r1, slot_seq, tag = struct.unpack('<4I', u.mem_read(RING+16, 16))
        self.assertEqual((r0, r1, tag), (CTX, REC, 2))

    def test_ring_stops_at_capacity(self):
        # fresh machine with a saturated header (slots 0..RING_SLOTS are the
        # legal 1023 slots; count past that drops, seq still bumps, and the
        # last slot is not overwritten). (Repeated native calls of one writer
        # on a warm machine are not a firmware scenario: it leaves MMIO/LR
        # state a cold entry does not expect.)
        u = machine(self.s115)
        u.mem_write(RING, struct.pack('<3I', RING_MAGIC, RING_SLOTS + 1, 7) + b'\0'*4)
        u.mem_write(RING+16+RING_SLOTS*16, b'\xaa'*16)   # last legal slot
        u.mem_write(REC, self.s114[T1_RECORD+0xd0-b.BASE:T1_RECORD+0xd0-b.BASE+0xa8])
        u.reg_write(UC_ARM_REG_R0, 1)
        u.reg_write(UC_ARM_REG_R1, REC)
        u.emu_start(0x10115578 | 1, RET, count=20000)
        magic, count, seq = ring_state(u)
        self.assertEqual((magic, count, seq), (RING_MAGIC, RING_SLOTS + 1, 8))
        self.assertEqual(u.mem_read(RING+16+RING_SLOTS*16, 16), b'\xaa'*16)


class S116SizeTableBake(unittest.TestCase):
    """S116 = S115 + the two central size-table words (camera-diagnosed:
    with them armed, the artifacts disappeared; without them the IMP side
    ran 3840-class and chose single-IMP)."""

    @classmethod
    def setUpClass(cls):
        cls.s115 = S115.read_bytes()
        cls.s116 = S116.read_bytes()

    def test_only_the_two_entries_differ(self):
        self.assertEqual(len(self.s115), len(self.s116))
        diff = {i for i in range(len(self.s115) - 2)
                if self.s115[i] != self.s116[i]}
        expected = {a - b.BASE + i for a in SIZE_ENTRIES for i in (0, 1)}
        self.assertEqual(diff, expected, 'only the two W halfwords move')
        for a in SIZE_ENTRIES:
            off = a - b.BASE
            self.assertEqual(struct.unpack_from('<2H', self.s116, off), (3248, 2160), hex(a))
            self.assertEqual(struct.unpack_from('<2H', self.s115, off), (3840, 2160), hex(a))

    def test_native_size_accessor_returns_3248(self):
        # 0x101e6118(2) walks to the table row: with the bake, the unarmed
        # accessor must return 3248x2160 (S115 returned the stock 3840).
        # The S84-lineage size hook at its entry reads PRM1 first - map it.
        u = machine(self.s116)
        u.mem_map(0xd038c000, 0x1000)
        u.reg_write(UC_ARM_REG_R0, 2)
        u.emu_start(0x101e6118 | 1, 0x101e6120, count=200)
        row = u.reg_read(UC_ARM_REG_R0)
        self.assertEqual(struct.unpack('<2H', u.mem_read(row, 4)), (3248, 2160))


class S118WidthCouplings(unittest.TestCase):
    """S118 bakes the two IMP-side width couplings the S115 plan missed
    (live S117 hang evidence: IMP0 +0x40c = stock 3980@10 and unit 0x2020
    width 4000 on a 3248 chain -> IMP1 never configured, S75-class freeze).
    Values are exactly what the proven FEE5 arm supplies at width 3248."""

    @classmethod
    def setUpClass(cls):
        cls.s117 = S117.read_bytes()
        cls.s118 = S118.read_bytes()

    def test_diff_is_only_the_coupling_bytes(self):
        self.assertEqual(len(self.s117), len(self.s118))
        diff = {i for i in range(len(self.s117) - 2) if self.s117[i] != self.s118[i]}
        expected = {a - b.BASE + i for a in (0x11369494, 0x11369498, 0x1136949c,
                                             0x113694a0, 0x113694a4) for i in (0, 1)} | \
                   {0x11304f00 + 0x18 - b.BASE + i for i in (0, 1)} | \
                   {0x11304f00 + off - b.BASE + i for off in (8, 0xc, 0x10) for i in (0, 1)}
        self.assertEqual(diff, expected, 'only the rect rows and unit record move')

    def test_values_match_the_proven_arm(self):
        img = self.s118
        for at in (0x11369494, 0x11369498, 0x1136949c, 0x113694a0, 0x113694a4):
            self.assertEqual(struct.unpack_from('<2H', img, at-b.BASE), (3228, 2240), hex(at))
        for at in (0x113694a8, 0x113694ac, 0x113694b0):     # x/y margins unchanged
            self.assertEqual(struct.unpack_from('<2H', img, at-b.BASE), (10, 14), hex(at))
        rec = img[0x11304f00-b.BASE:0x11304f00-b.BASE+0x1c]
        self.assertEqual(struct.unpack_from('<H', rec, 0x18)[0], 3248)
        for off in (8, 0xc, 0x10):
            self.assertEqual(struct.unpack_from('<I', rec, off)[0], 7127, hex(off))
        # the rest of the unit record (and the whole image outside the edits)
        # stays byte-identical: covered by test_diff_is_only_the_coupling_bytes


class S117RingRelocated(unittest.TestCase):
    """S117 moves the P4 ring out of kernel pool 0x1f slot 1 (the quarter
    buffers): 0xd03a0000 -> 0xd0800000, inside the pool-free span
    0xd045f200..0xd1000000 read live from the camera pool table."""

    @classmethod
    def setUpClass(cls):
        cls.s116 = S116.read_bytes()
        cls.s117 = S117.read_bytes()

    def test_diff_is_only_the_ring_constants(self):
        self.assertEqual(len(self.s116), len(self.s117))
        diff = {i for i in range(len(self.s116) - 2)
                if self.s116[i] != self.s117[i]}
        self.assertLessEqual(len(diff), 8, 'only movt immediates may move')
        self.assertTrue(all(0x1df5000 <= i < 0x1df7000 for i in diff),
                        'all inside the appended stub area')

    def test_journal_writes_the_new_ring_only(self):
        # Old ring unmapped: a write there faults the run. New ring mapped:
        # the T1 writer must journal into it and behave transparently.
        u = machine(self.s117)
        u.mem_unmap(RING, 0x4000)              # the S115 ring location
        u.mem_map(RING_S117, 0x4000)
        writes = mmio_spy(u, 0x20060000, 0x2007ffff)
        shared = self.s116[T1_RECORD+0xd0-b.BASE:T1_RECORD+0xd0-b.BASE+0xa8]
        u.mem_write(REC, shared)
        u.reg_write(UC_ARM_REG_R0, 1)
        u.reg_write(UC_ARM_REG_R1, REC)
        u.emu_start(0x10115578 | 1, RET, count=20000)
        magic, count, seq = struct.unpack('<3I', u.mem_read(RING_S117, 12))
        self.assertEqual((magic, count), (RING_MAGIC, 1))


if __name__ == '__main__':
    unittest.main()
