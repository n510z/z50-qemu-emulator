"""S85 = S84 + live IMP tile count: re-implemented split equals the original; armed override equals S72's
hard-coded 6 tiles; all S84 hooks and diagnostics are kept."""
import binascii, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
import unicorn.arm_const as rc
import build_open_gate_s85 as s85
import build_open_gate_s84 as s84
import build_z50 as b
import test_open_gate_s84 as t84

IMAGE = b.ROOT/'output/open-gate-s85/EG1630US.BIN'
S84 = s85.SOURCE
S72 = b.ROOT/'output/open-gate-s72/EG1630UE.BIN'
STACK, DESC = 0x30000000, 0x30010000


def split(path, width, dual, kind=2, p=None):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000); u.mem_map(DESC, 0x1000); u.mem_map(s84.P, 0x1000)
    u.mem_write(s84.P, p or bytes([0x55])*0x40)
    u.mem_write(DESC, bytes([kind, 0, 0, 0])+struct.pack('<H', width))
    u.reg_write(rc.UC_ARM_REG_R0, DESC); u.reg_write(rc.UC_ARM_REG_R1, dual); u.reg_write(rc.UC_ARM_REG_R2, DESC+0x100)
    for n in range(4, 12):
        u.reg_write(getattr(rc, f'UC_ARM_REG_R{n}'), 0x1100+n)
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, STACK+1); u.mem_write(STACK, b'\xfe\xe7')
    u.emu_start(s85.SPLIT | 1, STACK, count=400)
    out = struct.unpack('<4HB', u.mem_read(DESC+0x100, 9))
    regs = [u.reg_read(getattr(rc, f'UC_ARM_REG_R{n}')) for n in range(4, 12)] + [u.reg_read(rc.UC_ARM_REG_SP)]
    return out, regs, struct.unpack('<I', u.mem_read(s84.P+s85.OFF_HIT, 4))[0]


def params(n, width, flag=s85.FLAG_TILES, magic=True):
    p = bytearray(0x40)
    struct.pack_into('<II', p, 0, s84.P_MAGIC if magic else 0, flag)
    struct.pack_into('<HHI', p, s85.OFF_TILES, n, width, 0)
    return bytes(p)


WIDTHS = [64, 512, 1024, 1025, 1392, 1400, 1866, 1968, 1969, 2000, 2400, 3000, 3328, 3440, 3446, 3840, 3857, 4000, 4096, 5600]


class S85Split(unittest.TestCase):
    def test_unarmed_equals_original(self):
        for w in WIDTHS:
            for dual in (0, 1):
                for kind in (0, 2):
                    for p in (None, params(6, w, magic=False), params(6, w, flag=0xf), params(6, w+16)):
                        with self.subTest(w=w, dual=dual, kind=kind):
                            want = split(S84, w, dual, kind)
                            got = split(IMAGE, w, dual, kind, p)
                            self.assertEqual(got[:2], want[:2])
                            self.assertEqual(got[2], 0 if p else 0x55555555)

    def test_armed_six_tiles_match_s72(self):
        self.assertEqual(split(S72, 3446, 1)[0][4], 6)
        got, regs, hits = split(IMAGE, 3446, 1, p=params(6, 3446))
        self.assertEqual(got, split(S72, 3446, 1)[0]); self.assertEqual(hits, 1)
        self.assertEqual(regs, split(S84, 3446, 1)[1])
        got, _, _ = split(IMAGE, 3440, 1, p=params(6, 3440))
        n, first, mid, last = got[4], got[0], got[1], got[2]
        self.assertEqual(n, 6)
        self.assertEqual(first + mid*(n-2) + last - 2*40*(n-1), 3440)
        self.assertEqual(split(IMAGE, 1400, 0, p=params(6, 3440))[0], split(S84, 1400, 0)[0])   # preview untouched


class S85Bytes(unittest.TestCase):
    def test_exact_rebuild_and_only_split_entry(self):
        image, _ = s85.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S84.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        self.assertTrue(changed and changed <= set(range(s85.SPLIT, s85.SPLIT+10)))
        self.assertEqual(image[0x11e13a30-b.BASE:len(src)-2], src[0x11e13a30-b.BASE:len(src)-2])


def on_s85(cls):
    class Wrapped(cls):
        def setUp(self):
            p = patch.object(t84, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)
            if hasattr(super(), 'setUp'):
                super().setUp()
    Wrapped.__name__ = 'S85' + cls.__name__[3:]
    return Wrapped


S85Lookups = on_s85(t84.S84Lookups)
S85SizeTable = on_s85(t84.S84SizeTable)
S85Buffer = on_s85(t84.S84Buffer)
S85Write = on_s85(t84.S84Write)


if __name__ == '__main__': unittest.main()
