# SPDX-License-Identifier: GPL-3.0-or-later
"""S130 is archived as DO-NOT-FLASH (docs/research/S131-RU.md, §4).
Reproduce the three specific defects. S131 uses the original scaler path
and supplies a positive control for the same fixtures. No camera or files.
"""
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
from unicorn import UC_HOOK_CODE, UC_ERR_FETCH_UNMAPPED, UcError
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR

IMAGE = (b.ROOT / 'output/open-gate-s130' / s130.OUT_NAME).read_bytes()
BASE_IMAGE = s130.SOURCE[0].read_bytes()
ACCESSOR = s130.ACCESSOR
CACHE = 0x101db010
CENTRAL = 0x1136b1ac
REQUEST = s130.SENSOR_REQUEST


def context(request, image=IMAGE):
    c = Context(image)
    c.map(0xd038c000, 0x1000)
    c.write(0xd038c000, bytes(0x1000))
    c.map(REQUEST & ~0xfff, 0x1000)
    c.write(REQUEST, bytes([request]))

    def clean(u, address, size, unused):
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE, clean, begin=CACHE, end=CACHE)
    return c


def descriptor(c, size_code, entry=0x101271c4):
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
    @classmethod
    def setUpClass(cls):
        cls.control = (b.ROOT / 'output/open-gate-s131/EG1630W3.BIN').read_bytes()
        if b.sha(IMAGE) != '97ef9616626ddd0780ac8deaf52a42a1134fadc7d8ae8fa062222ba46caac42c':
            raise ValueError('Expected the archived, broken S130, not a replacement build')
        if b.sha(cls.control) != '3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7':
            raise ValueError('Expected saved S131 as a positive control')

    def test_h1_h2_calls_outside_eg(self):
        from s125_scaler_probe import disassemble
        for site, wrong_call in ((s130.H1, 0x11e15ff8), (s130.H2, 0x11e1602c)):
            self.assertEqual(disassemble(self.control, site, 4)[0]['instruction'], f'bl #{ACCESSOR:#x}')
            target = struct.unpack_from('<I', IMAGE, site + 4 - b.BASE)[0]
            self.assertEqual((target & ~1) + 4, wrong_call)
            self.assertEqual(disassemble(IMAGE, wrong_call, 4)[0]['instruction'], 'bl #0x121e6118')
        self.assertGreaterEqual(0x121e6118, b.BASE + len(IMAGE))

    def test_h1_fault_precedes_gate_in_all_modes(self):
        for req, code, size in ((5, 2, (3840, 2160)), (6, 2, (3840, 2160)),
                                (5, 0, (1280, 720)), (5, 1, (1920, 1080))):
            with self.subTest(request=req, code=code):
                c = context(req)
                before = bytes(c.u.mem_read(CENTRAL, 24))
                with self.assertRaises(UcError) as fault:
                    descriptor(c, code)
                self.assertEqual(fault.exception.errno, UC_ERR_FETCH_UNMAPPED)
                self.assertEqual(c.u.reg_read(UC_ARM_REG_PC), 0x121e6118)
                self.assertEqual(bytes(c.u.mem_read(CENTRAL, 24)), before)
                self.assertEqual(descriptor(context(req, self.control), code), (size, True))

    def test_h1_overwrites_height_load(self):
        off = 0x10127200 - b.BASE
        self.assertEqual(self.control[off:off+2], bytes.fromhex('4188'))  # ldrh r1,[r0,#2]
        self.assertEqual(IMAGE[off:off+2], bytes.fromhex('00bf'))  # nop
        self.assertEqual(s130.H1_RESUME, 0x10127202)

    def test_h2_second_entry_photo_path(self):
        for image in (IMAGE, self.control):
            self.assertEqual(descriptor(context(5, image), 2, entry=0x10122b76), ((5568, 3128), True))

    def test_coefficients_anisotropic_square(self):
        c = context(5)
        args = (4000, 2236, 4000, 2236, 0, 14, 3248, 2160, 3248, 2160, 0, RAM)
        c.call(0x10127c8e, args)
        w = struct.unpack('<8I', c.u.mem_read(RAM, 32))
        self.assertEqual((w[2] & 0xffffff) / 65536, (4000 << 16) // 3248 / 65536)
        self.assertEqual((w[5] & 0xffffff) / 65536, (2236 << 16) // 2160 / 65536)
        self.assertEqual((w[6] & 0x3fff, (w[6] >> 16) & 0x3fff), (3248, 2160))
        self.assertLess(w[1] & 0x7fffffff, 0x1000000)   # origin y not overflowed

    def test_h3_overwrites_first_half_of_strd(self):
        off = s130.H3_RESUME - b.BASE
        self.assertEqual(self.control[off:off+4], bytes.fromhex('cde90410'))
        self.assertEqual(IMAGE[off:off+4], bytes.fromhex('00bf0410'))

    def test_job_builder_blocked_at_descriptor_before_h3(self):
        from s125_scaler_probe import job_builder
        for width in (3248, 3840):
            self.assertEqual(job_builder(IMAGE, width, 1),
                             {'outcome': 'emulation_error', 'error': 'destination descriptor failed'})
        # S131 keeps the native scaler, so ask explicitly for anisotropic
        # scaling on a synthetic 3248 descriptor. This does not test recording.
        square = job_builder(self.control, 3248, 0)
        stock = job_builder(self.control, 3840, 1)
        self.assertEqual(square['outcome'], 'native_return')
        self.assertEqual(stock['outcome'], 'native_return')
        self.assertAlmostEqual(square['vertical_step'], 2236 / 2160, places=4)
        self.assertAlmostEqual(square['horizontal_step'], 3976 / 3248, places=4)
        # The stock aspect-preserving path rounds its crop to whole pixels.
        self.assertAlmostEqual(stock['horizontal_step'], 3976 / 3840, places=4)
        self.assertAlmostEqual(stock['vertical_step'], 2237 / 2160, places=4)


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