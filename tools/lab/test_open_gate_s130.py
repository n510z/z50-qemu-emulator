# SPDX-License-Identifier: GPL-3.0-or-later
"""S130 acceptance: native hook behaviour + baked geometry. No camera, no pixels, no file close."""
import struct
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
import build_z50 as b
import build_open_gate_s130 as s130
import build_open_gate_s126 as s126
import build_open_gate_s127 as s127
from z50_native import Context, RAM
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR

IMAGE = (b.ROOT / 'output/open-gate-s130' / s130.OUT_NAME).read_bytes()
BASE_IMAGE = s130.SOURCE[0].read_bytes()
ACCESSOR = s130.ACCESSOR
CACHE = 0x101db010
CENTRAL = 0x1136b1ac
REQUEST = s130.SENSOR_REQUEST


def context(request):
    c = Context(IMAGE)
    c.map(0xd038c000, 0x1000)
    c.write(0xd038c000, bytes(0x1000))
    c.map(REQUEST & ~0xfff, 0x1000)
    c.write(REQUEST, bytes([request]))

    def clean(u, address, size, unused):
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE, clean, begin=CACHE, end=CACHE)
    return c


def descriptor(request, size_code, entry=0x101271c4):
    c = context(request)
    desc, state, chain = RAM, RAM + 0x1000, RAM + 0x8000
    c.word(desc + 4, chain)
    c.word(chain, 0x80000000)
    data = bytearray(0x3000)
    data[0] = size_code if entry == 0x101271c4 else 0
    data[0x170] = 2
    data[0x1a1] = size_code
    c.write(state, data)
    before = bytes(c.u.mem_read(CENTRAL, 24))
    c.call(entry, (desc, state, 0, 0))
    out = bytes(c.u.mem_read(desc, 0x68))
    return struct.unpack_from('<2H', out, 0x22), before == bytes(c.u.mem_read(CENTRAL, 24))


class Hooks(unittest.TestCase):
    def test_h1_4k_movie_gets_private_size(self):
        size, central_ok = descriptor(5, 2)
        self.assertEqual(size, (3248, 2160))
        self.assertTrue(central_ok)

    def test_h1_not_movie_request_keeps_stock(self):
        size, central_ok = descriptor(6, 2)
        self.assertEqual(size, (3840, 2160))
        self.assertTrue(central_ok)

    def test_h1_photo_size_code_keeps_stock(self):
        for code in (0, 1):
            size, central_ok = descriptor(5, code)
            self.assertNotEqual(size, (3248, 2160))
            self.assertTrue(central_ok)

    def test_h2_second_entry_gated(self):
        size, central_ok = descriptor(5, 2, entry=0x10122b76)
        self.assertTrue(central_ok)

    def test_coefficients_anisotropic_square(self):
        c = context(5)
        args = (4000, 2236, 4000, 2236, 0, 14, 3248, 2160, 3248, 2160, 0, RAM)
        c.call(0x10127c8e, args)
        w = struct.unpack('<8I', c.u.mem_read(RAM, 32))
        self.assertEqual((w[2] & 0xffffff) / 65536, (4000 << 16) // 3248 / 65536)
        self.assertEqual((w[5] & 0xffffff) / 65536, (2236 << 16) // 2160 / 65536)
        self.assertEqual((w[6] & 0x3fff, (w[6] >> 16) & 0x3fff), (3248, 2160))
        self.assertLess(w[1] & 0x7fffffff, 0x1000000)   # origin y not overflowed

    def test_h3_forces_aspect0_only_for_3248(self):
        from s125_scaler_probe import job_builder
        ours = job_builder(IMAGE, 3248, 1)          # ask aspect 1; H3 must zero it for dst 3248
        stock = job_builder(IMAGE, 3840, 1)
        self.assertEqual(ours['outcome'], 'native_return')
        self.assertEqual(stock['outcome'], 'native_return')
        self.assertAlmostEqual(ours['vertical_step'], 2236 / 2160, places=4)
        self.assertAlmostEqual(stock['horizontal_step'], stock['vertical_step'], places=4)


class Geometry(unittest.TestCase):
    def test_t1_stock_7_5_full_width(self):
        t1 = IMAGE[s130.T1 - b.BASE:s130.T1 - b.BASE + 0x178]
        stock = s130.STOCK_T1_SRC[0].read_bytes()[s130.T1 - b.BASE:s130.T1 - b.BASE + 0x178]
        self.assertEqual(struct.unpack_from('<2H4B', t1, 0x170), (4000, 5600, 10, 8, 14, 0))
        self.assertEqual(t1[0xd0:0x170], stock[0xd0:0x170])
        self.assertEqual(struct.unpack_from('<H', t1, 0)[0], 3780)

    def test_t2_5_3_clean_vertical(self):
        t2 = IMAGE[s130.T2 - b.BASE:s130.T2 - b.BASE + 0x94]
        self.assertEqual(list(t2[4:8]), [1, 3, 0, 2])
        self.assertEqual(struct.unpack_from('<H', t2, 0x1a)[0], 4000)
        self.assertEqual(struct.unpack_from('<H', t2, 0x6c)[0], 2268)
        self.assertEqual(struct.unpack_from('<H', t2, 22)[0], 3780)

    def test_row5_full_crop(self):
        self.assertEqual(struct.unpack_from('<8I', IMAGE, s130.ROW5 - b.BASE), s130.ROW5_NEW)

    def test_central_and_pyramid_stock(self):
        s127.check_width(IMAGE, 3248)
        for table, w in s126.STOCK:
            self.assertEqual(s126.table_widths(IMAGE, table), [w] * s126.ROWS)

    def test_only_declared_bytes_changed(self):
        import json
        rep = json.loads((b.ROOT / 'output/open-gate-s130' / s130.OUT_NAME).with_suffix('.json').read_text(encoding='utf8'))
        allowed = {int(x, 16) - b.BASE for x in rep['changed_offsets']}
        changed = {i for i in range(len(BASE_IMAGE) - 2) if BASE_IMAGE[i] != IMAGE[i]}
        self.assertTrue(changed <= allowed)
        self.assertEqual(rep['sha256'], b.sha(IMAGE))


if __name__ == '__main__':
    unittest.main(verbosity=2)