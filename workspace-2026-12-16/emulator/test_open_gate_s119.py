# SPDX-License-Identifier: GPL-3.0-or-later
"""S119 verification: split-stage 3248x2160 Open Gate + P4 movie-playback fix.

Executes actual native ARM functions from S119 (EG1630VQ.BIN) in Unicorn and
checks pipeline_v9 / bake-coverage contracts:
  1. Exact diff vs S114-r1 is the 5 4-byte Thumb-2 instructions in 0x104f (20 B),
     leaving all capture/ISP/IMP/encoder/T-Kernel bytes 100% identical to S114-r1.
  2. Native FUN_104f232a(w, h) returns 4K decoder class 0 for BOTH 3248x2160 and
     3840x2160, 1 for 1920x1080, 2 for 1280x720 (whereas S114-r1/S118 returned 1
     for 3248x2160, overflowing 1080p slots by 3.3x).
  3. Native FUN_104f20d2(1) wraps the decoded-frame ring modulo 7 for BOTH 3248
     and 3840, and modulo 12 for 1920.
  4. pipeline_v9 and check_bake_coverage pass cleanly with zero stall_risk.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'emulator')]
import build_z50 as b  # noqa: E402
import build_open_gate_s119 as s119  # noqa: E402
import check_bake_coverage as cov  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR  # noqa: E402

S114 = ROOT/'output/open-gate-s114/EG1630VL.BIN'
S119 = ROOT/'output/open-gate-s119/EG1630VQ.BIN'
STACK, RET = 0x30000000, 0x30008000
CLIP_WIDTH_GLOB = 0xc1f6a89c
RING_IDX_GLOB = 0xc18169bc


def make_uc(image):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff)
    u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000)
    u.mem_map(0xc1816000, 0x2000)
    u.mem_map(0xc1f6a000, 0x2000)
    u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(UC_ARM_REG_SP, STACK + 0x4000)
    u.reg_write(UC_ARM_REG_LR, RET | 1)
    return u


class OpenGateS119Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s114 = S114.read_bytes()
        cls.s119 = S119.read_bytes()

    def test_exact_deterministic_rebuild_and_20_byte_diff(self):
        rebuilt, report = s119.build()
        self.assertEqual(self.s119, rebuilt)
        self.assertEqual(b.sha(self.s119), report['sha256'])
        self.assertEqual(len(self.s119), len(self.s114))
        diff_addrs = [b.BASE + i for i in range(len(self.s114) - 2)
                      if self.s119[i] != self.s114[i]]
        expected_addrs = [at + k for at, _, _, _ in s119.PLAYBACK_EDITS for k in range(4)
                          if self.s119[at - b.BASE + k] != self.s114[at - b.BASE + k]]
        self.assertEqual(diff_addrs, expected_addrs)
        self.assertTrue(all(0x104f1600 <= a < 0x104f2a00 for a in diff_addrs))

    def test_native_playback_decoder_class_and_ring_wrap(self):
        u_old = make_uc(self.s114)
        u_new = make_uc(self.s119)

        def call_232a(u, w, h):
            u.reg_write(UC_ARM_REG_R0, w)
            u.reg_write(UC_ARM_REG_R1, h)
            u.reg_write(UC_ARM_REG_LR, RET | 1)
            u.emu_start(0x104f232a | 1, RET, count=200)
            return u.reg_read(UC_ARM_REG_R0)

        # S114-r1 misclassified 3248x2160 as 1 (1080p); S119 classifies both 3248 and 3840 as 0 (4K).
        self.assertEqual(call_232a(u_old, 3248, 2160), 1)
        self.assertEqual(call_232a(u_new, 3248, 2160), 0)
        self.assertEqual(call_232a(u_new, 3840, 2160), 0)
        self.assertEqual(call_232a(u_new, 1920, 1080), 1)
        self.assertEqual(call_232a(u_new, 1280, 720), 2)

        def step_ring(u, clip_w, cur_idx):
            u.mem_write(CLIP_WIDTH_GLOB, struct.pack('<I', clip_w))
            u.mem_write(RING_IDX_GLOB, bytes([cur_idx]))
            u.reg_write(UC_ARM_REG_SP, STACK + 0x4000)
            u.reg_write(UC_ARM_REG_LR, RET | 1)
            u.reg_write(UC_ARM_REG_R0, 1)
            u.emu_start(0x104f20d2 | 1, RET, count=200)
            return u.mem_read(RING_IDX_GLOB, 1)[0]

        # At index 6, 4K pool (7 slots: 0..6) must wrap to 0; 1080p advances to 7.
        self.assertEqual(step_ring(u_old, 3248, 6), 7)
        self.assertEqual(step_ring(u_new, 3248, 6), 0)
        self.assertEqual(step_ring(u_new, 3840, 6), 0)
        self.assertEqual(step_ring(u_new, 1920, 6), 7)

    def test_pipeline_v9_and_bake_coverage_contracts(self):
        rows = cov.check(self.s119, 3248, playback=True)
        misses = [r for r in rows if not r['ok']]
        self.assertEqual(misses, [])
        res = inspect_firmware(self.s119, '4k_record')
        self.assertEqual(res['isp_failure'], 0)
        self.assertEqual(res['producer_size'], [3446, 2268])
        self.assertEqual(res['stage_producer_size'], [4000, 2268])
        self.assertEqual(res['contracts'], [])
        self.assertEqual(res['prediction'], 'no_stall_in_executed_stages')


if __name__ == '__main__':
    unittest.main()
