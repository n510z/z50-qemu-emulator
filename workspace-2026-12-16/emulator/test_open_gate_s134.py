"""S134: native playback fit and native LCD request validation around the two appended stubs.

Stock functions run in Unicorn on the real image. RAM globals, the scaler registers and the T1/T2
registers are fixtures taken from USB captures (reports/s132, reports/s133). No LCD picture is modelled.
"""
import binascii
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_open_gate_s134 as s
from z50_native import Context, RAM, STACK, STOP
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                               UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)

GLOBALS = 0xc1d698fc                 # [DISPLAY + 0x28]; +0x23c stride, +0x240 source, +0x248 destination
PANEL = 0xc1d6020c                   # +0xd0 width, +0xd4 height (validator literal 0x1024bae8)
OBJECT = RAM + 0x800
REQUEST = 0xc1d70000
FULL, CROP = s.FULL, s.CROP


def rect(w, h, par=(1, 1)):
    return struct.pack('<I2H4H2H4x', 1, 0, 0, 0, 0, w, h, *par)


class Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = s.SOURCE[0].read_bytes()
        cls.new, cls.manifest = s.build()

    def fit(self, image, w, h, panel):
        c = Context(image)
        c.write(RAM, rect(*panel))
        c.write(RAM + 0x40, bytes(0x18))
        c.call(s.FIT, (w, h, 0, RAM, RAM + 0x40))
        ow, oh, x1, y1, x2, y2 = struct.unpack_from('<2H4h', bytes(c.u.mem_read(RAM + 0x44, 12)))
        return ow, oh, x1, y1, x2, y2

    def test_s131_rect_is_broken_for_3216(self):
        ow, oh, x1, y1, x2, y2 = self.fit(self.old, 3216, 2160, (720, 480))
        self.assertEqual(ow, 848)                      # wider than the 720 panel
        self.assertTrue(x1 < 0 or x1 > 720 or x2 > 720 or x2 < 0)

    def test_3216_fills_the_lcd(self):
        self.assertEqual(self.fit(self.new, 3216, 2160, (720, 480)), (720, 480, 0, 0, 720, 480))

    def test_every_other_case_is_unchanged(self):
        for size in ((3840, 2160), (1920, 1080), (1280, 720), (3248, 2160), (3296, 2160)):
            for panel in ((720, 480), (1024, 768), (1920, 1080), (3840, 2160), (720, 576)):
                with self.subTest(size=size, panel=panel):
                    self.assertEqual(self.fit(self.new, *size, panel), self.fit(self.old, *size, panel))
        # the pillarbox branch still pillarboxes when 16:9 fits the rect
        self.assertEqual(self.fit(self.new, 3216, 2160, (1920, 1080)), self.fit(self.old, 3216, 2160, (1920, 1080)))
        self.assertEqual(self.fit(self.new, 1440, 1080, (1920, 1080))[0], 1920)


class Plane(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = s.SOURCE[0].read_bytes()
        cls.new, cls.manifest = s.build()
        cls.stubs = {k: int(v, 16) for k, v in cls.manifest['lcd_plane']['stubs'].items()}

    def context(self, image=None, recording=True, evf=0, scale=(0, 0x101, 0x101), source=FULL, destination=FULL):
        c = Context(self.new if image is None else image)
        for at, n in ((0x20140000, 0xc000), (0x20069000, 0x1000), (GLOBALS, 0x400), (PANEL, 0x100),
                      (REQUEST, 0x1000), (s.DISPLAY, 0x40)):
            c.map(at, n)
        c.write(s.DISPLAY, bytes([evf]))
        c.word(s.DISPLAY + 0x1c, OBJECT)
        c.word(s.DISPLAY + 0x28, GLOBALS)
        c.write(OBJECT, struct.pack('<2I', 0x143, 0x4000))
        c.word(GLOBALS + 0x23c, 0x300)
        c.write(GLOBALS + 0x240, struct.pack('<4I', 0, source, 0, destination))
        c.word(PANEL + 0xd0, 720)
        c.word(PANEL + 0xd4, 480)
        c.word(s.T1_REG, s.T1_RECORD if recording else 0x057815e0)
        c.word(s.T2_REG, s.T2_RECORD if recording else 0x05780000)
        for i, v in enumerate(scale):
            c.word(0x20144400 + 4*i, v)
        return c

    def request(self, c, kind=4, source=None, destination=None, scale=None):
        r = bytearray(0xe0)
        r[0] = kind
        struct.pack_into('<2I', r, 4, 1, 0x300)
        if source is not None:
            struct.pack_into('<3I', r, 0xc, 1, 0, source)
        if destination is not None:
            struct.pack_into('<3I', r, 0x18, 1, 0, destination)
        if scale is not None:
            struct.pack_into('<I6B', r, 0x24, 1, *scale)
        c.write(REQUEST, r)
        return bytes(r)

    def complete(self, c):
        c.call(self.stubs['complete'], (REQUEST,))
        return bytes(c.u.mem_read(REQUEST, 0xe0))

    def validate(self, c):
        """Stock FUN_1024b826/FUN_1024d448 decision: scaler from the request or from the registers, then FUN_1024b734."""
        given = c.read_word(REQUEST + 0x24) == 1
        if given:
            c.call(s.SCALE_COPY, (1, REQUEST + 0x28, RAM + 0x900))
            taken = bytes(c.u.mem_read(RAM + 0x900, 6))
        else:
            e, h, v = (c.read_word(0x20144400 + 4*i) for i in range(3))
            taken = bytes((e & 0xff, h & 0x1f, h >> 8 & 0x1f, h >> 24 & 0x1f, v & 0x1f, v >> 8 & 0x1f))
            c.write(RAM + 0x900, taken)
        if not (c.read_word(REQUEST + 0xc) or c.read_word(REQUEST + 0x18) or given):
            return 1, taken
        return c.call(s.VALIDATE, (REQUEST, RAM + 0x900)), taken

    def test_s132_state_is_rejected_by_stock_validation(self):
        """The slideshow: registers 6/5 written behind the driver, request still 720 wide."""
        c = self.context(image=self.old, scale=(1, 0x506, 0x101))
        self.request(c, source=FULL, destination=FULL)
        self.assertEqual(self.validate(c)[0], 0)

    def test_record_request_is_completed_and_accepted(self):
        for kw in (dict(source=FULL, destination=FULL), dict(), dict(source=FULL), dict(destination=FULL)):
            with self.subTest(kw=kw):
                c = self.context()
                self.request(c, **kw)
                r = self.complete(c)
                self.assertEqual(struct.unpack_from('<3I', r, 0xc), (1, 0, CROP))
                self.assertEqual(struct.unpack_from('<I6B', r, 0x24), (1, 1, 6, 5, 0, 1, 1))
                ok, taken = self.validate(c)
                self.assertEqual((ok, taken), (1, bytes((1, 6, 5, 0, 1, 1))))

    def test_record_request_is_stable_once_applied(self):
        """After the stock code applied it: globals 600, registers 6/5. Every later request is still accepted."""
        c = self.context(scale=(1, 0x506, 0x101), source=CROP)
        for kw in (dict(source=FULL, destination=FULL), dict(), dict(source=CROP, scale=(1, 6, 5, 0, 1, 1))):
            with self.subTest(kw=kw):
                self.request(c, **kw)
                r = self.complete(c)
                self.assertEqual(struct.unpack_from('<3I', r, 0xc), (1, 0, CROP))
                self.assertEqual(self.validate(c)[0], 1)

    def test_stop_restores_through_the_request(self):
        c = self.context(recording=False, scale=(1, 0x506, 0x101), source=CROP)
        for kw in (dict(), dict(source=FULL, destination=FULL), dict(source=CROP, scale=(1, 6, 5, 0, 1, 1))):
            with self.subTest(kw=kw):
                self.request(c, **kw)
                r = self.complete(c)
                self.assertEqual(struct.unpack_from('<3I', r, 0xc), (1, 0, FULL))
                self.assertEqual(struct.unpack_from('<I6B', r, 0x24), (1, 0, 1, 1, 0, 1, 1))
                ok, taken = self.validate(c)
                self.assertEqual((ok, taken[:3]), (1, bytes((0, 1, 1))))

    def test_untouched_cases(self):
        cases = (dict(c=dict(recording=False), r=dict(source=FULL, destination=FULL)),       # preview, photo, 1080p
                 dict(c=dict(evf=1), r=dict(source=FULL, destination=FULL)),                  # viewfinder
                 dict(c=dict(), r=dict(kind=0, source=FULL, destination=FULL)),               # not NV12
                 dict(c=dict(), r=dict(source=FULL, destination=(404 << 16) | 720)),          # other destination
                 dict(c=dict(), r=dict(source=(360 << 16) | 640, destination=FULL)),          # other source
                 dict(c=dict(scale=(1, 0x302, 0x101)), r=dict(source=FULL, destination=FULL)),  # foreign scale
                 dict(c=dict(recording=False, scale=(1, 0x302, 0x101)), r=dict()),
                 dict(c=dict(), r=dict(source=FULL, destination=FULL, scale=(1, 3, 2, 0, 1, 1))))
        for case in cases:
            with self.subTest(case=case):
                c = self.context(**case['c'])
                before = self.request(c, **case['r'])
                self.assertEqual(self.complete(c), before)

    def test_rom_and_null_requests_are_ignored(self):
        c = self.context()
        for pointer in (0, 0x11000000, RAM):
            c.call(self.stubs['complete'], (pointer,))

    def test_no_register_is_written(self):
        from unicorn import UC_HOOK_MEM_WRITE
        c = self.context()
        writes = []
        c.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, k, a, n, v, d: writes.append(a))
        self.request(c, source=FULL, destination=FULL)
        self.complete(c)
        self.assertTrue(writes)
        self.assertTrue(all(REQUEST <= a < REQUEST + 0x30 or STACK <= a < STACK + 0x100000 for a in writes))

    def entry(self, image, at, resume, args):
        c = self.context(image=image)
        self.request(c, source=FULL, destination=FULL)
        u = c.u
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        for i, r in enumerate((UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8)):
            u.reg_write(r, 0x44000000 + i)
        u.reg_write(UC_ARM_REG_SP, STACK + 0xf0000)
        u.reg_write(UC_ARM_REG_LR, STOP | 1)
        u.emu_start(at | 1, resume, count=2000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), resume)
        regs = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                                        UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_SP, UC_ARM_REG_LR)]
        flags = u.reg_read(UC_ARM_REG_CPSR) >> 28
        sp = u.reg_read(UC_ARM_REG_SP)
        return regs, flags, bytes(u.mem_read(sp, STACK + 0xf0000 - sp)), c

    def test_entries_replay_the_stock_prologues(self):
        for at, resume, first in ((s.PLANE_A, s.PLANE_A_RESUME, REQUEST), (s.PLANE_B, s.PLANE_B_RESUME, REQUEST - 4),
                                  (s.PLANE_A, s.PLANE_A_RESUME, 0)):
            with self.subTest(at=hex(at), first=hex(first)):
                args = (first, 1, 0x22222222, 0x33333333)
                old = self.entry(self.old, at, resume, args)
                new = self.entry(self.new, at, resume, args)
                self.assertEqual(old[0], new[0])
                self.assertEqual(old[2], new[2])
                if at == s.PLANE_A:
                    self.assertEqual(old[1] & 4, new[1] & 4)          # Z of movs r4,r0 feeds the beq that follows
                if first:
                    self.assertEqual(struct.unpack_from('<3I', bytes(new[3].u.mem_read(REQUEST + 0xc, 12))),
                                     (1, 0, CROP))

    def test_only_three_sites_and_the_append_changed(self):
        diff = {i + s.b.BASE for i in range(len(self.old) - 2) if self.old[i] != self.new[i]}
        allowed = set(range(s.FIT_HOOK, s.FIT_HOOK + 8)) | set(range(s.PLANE_A, s.PLANE_A + 8)) | \
            set(range(s.PLANE_B, s.PLANE_B + 10))
        self.assertTrue(diff and diff <= allowed)
        self.assertEqual(binascii.crc_hqx(self.new, 0), 0)
        self.assertEqual(self.new[:len(self.old) - 2][0x1136d14c - s.b.BASE:][:0x178],
                         self.old[0x1136d14c - s.b.BASE:][:0x178])
        s.s127.check_width(self.new, 3216)

    def test_no_branch_lands_inside_a_replaced_prologue(self):
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        inside = set(range(s.PLANE_A + 2, s.PLANE_A + 8, 2)) | set(range(s.PLANE_B + 2, s.PLANE_B + 10, 2)) | \
            set(range(s.FIT_HOOK + 2, s.FIT_HOOK + 14, 2))
        for start, size in ((0x1024af00, 0x3000), (0x104b4200, 0x400)):
            for i in md.disasm(self.old[start - s.b.BASE:start - s.b.BASE + size], start):
                if i.mnemonic.startswith(('b', 'cb')) and i.op_str.rsplit('#', 1)[-1].startswith('0x'):
                    self.assertNotIn(int(i.op_str.rsplit('#', 1)[-1], 16), inside, f'{i.address:#x}')


if __name__ == '__main__':
    unittest.main()
