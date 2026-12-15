# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute every patched S59/S60 block natively and compare with S54.

Unicorn runs the selected EG bytes (including native memcpy 0x10172fb4) from
the block start to its fall-through. Registers/stack are synthetic fixtures,
so this checks what the patched code stores, not what the ISP does with it.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'python-libs')]
import build_z50 as b  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7,  # noqa: E402
                               UC_ARM_REG_SP, UC_ARM_REG_R6, UC_ARM_REG_R8, UC_ARM_REG_R1, UC_ARM_REG_LR,
                               UC_ARM_REG_R2)

S54 = ROOT/'output/open-gate-s54/EG1630TR.BIN'
S59 = ROOT/'output/open-gate-s59/EG1630TW.BIN'
S60 = ROOT/'output/open-gate-s60/EG1630TX.BIN'
STACK, DESC, CTX = 0x20000000, 0x30000000, 0x30001000
FIELDS = (0x1a, 0x1c, 0x1e, 0x20, 0x22, 0x24, 0x26, 0x28)


def run(image, start, stop, regs, desc44=None):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000); u.mem_map(DESC, 0x2000)
    u.mem_write(STACK, bytes([0x5a])*0x10000); u.mem_write(DESC, bytes([0xa5])*0x2000)
    u.mem_write(CTX+0x90, struct.pack('<I', DESC))
    if desc44:
        u.mem_write(DESC+0x44, struct.pack('<2H', *desc44)); u.mem_write(DESC+0x40, struct.pack('<I', 1))
    sp = STACK+0x8000
    u.reg_write(UC_ARM_REG_SP, sp)
    for reg, value in regs.items():
        u.reg_write(reg, value)
    u.emu_start(start | 1, stop, count=200)
    half = lambda a: struct.unpack('<H', u.mem_read(a, 2))[0]
    return u, sp, half


class S59S60Blocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {n: p.read_bytes() for n, p in (('s54', S54), ('s59', S59), ('s60', S60))}

    def isp_final(self, name):
        u, sp, h = run(self.images[name], 0x101230e4, 0x101230f4, {UC_ARM_REG_R4: DESC})
        return h(DESC+0x44), h(DESC+0x46)

    def isp_4k(self, name, w):
        regs = {UC_ARM_REG_R0: DESC, UC_ARM_REG_R4: CTX, UC_ARM_REG_R5: 0, UC_ARM_REG_R1: 1}
        u, sp, h = run(self.images[name], 0x100abdc6, 0x100abe2c, regs, desc44=(w, 2160))
        return ([h(DESC+f) for f in FIELDS], [h(sp+f) for f in FIELDS])

    def descriptor(self, name, start, stop, base, zero_reg):
        regs = {zero_reg: 0}
        u, sp, h = run(self.images[name], start, stop, regs)
        return [h(sp+base+f) for f in FIELDS]

    def test_isp_final_size(self):
        self.assertEqual(self.isp_final('s54'), (3840, 2160))
        self.assertEqual(self.isp_final('s59'), (3328, 2160))
        self.assertEqual(self.isp_final('s60'), (3328, 2160))

    def test_isp_4k_descriptor(self):
        desc, stack = self.isp_4k('s54', 3840)
        self.assertEqual(desc[2:], [3840, 2160, 3840, 2160, 0x80, 0])
        self.assertEqual(stack, [3840, 3840, 3840, 2160, 3840, 2160, 0, 0])
        desc, stack = self.isp_4k('s59', 3328)
        self.assertEqual(desc[2:], [3328, 2160, 3328, 2160, 0x80, 0])
        self.assertEqual(stack, [3840, 3840, 3328, 2160, 3328, 2160, 0, 0])  # stride kept
        desc, stack = self.isp_4k('s60', 3328)
        self.assertEqual(desc[2:], [3328, 2160, 3328, 2160, 0x80, 0])
        self.assertEqual(stack, [3328, 3328, 3328, 2160, 3328, 2160, 0, 0])

    def test_buffer_descriptors(self):
        for start, stop, base, reg in ((0x100b0188, 0x100b01b0, 0x50, UC_ARM_REG_R5),
                                       (0x100b16a0, 0x100b16c8, 0xa0, UC_ARM_REG_R7)):
            self.assertEqual(self.descriptor('s54', start, stop, base, reg), [3840, 3840, 3840, 2160, 3840, 2160, 0, 0])
            self.assertEqual(self.descriptor('s59', start, stop, base, reg), [3840, 3840, 3328, 2160, 3328, 2160, 0, 0])
            self.assertEqual(self.descriptor('s60', start, stop, base, reg), [3328, 3328, 3328, 2160, 3328, 2160, 0, 0])

    def test_movie_chain_only_in_s60(self):
        def movw(image, at):
            hw1, hw2 = struct.unpack_from('<HH', image, at-b.BASE)
            return ((hw1 & 0xf) << 12) | ((hw1 >> 10 & 1) << 11) | ((hw2 >> 12 & 7) << 8) | (hw2 & 0xff)
        for at in (0x10293602, 0x10297662, 0x102977b0):
            self.assertEqual(movw(self.images['s59'], at), 3840)
            self.assertEqual(movw(self.images['s60'], at), 3328)
        for i in range(30):
            w = struct.unpack_from('<H', self.images['s60'], 0x106459cc-b.BASE+i*28)[0]
            self.assertEqual(w, 3328 if i < 6 else struct.unpack_from('<H', self.images['s54'], 0x106459cc-b.BASE+i*28)[0])


if __name__ == '__main__':
    unittest.main()


class S62HorizontalResizer(unittest.TestCase):
    """Native T1 writer 0x10115578(1, rec+0xd0) -> resizer registers 0x20069dd0..0x20069e74."""
    T1 = 0x1136d14c

    def regs(self, path):
        image = path.read_bytes()
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
        u.mem_map(STACK, 0x10000); u.mem_map(0x20069000, 0x1000)
        u.reg_write(UC_ARM_REG_SP, STACK+0x8000); u.reg_write(UC_ARM_REG_LR, STACK | 1)
        u.reg_write(UC_ARM_REG_R0, 1); u.reg_write(UC_ARM_REG_R1, self.T1+0xd0)
        u.emu_start(0x10115578 | 1, STACK, count=5000)
        return lambda a, n=1: struct.unpack(f'<{n}I', u.mem_read(a, 4*n))

    def test_stock_7_5(self):
        r = self.regs(ROOT/'output/open-gate-s61/EG1630TY.BIN')
        self.assertEqual(r(0x20069e70)[0], 4000 << 16 | 5600)
        self.assertEqual(r(0x20069dd0, 5), (0x7, 0x38, 0x1c0, 0xe00, 0x3000))
        self.assertEqual(r(0x20069e08)[0], 0x17334508)        # coefficients 08 45 33 17

    def test_s62_13_8(self):
        r = self.regs(ROOT/'output/open-gate-s62/EG1630TZ.BIN')
        self.assertEqual(r(0x20069e70)[0], 3446 << 16 | 5600)
        self.assertEqual(r(0x20069e74)[0], 10 << 16 | 8 << 8 | 14)
        self.assertEqual(r(0x20069dd0, 7), (0xf, 0x70, 0x380, 0x1c00, 0, 0, 0))
        self.assertEqual(r(0x20069dec, 4), (0x8, 0x40, 0x200, 0x1000))
        self.assertEqual(r(0x20069e20, 4), (0x7, 0x38, 0x3c0, 0x1c00))
        coef = b''.join(struct.pack('<I', w) for w in r(0x20069e08, 6))
        self.assertEqual(list(coef[:13]), [12, 63, 52, 1, 50, 65, 13, 34, 70, 24, 23, 69, 36])
        image = (ROOT/'output/open-gate-s62/EG1630TZ.BIN').read_bytes()
        self.assertEqual(struct.unpack_from('<8I', image, 0x11e07e64-b.BASE), (3446, 2268, 0, 8, 3446, 2236, 3446, 2236))
        self.assertEqual(struct.unpack_from('<H', image, 0x1136e0c8+0x1a-b.BASE)[0], 3446)


class S66TailCycle(S62HorizontalResizer):
    """T1 tail +0x176 = coefficient cycle span (13 for 13/8, P 4); S63 kept the 7/5 value 14."""
    test_stock_7_5 = test_s62_13_8 = None

    def test_tail(self):
        for path in ('output/open-gate-s66/EG1630U5.BIN', 'output/diag-s66/EG1630U6.BIN'):
            r = self.regs(ROOT/path)
            self.assertEqual(r(0x20069e70)[0], 3446 << 16 | 5600)
            self.assertEqual(r(0x20069e74)[0], 10 << 16 | 8 << 8 | 13)
            self.assertEqual(r(0x20069dd0, 5), (0xf, 0x70, 0x380, 0x1c00, 0))


class S67ResizerBuffer(unittest.TestCase):
    """Native 0x101244aa (descriptor +2 stride, +4 W, +6 H) and 0x1012464a (frame size) in 4K record state."""
    STATE = 0x30010000

    def run_fn(self, path, fn, r0, r1):
        image = (ROOT/path).read_bytes()
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
        u.mem_map(STACK, 0x10000); u.mem_map(DESC, 0x2000); u.mem_map(self.STATE, 0x4000)
        st = bytearray(0x4000); st[0] = 1; st[0x491] = 2; st[0x492] = 2   # movie, 4K, record
        u.mem_write(self.STATE, bytes(st))
        u.reg_write(UC_ARM_REG_SP, STACK+0x8000); u.reg_write(UC_ARM_REG_LR, STACK | 1)
        u.reg_write(UC_ARM_REG_R0, r0); u.reg_write(UC_ARM_REG_R1, r1)
        u.emu_start(fn | 1, STACK, count=2000)
        return u

    def check(self, path, stride, width, size):
        u = self.run_fn(path, 0x101244aa, DESC, self.STATE)
        self.assertEqual(struct.unpack('<3H', u.mem_read(DESC+2, 6)), (stride, width, 2268))
        u = self.run_fn(path, 0x1012464a, self.STATE, 0)
        self.assertEqual(u.reg_read(UC_ARM_REG_R0), (size + 0x1ff) & ~0x1ff)

    def test_stock_and_s67(self):
        self.check('output/open-gate-s66/EG1630U5.BIN', 6000, 4000, 6000*2268)
        for path in ('output/open-gate-s67/EG1630U7.BIN', 'output/diag-s67/EG1630U8.BIN'):
            self.check(path, 5184, 3446, 5184*2268)


class S68FullChain(S67ResizerBuffer):
    """S62 widths + S66 tail + S67 buffer: native T1 writer, buffer descriptor, size table."""
    test_stock_and_s67 = None
    T1 = S62HorizontalResizer.T1

    def test_s68(self):
        for path in ('output/open-gate-s68/EG1630U9.BIN', 'output/diag-s68/EG1630UA.BIN'):
            self.check(path, 5184, 3446, 5184*2268)
            r = S62HorizontalResizer.regs(self, ROOT/path)
            self.assertEqual(r(0x20069e70)[0], 3446 << 16 | 5600)
            self.assertEqual(r(0x20069e74)[0], 10 << 16 | 8 << 8 | 13)
            image = (ROOT/path).read_bytes()
            u, sp, h = run(image, 0x101e6118, 0x101e6120, {UC_ARM_REG_R0: 2})
            self.assertEqual(struct.unpack('<2H', u.mem_read(u.reg_read(UC_ARM_REG_R0), 4)), (3328, 2160))
            u, sp, h = run(image, 0x101230e4, 0x101230f4, {UC_ARM_REG_R4: DESC})
            self.assertEqual((h(DESC+0x44), h(DESC+0x46)), (3328, 2160))


class S71OnUsbDebugger(S67ResizerBuffer):
    """S71 = S70R + S54->S67 runs: S67 resizer chain natively, S70R/S57 words untouched."""
    test_stock_and_s67 = None
    T1 = S62HorizontalResizer.T1
    PATH = 'output/open-gate-s71/EG1630UD.BIN'

    def test_s67_chain(self):
        self.check(self.PATH, 5184, 3446, 5184*2268)
        r = S62HorizontalResizer.regs(self, ROOT/self.PATH)
        self.assertEqual(r(0x20069e70)[0], 3446 << 16 | 5600)
        self.assertEqual(r(0x20069e74)[0], 10 << 16 | 8 << 8 | 13)

    def test_s70r_and_s57_words_kept(self):
        s71 = (ROOT/self.PATH).read_bytes()
        s70r = (ROOT/'output/usb-debug-s70r/EG1630UC.BIN').read_bytes()
        s67 = (ROOT/'output/open-gate-s67/EG1630U7.BIN').read_bytes()
        self.assertEqual(len(s71), len(s70r))
        for at, n in ((0x11387ff0, 4), (0x11388028, 8), (0x102c2708, 4), (0x102ce52e, 8), (0x102ce692, 6)):
            self.assertEqual(s71[at-b.BASE:at-b.BASE+n], s70r[at-b.BASE:at-b.BASE+n])
        self.assertEqual(s71[len(s67)-2:-2], s70r[len(s67)-2:-2])   # appended pasp + debugger code
        s54 = (ROOT/'output/open-gate-s54/EG1630TR.BIN').read_bytes()
        n = len(s67)-2
        self.assertEqual({i for i in range(n) if s71[i] != s70r[i]}, {i for i in range(n) if s67[i] != s54[i]})
        self.assertEqual(s71[:n], bytes(s67[i] if s67[i] != s54[i] else s70r[i] for i in range(n)))


class S72DualImpTiles(unittest.TestCase):
    """Native IMP tile split 0x100bc20a(desc{type,..,+4 W}, dual, out{first,mid,last,overlap,n}).
    S71 rows equal camera IMP0 registers (s70r/s71 USB captures); S72 changes dual W 3446 only."""
    CASES = {  # (W, dual): S71 (n, first, mid, last), S72
        (4000, 1): ((6, 736, 736, 720), (6, 736, 736, 720)),
        (3446, 1): ((4, 928, 928, 902), (6, 672, 672, 486)),
        (3446, 0): ((4, 928, 928, 902), (4, 928, 928, 902)),
        (1866, 0): ((2, 992, 0, 954), (2, 992, 0, 954)),
        (1400, 0): ((2, 768, 0, 712), (2, 768, 0, 712)),
        (1866, 1): ((2, 992, 0, 954), (2, 992, 0, 954))}

    def split(self, image, width, dual):
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
        u.mem_map(STACK, 0x10000); u.mem_map(DESC, 0x2000)
        u.mem_write(DESC, bytes([2, 0, 0, 0])+struct.pack('<H', width))
        u.reg_write(UC_ARM_REG_R0, DESC); u.reg_write(UC_ARM_REG_R1, dual)
        u.reg_write(UC_ARM_REG_R2, DESC+0x100); u.reg_write(UC_ARM_REG_SP, STACK+0x8000)
        u.reg_write(UC_ARM_REG_LR, STACK+1); u.mem_write(STACK, b'\xfe\xe7')
        u.emu_start(0x100bc20a | 1, STACK, count=200)
        first, mid, last, overlap = struct.unpack('<4H', u.mem_read(DESC+0x100, 8))
        self.assertEqual(overlap, 0 if u.mem_read(DESC+0x108, 1)[0] == 1 else 40)
        return u.mem_read(DESC+0x108, 1)[0], first, mid, last

    def test_tiles(self):
        s71 = (ROOT/'output/open-gate-s71/EG1630UD.BIN').read_bytes()
        s72 = (ROOT/'output/open-gate-s72/EG1630UE.BIN').read_bytes()
        for (width, dual), (want71, want72) in self.CASES.items():
            self.assertEqual(self.split(s71, width, dual), want71)
            self.assertEqual(self.split(s72, width, dual), want72)
        changed = {i+b.BASE for i in range(len(s71)-2) if s71[i] != s72[i]}   # last two bytes = CRC
        self.assertTrue(changed and changed <= set(range(0x100bc236, 0x100bc23c)))


class S61SizeTable(unittest.TestCase):
    def test_lookup_returns_new_width(self):
        image = (ROOT/'output/open-gate-s61/EG1630TY.BIN').read_bytes()
        for fn in (0x101e6118, 0x101e6122):
            for code, want in ((0, (1280, 720)), (1, (1920, 1080)), (2, (3328, 2160))):
                u, sp, h = run(image, fn, fn+8, {UC_ARM_REG_R0: code})
                ptr = u.reg_read(UC_ARM_REG_R0)
                self.assertEqual(struct.unpack('<2H', u.mem_read(ptr, 4)), want)
