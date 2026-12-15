# SPDX-License-Identifier: GPL-3.0-or-later
"""S122 verification: S119 capture/record path byte-identical + S120 UV hook for 3248 playback.

  1. Deterministic rebuild from saved S119; body diff == the 10-byte hook at 0x104f4426.
  2. Capture/record path == S114-r1 (camera-proven 3248 files): outside the 0x104f playback
     block and the appended stub, S122 equals S114-r1 byte for byte.
  3. Appended stub == S120's stub byte for byte (same address 0x11e15fd0).
  4. Native 0x104f441e..0x104f4432 in Unicorn: 3248 -> UV at Y+0x7e9000, stride 3248;
     3840/1920/1280 unchanged against stock arithmetic.
  5. Native FUN_104f232a class 0 for 3248 and 3840; ring wraps modulo 7 for both.
  6. Geometry: T1 13/8 out 3446, T2 4000 b492, final-stage right edge (3446-12)*3840/3976 >= 3248,
     square pixels within 0.5 %, size table stock.
"""
import binascii
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(r'Z:\proshivka\emulator')
sys.path[:0] = [str(HERE), str(ROOT / 'tools'), str(ROOT / 'emulator')]
import build_z50 as b  # noqa: E402
import build_open_gate_s122 as s122  # noqa: E402
import build_open_gate_s120 as s120  # noqa: E402
import test_open_gate_s120 as t120  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR, UC_ARM_REG_SP  # noqa: E402

S122 = ROOT / 'output/open-gate-s122/EG1630VW.BIN'
if not S122.exists():
    S122 = HERE / 'out' / 'EG1630VW.BIN'
S114R1 = ROOT / 'output/open-gate-s114/EG1630VL.BIN'
S119 = ROOT / 'output/open-gate-s119/EG1630VQ.BIN'
S120 = ROOT / 'output/open-gate-s120/EG1630VR.BIN'
STUB = 0x11e15fd0


class OpenGateS122Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = S122.read_bytes()
        cls.s114 = S114R1.read_bytes()
        cls.s119 = S119.read_bytes()
        cls.s120 = S120.read_bytes()

    def test_rebuild_and_diff_vs_s119(self):
        rebuilt, report = s122.build()
        self.assertEqual(rebuilt, self.img)
        self.assertEqual(binascii.crc_hqx(self.img, 0), 0)
        body = len(self.s119) - 2
        changed = {b.BASE + i for i in range(body) if self.img[i] != self.s119[i]}
        self.assertTrue(changed and changed <= set(range(s120.UV_HOOK_AT, s120.UV_HOOK_AT + 10)))

    def test_capture_path_equals_s114r1(self):
        body = len(self.s114) - 2
        diff = [b.BASE + i for i in range(body) if self.img[i] != self.s114[i]]
        self.assertTrue(diff)
        self.assertTrue(all(0x104f1600 <= a < 0x104f4500 for a in diff), [hex(a) for a in diff[:8]])

    def test_stub_equals_s120(self):
        n = len(self.img) - 2 - (STUB - b.BASE)
        self.assertEqual(len(self.img), len(self.s120))
        self.assertEqual(self.img[STUB - b.BASE:STUB - b.BASE + n], self.s120[STUB - b.BASE:STUB - b.BASE + n])
        self.assertEqual(self.img[s120.UV_HOOK_AT - b.BASE:s120.UV_HOOK_AT - b.BASE + 10],
                         self.s120[s120.UV_HOOK_AT - b.BASE:s120.UV_HOOK_AT - b.BASE + 10])

    def test_native_uv_offset(self):
        u = t120.make_uc(self.img)
        sp = t120.STACK + 0x4000

        def run(width, height, y=0x8d000000):
            u.reg_write(UC_ARM_REG_SP, sp)
            u.mem_write(sp + 0x20, struct.pack('<4I', y, 0, width, height))
            u.emu_start(0x104f441e | 1, 0x104f4432, count=500)
            self.assertEqual(u.reg_read(UC_ARM_REG_SP), sp)
            uv, stride = struct.unpack_from('<2I', u.mem_read(sp + 0x24, 8))
            return uv - y, stride

        self.assertEqual(run(3248, 2160), (0x7e9000, 3248))
        self.assertEqual(run(3840, 2160), (0x7e9000, 3840))
        self.assertEqual(run(1920, 1080), (0x1fe000, 1920))
        self.assertEqual(run(1280, 720), (0x0e1000, 1280))

    def test_native_decoder_class_and_ring(self):
        u = t120.make_uc(self.img)

        def cls(w, h):
            u.reg_write(UC_ARM_REG_R0, w)
            u.reg_write(UC_ARM_REG_R1, h)
            u.reg_write(UC_ARM_REG_LR, t120.RET | 1)
            u.emu_start(0x104f232a | 1, t120.RET, count=200)
            return u.reg_read(UC_ARM_REG_R0)

        self.assertEqual([cls(3248, 2160), cls(3840, 2160), cls(1920, 1080), cls(1280, 720)], [0, 0, 1, 2])

        def ring(w, idx):
            u.mem_write(t120.CLIP_WIDTH_GLOB, struct.pack('<I', w))
            u.mem_write(t120.RING_IDX_GLOB, bytes([idx]))
            u.reg_write(UC_ARM_REG_SP, t120.STACK + 0x4000)
            u.reg_write(UC_ARM_REG_LR, t120.RET | 1)
            u.reg_write(UC_ARM_REG_R0, 1)
            u.emu_start(0x104f20d2 | 1, t120.RET, count=200)
            return u.mem_read(t120.RING_IDX_GLOB, 1)[0]

        self.assertEqual([ring(3248, 6), ring(3840, 6), ring(1920, 6)], [0, 0, 7])

    def test_geometry_square_and_clean_edge(self):
        s122.check_recipe(self.img)
        t1_out, t1_in = struct.unpack_from('<2H', self.img, s122.T1_TAIL - b.BASE)
        h_step = t1_in / t1_out * 3976 / 3840                # sensor columns per coded column
        v_step = 13 / 8 * 2236 / 2160                       # sensor rows per coded row
        self.assertLess(abs(h_step / v_step - 1), 0.005)
        self.assertGreaterEqual((t1_out - 12) * 3840 / 3976, s122.WIDTH)
        self.assertEqual(s122.WIDTH % 16, 0)

    def test_pipeline_v9(self):
        rec = inspect_firmware(self.img, '4k_record')
        ref = inspect_firmware(self.s114, '4k_record')
        self.assertEqual(rec['isp_failure'], 0)
        for k in ('producer_size', 'stage_producer_size', 'contracts', 'prediction'):
            self.assertEqual(rec[k], ref[k], k)
        for mode in ('fhd_record', 'photo_lv'):
            self.assertEqual(inspect_firmware(self.img, mode)['contracts'],
                             inspect_firmware(self.s114, mode)['contracts'], mode)


if __name__ == '__main__':
    unittest.main()
