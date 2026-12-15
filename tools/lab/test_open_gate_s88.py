"""S88 = S87 + IMP output rectangle from RAM: native 0x10111910 runs in Unicorn up to its MMIO stores."""
import binascii, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
import unicorn.arm_const as rc
import build_open_gate_s88 as s88
import build_open_gate_s84 as s84
import build_z50 as b
import test_open_gate_s84 as t84
import test_open_gate_s85 as t85
import test_open_gate_s87 as t87

IMAGE = b.ROOT/'output/open-gate-s88/EG1630UV.BIN'
S87 = s88.SOURCE
STACK, CTX, DESC, RET, MMIO = 0x30000000, 0x30010000, 0x30011000, 0x30008000, 0x20380000
RECT_4K = struct.pack('<HHHH', 14, 2240, 10, 3980)       # y, h, x, w as stored for 4K (table 0x11369494)
RECT_LV = struct.pack('<HHHH', 2, 782, 2, 1388)


def run(path, unit, desc, p=None):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    for base, size in ((STACK, 0x10000), (CTX, 0x3000), (s84.P, 0x1000), (MMIO, 0x80000)):
        u.mem_map(base, size)
    u.mem_write(s84.P, p or bytes([0x55])*0x1000)
    u.mem_write(CTX+4, bytes([unit])); u.mem_write(DESC, desc); u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, RET | 1)
    for n in (4, 5, 6):
        u.reg_write(getattr(rc, f'UC_ARM_REG_R{n}'), 0x1100+n)
    u.reg_write(rc.UC_ARM_REG_R0, CTX); u.reg_write(rc.UC_ARM_REG_R1, DESC)
    u.emu_start(s88.FN | 1, RET, count=200)
    base = MMIO+unit*0x40000
    return (struct.unpack('<I', u.mem_read(base+0x400, 4))[0], struct.unpack('<I', u.mem_read(base+0x40c, 4))[0],
            struct.unpack('<I', u.mem_read(s84.P+s88.OFF_HIT, 4))[0],
            [u.reg_read(getattr(rc, f'UC_ARM_REG_R{n}')) for n in (4, 5, 6)], u.reg_read(rc.UC_ARM_REG_SP))


def params(rect=0x0f6c000a, flag=s88.FLAG_RECT, magic=True):
    p = bytearray(0x1000)
    struct.pack_into('<II', p, 0, s84.P_MAGIC if magic else 0, flag)
    struct.pack_into('<I', p, s88.OFF_RECT, rect)
    return bytes(p)


class S88Rect(unittest.TestCase):
    def test_s87_matches_camera_registers(self):
        for unit in (0, 1):
            got = run(S87, unit, RECT_4K)
            self.assertEqual(got[:2], (0x000e08c0, 0x0f8c000a))

    def test_unarmed_equals_s87(self):
        for unit in (0, 1):
            for desc in (RECT_4K, RECT_LV):
                want = run(S87, unit, desc)
                for p in (None, params(magic=False), params(flag=0x3f)):
                    got = run(IMAGE, unit, desc, p)
                    self.assertEqual(got[:2], want[:2]); self.assertEqual(got[3:], want[3:])

    def test_armed_replaces_only_4k_rect(self):
        for unit in (0, 1):
            got = run(IMAGE, unit, RECT_4K, params())
            self.assertEqual(got[:3], (0x000e08c0, 0x0f6c000a, 1)); self.assertEqual(got[3:], run(S87, unit, RECT_4K)[3:])
            lv = run(IMAGE, unit, RECT_LV, params())
            self.assertEqual(lv[:3], run(S87, unit, RECT_LV)[:2]+(0,))

    def test_exact_rebuild_and_bounded_changes(self):
        image, _ = s88.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S87.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        self.assertTrue(changed and changed <= set(range(s88.SITE, s88.SITE+8)))


def on_s88(cls, module):
    class Wrapped(cls):
        def setUp(self):
            for m in {module, t84, t85, t87}:
                p = patch.object(m, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)
    Wrapped.__name__ = 'S88' + cls.__name__[3:]
    return Wrapped


S88Split = on_s88(t85.S85Split, t85)
S88Lookups = on_s88(t84.S84Lookups, t84)
S88Buffer = on_s88(t84.S84Buffer, t84)
S88Write = on_s88(t84.S84Write, t84)


if __name__ == '__main__': unittest.main()
