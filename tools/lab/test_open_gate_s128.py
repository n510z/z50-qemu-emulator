# SPDX-License-Identifier: GPL-3.0-or-later
"""S128 verification: full-sensor readout chain (5/3 both axes, 3780 sensor rows, coded 3216).

Native runs of the real S128 bytes in Unicorn (no sensor, no pixels, no RTOS):
  1. TG writer 0x100d97bc through the new hook: rows 3728 -> 3780 only for request 5 (4K movie);
     1080p (6), photo LV (0) and other row counts are byte-identical to S126.
  2. Sensor ch8 FIFO hook (S50/S97 rewrite): 4K window frame -> (2, 3780); photo LV frame and other
     registers untouched.
  3. RAW writer hook 0x101159d8 (S37): 4K mode-13 struct -> 0x2006850c = 3780 << 16 | 5600;
     1080p struct identical to S126.
  4. T1 writer 0x10115578 and T2 writer 0x10115704: 5/3 registers (out 3360 / tail a 10 8 S 10,
     a 17 num 5, b 492 den 3).
  5. pipeline_v9: 4K record runs without a predicted stall; negative control: the same 5/3 record
     with the old 3728-row input is refused (the S55 camera hang).
  6. Everything downstream of T2 and every non-4K record equal S127/S126.
Camera behaviour of the 3780-row readout is NOT proven by any of this.
"""
import binascii
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'tools'), str(ROOT / 'tools/z50_usb')]
import build_z50 as b  # noqa: E402
import build_diag_s47 as s47  # noqa: E402
import build_open_gate_s73 as s73  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import build_open_gate_s128 as s128  # noqa: E402
from downstream_contract_lab import inspect  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402
from z50_native import Context, RAM  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402
import unicorn.arm_const as rc  # noqa: E402

S128 = ROOT / 'output/open-gate-s128/EG1630W1.BIN'
S126 = ROOT / 'output/open-gate-s126/EG1630VZ.BIN'
TG_FN = 0x100d97bc


def tg_writes(image, rows, request):
    c = Context(image)
    base = struct.unpack_from('<I', image, ((TG_FN + 4) & ~3) + 0x344 - b.BASE)[0]
    c.map(base, 0x1000)
    c.map(s128.SENSOR_REQUEST, 4)
    c.write(s128.SENSOR_REQUEST, bytes([request]))
    st = RAM + 0x100
    c.write(st, struct.pack('<IIH', 5656 | 5600 << 16, 0x00be0038, rows) + bytes(0x30))
    w = {}
    c.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, acc, a, size, v, d: w.__setitem__(a - base, v),
                 begin=base, end=base + 0xfff)
    c.call(TG_FN, (0, st))
    return w


def window(image, frame):
    c = Context(image)
    ctx, buf = 0xc2a00000, 0xc2a00100
    c.map(ctx, 0x1000); c.map(0xd0395000, 0x1000)
    c.map(0xd038c000, 0x4000)               # S84/S96 parameter block P, zero = unarmed (no live patch)
    c.write(buf, struct.pack(f'<{len(frame)}H', *frame))
    c.word(ctx + 0x1c, s47.SIO_DATA); c.word(ctx + 0x28, buf); c.word(ctx + 0x2c, len(frame)); c.word(ctx + 0x30, 0)
    c.u.hook_add(UC_HOOK_CODE, lambda u, a, size, d: u.emu_stop() if a == s47.SIO_RESUME else None)
    c.u.reg_write(rc.UC_ARM_REG_R0, ctx); c.u.reg_write(rc.UC_ARM_REG_SP, 0xc2a00f00)
    c.u.reg_write(rc.UC_ARM_REG_LR, 0x11111111)
    c.u.emu_start(s47.SIO_HOOK | 1, 0, count=6000)
    p = c.read_word(ctx + 0x28)
    return p, list(struct.unpack(f'<{len(frame)}H', bytes(c.u.mem_read(p, 2 * len(frame)))))


def raw_writes(image, x0, y0, w, rows):
    c = Context(image)
    c.map(0x20068000, 0x1000)
    r1, r2 = RAM + 0x200, RAM + 0x300
    c.write(r1, bytes([x0, 0]) + struct.pack('<3H', y0, w, rows) + bytes(8))
    c.write(r2, struct.pack('<2H', 0, y0) + bytes(12))
    out = {}
    c.u.hook_add(UC_HOOK_MEM_WRITE, lambda u, acc, a, size, v, d: out.__setitem__(a, v),
                 begin=0x20068000, end=0x20068fff)
    c.call(0x101159d8, (0, r1, r2))
    return out


def resizer(image):
    c = Context(image)
    c.map(0x20069000, 0x1000); c.map(s73.OVR, s73.OVR_LEN)
    c.call(0x10115578, (1, s128.T1 + 0xd0))
    c.call(0x10115704, (0, RAM + 0x400, s73.RECORD_4K))
    return lambda a, n=1: struct.unpack(f'<{n}I', bytes(c.u.mem_read(a, 4 * n)))


WINDOW_4K = [0x81, 0, 0] + [0] * 10 + [308 & 255, 308 >> 8, 3174 & 255, 3174 >> 8] + [0] * 7


class OpenGateS128Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = S128.read_bytes()
        cls.s126 = S126.read_bytes()

    def test_rebuild_and_declared_diff(self):
        rebuilt, report = s128.build()
        self.assertEqual(rebuilt, self.img)
        self.assertEqual(report['sha256'], b.sha(self.img))
        self.assertEqual(binascii.crc_hqx(self.img, 0), 0)
        base, _ = s127.build(width=s128.WIDTH)
        changed = {b.BASE + i for i in range(len(base) - 2) if self.img[i] != base[i]}
        allowed = {int(e['address'], 16) + k for e in report['edits'] for k in range(e['bytes'])}
        self.assertTrue(changed and changed <= allowed, sorted(hex(a) for a in changed - allowed))
        self.assertEqual(len(self.img) - len(base), report['appended_bytes'])

    def test_tg_hook_gated_on_4k_request(self):
        for rows, req, want in ((3728, 5, 3780), (3728, 6, 3728), (3728, 0, 3728), (1058, 5, 1058), (3174, 5, 3174)):
            new, old = tg_writes(self.img, rows, req), tg_writes(self.s126, rows, req)
            self.assertEqual(new[0x23c], want, (rows, req))
            self.assertEqual(old[0x23c], rows)
            self.assertEqual({k: v for k, v in new.items() if k != 0x23c}, {k: v for k, v in old.items() if k != 0x23c})

    def test_sensor_window_2_3780(self):
        p, f = window(self.img, WINDOW_4K)
        self.assertEqual(f[13:17], [2, 0, 3780 & 255, 3780 >> 8])
        self.assertEqual(window(self.s126, WINDOW_4K)[1][13:17], [26, 0, 3728 & 255, 3728 >> 8])
        self.assertEqual((2 + 190 + 285) % 12, (308 + 186 + 7) % 12)   # camera-proven row law (S96)
        photo = list(WINDOW_4K); photo[13:17] = [106, 0, 1132 & 255, 1132 >> 8]
        self.assertEqual(window(self.img, photo)[1], photo)
        other = [0x81, 8, 0, 2, 0, 0x3b]
        self.assertEqual(window(self.img, other)[1], other)

    def test_raw_hook_rows(self):
        new, old = raw_writes(self.img, 56, 186, 5600, 3174), raw_writes(self.s126, 56, 186, 5600, 3174)
        self.assertEqual(new[0x2006850c], 3780 << 16 | 5600)
        self.assertEqual(old[0x2006850c], 3728 << 16 | 5600)
        self.assertEqual(new[0x20068508], old[0x20068508])
        self.assertEqual(raw_writes(self.img, 56, 110, 5600, 1058), raw_writes(self.s126, 56, 110, 5600, 1058))

    def test_native_resizer_registers(self):
        r = resizer(self.img)
        self.assertEqual(r(0x20069e70)[0], 3360 << 16 | 5600)
        self.assertEqual(r(0x20069e74)[0], 10 << 16 | 8 << 8 | 10)
        self.assertEqual(r(0x20069ee8)[0], 17 << 16 | 5)
        self.assertEqual(r(0x20069eec)[0] >> 16, 492)
        self.assertEqual((r(0x20069eec)[0] >> 1) & 0x7fff, 3)
        ref = resizer(self.s126)
        self.assertEqual(ref(0x20069e70)[0], 3446 << 16 | 5600)
        self.assertEqual(ref(0x20069ee8)[0], 17 << 16 | 13)

    def test_pipeline_accepts_and_negative_control(self):
        r = inspect_firmware(self.img, '4k_record')
        self.assertEqual((r['producer_size'], r['stage_producer_size']), ([3360, 2268], [4000, 2268]))
        self.assertEqual((r['isp_failure'], r['contracts'], r['prediction']), (0, [], 'no_stall_in_executed_stages'))
        bad = bytearray(self.img)
        bad[s128.T2 + 22 - b.BASE:s128.T2 + 24 - b.BASE] = struct.pack('<H', 3728)
        r = inspect_firmware(bytes(bad), '4k_record')
        self.assertNotEqual(r['prediction'], 'no_stall_in_executed_stages', r)

    def test_downstream_and_other_modes_unchanged(self):
        new = inspect(self.img)
        self.assertEqual(new['t2_width'], 4000)
        self.assertEqual(new['quarter'], [1000, 567, 4512])
        self.assertEqual(new['eighth'], [500, 284, 1504])
        self.assertEqual(new['hazards'], [])
        for mode in ('fhd_record', 'photo_lv'):
            a, ref = inspect_firmware(self.img, mode), inspect_firmware(self.s126, mode)
            for k in ('producer_size', 'stage_producer_size', 'contracts', 'prediction', 'isp_failure'):
                self.assertEqual(a.get(k), ref.get(k), (mode, k))
        for name, at, n in (('T1 type 0 photo', 0x1136c414, 0x178), ('T2 type 0 photo', 0x1136db94, 0x94),
                            ('T1 type 3 1080p', 0x1136d2c4, 0x178), ('T2 type 9 1080p', 0x1136e15c, 0x94),
                            ('ISP row 5', 0x11e07e64, 32), ('central size table', 0x1136b1ac, 24)):
            self.assertEqual(self.img[at - b.BASE:at - b.BASE + n], self.s126[at - b.BASE:at - b.BASE + n], name)


if __name__ == '__main__':
    unittest.main()
