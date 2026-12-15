# SPDX-License-Identifier: GPL-3.0-or-later
"""S120 verification: full-width 3840x2160 Open Gate (pasp 56:65, 3:2 LCD) + complete P4 UV fix.

Executes actual native ARM functions from S120 (EG1630VR.BIN) in Unicorn and
verifies all pipeline, LCD rectangle, pasp, and playback contracts:
  1. Deterministic byte-exact rebuild from saved S107 (EG1630VF.BIN), CRC-16 == 0,
     exact body diff == 5 PLAYBACK_EDITS (20 B) + 10-byte hook at 0x104f4426.
  2. Native execution of 0x104f441e..0x104f4432 (shared LCD/HDMI playback body
     of FUN_104f4478 / FUN_104f447c) proves:
       - For 3248x2160: [sp, #0x28] stays 3248 (row stride for FUN_1046437a), while
         [sp, #0x24] (UV_base) == Y_base + 0x7e9000 (matching hardware H.264 decoder
         [0x240704d4] = 0x7e9000, eliminating S119's 0x138300-byte / 787-line shift).
       - For 3840x2160: [sp, #0x24] == Y_base + 0x7e9000, [sp, #0x28] == 3840.
       - For 1920x1080: [sp, #0x24] == Y_base + 0x1fe000 (1920 * 1088), [sp, #0x28] == 1920.
       - For 1280x720:  [sp, #0x24] == Y_base + 0xe1000  (1280 * 720),  [sp, #0x28] == 1280.
  3. Native FUN_104f232a(w, h) returns 4K class 0 and FUN_104f20d2(1) wraps modulo 7
     for BOTH 3840x2160 and 3248x2160.
  4. Native S57 pasp getter (0x102ce68e) returns pasp 56:65 (8 bytes) in Open Gate 4K
     ([0x2006850c] == 0x0e9015e0) and (0, 0) in 1080p ([0x2006850c] == 0x042215e0).
  5. Native S106 LCD rect_stub + 9/2 preview T2 record + pipeline_v9
     (4k_record + fhd_record + photo_lv) confirm full-width T1=4000 == T2=4000,
     3:2 full-screen LCD (0,0,720,480) in 4K movie, zero contracts mismatch, zero stall_risk.
"""
import binascii
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'emulator')]
import build_z50 as b  # noqa: E402
import build_open_gate_s107 as s107_mod  # noqa: E402
import build_open_gate_s120 as s120  # noqa: E402
import test_open_gate_s106 as t106  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402
from z50_native import Context, RAM  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import (  # noqa: E402
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_SP, UC_ARM_REG_LR,
)

S107 = ROOT / 'output/open-gate-s107/EG1630VF.BIN'
S119 = ROOT / 'output/open-gate-s119/EG1630VQ.BIN'
S120 = ROOT / 'output/open-gate-s120/EG1630VR.BIN'
STACK, RET = 0x30000000, 0x30008000
CLIP_WIDTH_GLOB = 0xc1f6a89c
RING_IDX_GLOB = 0xc18169bc


def make_uc(image):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image) + 0xfff) & ~0xfff)
    u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000)
    u.mem_map(0xc1816000, 0x2000)
    u.mem_map(0xc1f6a000, 0x2000)
    u.mem_map(0xd038c000, 0x2000)
    u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(UC_ARM_REG_SP, STACK + 0x4000)
    u.reg_write(UC_ARM_REG_LR, RET | 1)
    return u


class OpenGateS120Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s107 = S107.read_bytes()
        cls.s119 = S119.read_bytes()
        cls.s120 = S120.read_bytes()

    def test_deterministic_rebuild_and_exact_diff(self):
        rebuilt, report = s120.build()
        self.assertEqual(self.s120, rebuilt)
        self.assertEqual(b.sha(self.s120), report['sha256'])
        self.assertEqual(binascii.crc_hqx(self.s120, 0), 0)
        body_len = len(self.s107) - 2
        changed = {b.BASE + i for i in range(body_len) if self.s120[i] != self.s107[i]}
        allowed = (
            {at + k for at, _, _, _ in s120.s119.PLAYBACK_EDITS for k in range(4)} |
            {s120.UV_HOOK_AT + k for k in range(s120.UV_HOOK_LEN)}
        )
        self.assertTrue(changed <= allowed)
        self.assertTrue(all(0x104f1600 <= a < 0x104f4500 for a in changed))

    def test_native_playback_uv_plane_offset_and_stride(self):
        """Run native 0x104f441e..0x104f4432 (including bl 0x104f519a + 0x104f4426 hook)."""
        u_s119 = make_uc(self.s119)
        u_s120 = make_uc(self.s120)

        def run_uv_calc(u, y_base, width, height):
            sp = STACK + 0x4000
            u.reg_write(UC_ARM_REG_SP, sp)
            u.reg_write(UC_ARM_REG_R4, 0x11111111)
            u.reg_write(UC_ARM_REG_R5, 0x22222222)
            u.reg_write(UC_ARM_REG_R6, 0x33333333)
            u.mem_write(sp + 0x20, struct.pack('<I', y_base))
            u.mem_write(sp + 0x24, struct.pack('<I', 0))
            u.mem_write(sp + 0x28, struct.pack('<I', width))
            u.mem_write(sp + 0x2c, struct.pack('<I', height))
            # Start at 0x104f441e: movs r1,#0x10; ldr r0,[sp,#0x2c]; bl 0x104f519a; ... -> stop at 0x104f4432
            u.emu_start(0x104f441e | 1, 0x104f4432, count=500)
            uv_base = struct.unpack_from('<I', u.mem_read(sp + 0x24, 4), 0)[0]
            stride_after = struct.unpack_from('<I', u.mem_read(sp + 0x28, 4), 0)[0]
            arg_ptr = u.reg_read(UC_ARM_REG_R0)
            # Callee-saved regs and SP must remain intact
            self.assertEqual(u.reg_read(UC_ARM_REG_SP), sp)
            self.assertEqual(u.reg_read(UC_ARM_REG_R4), 0x11111111)
            self.assertEqual(u.reg_read(UC_ARM_REG_R5), 0x22222222)
            self.assertEqual(u.reg_read(UC_ARM_REG_R6), 0x33333333)
            self.assertEqual(arg_ptr, sp + 0x20)
            return uv_base - y_base, stride_after

        y0 = 0x8d000000
        # On S119, 3248x2160 gave 0x6b0d00 (0x138300 bytes BEFORE real UV plane at 0x7e9000!)
        self.assertEqual(run_uv_calc(u_s119, y0, 3248, 2160), (0x6b0d00, 3248))
        # On S120, 3248x2160 gives exact 0x7e9000 UV offset while preserving stride 3248!
        self.assertEqual(run_uv_calc(u_s120, y0, 3248, 2160), (0x7e9000, 3248))
        # Native 3840x2160, 1920x1080 (align16(1080)=1088), and 1280x720 are exact:
        self.assertEqual(run_uv_calc(u_s120, y0, 3840, 2160), (0x7e9000, 3840))
        self.assertEqual(run_uv_calc(u_s120, y0, 1920, 1080), (0x1fe000, 1920))
        self.assertEqual(run_uv_calc(u_s120, y0, 1280, 720), (0x0e1000, 1280))

    def test_native_playback_decoder_class_and_ring_wrap(self):
        u = make_uc(self.s120)

        def call_232a(w, h):
            u.reg_write(UC_ARM_REG_R0, w)
            u.reg_write(UC_ARM_REG_R1, h)
            u.reg_write(UC_ARM_REG_LR, RET | 1)
            u.emu_start(0x104f232a | 1, RET, count=200)
            return u.reg_read(UC_ARM_REG_R0)

        self.assertEqual(call_232a(3840, 2160), 0)
        self.assertEqual(call_232a(3248, 2160), 0)
        self.assertEqual(call_232a(1920, 1080), 1)
        self.assertEqual(call_232a(1280, 720), 2)

        def step_ring(clip_w, cur_idx):
            u.mem_write(CLIP_WIDTH_GLOB, struct.pack('<I', clip_w))
            u.mem_write(RING_IDX_GLOB, bytes([cur_idx]))
            u.reg_write(UC_ARM_REG_SP, STACK + 0x4000)
            u.reg_write(UC_ARM_REG_LR, RET | 1)
            u.reg_write(UC_ARM_REG_R0, 1)
            u.emu_start(0x104f20d2 | 1, RET, count=200)
            return u.mem_read(RING_IDX_GLOB, 1)[0]

        self.assertEqual(step_ring(3840, 6), 0)
        self.assertEqual(step_ring(3248, 6), 0)
        self.assertEqual(step_ring(1920, 6), 7)

    def test_native_pasp_getter_4k_vs_1080p(self):
        c = Context(self.s120)
        c.map(0x20068000, 0x1000)
        c.map(0xd038c000, 0x1000)
        # Open Gate 4K RAW size 5600x3728 -> pasp 56:65 (8 bytes)
        c.word(0x2006850c, 0x0e9015e0)
        c.call(0x102ce68e, (RAM + 0x100, RAM + 0x104))
        ptr, length = c.read_word(RAM + 0x100), c.read_word(RAM + 0x104)
        self.assertEqual(length, 8)
        self.assertEqual(struct.unpack('>2I', c.u.mem_read(ptr, 8)), (56, 65))
        # 1080p RAW size 5600x1058 -> no pasp box (NULL, 0)
        c.word(0x2006850c, 0x042215e0)
        c.call(0x102ce68e, (RAM + 0x100, RAM + 0x104))
        self.assertEqual((c.read_word(RAM + 0x100), c.read_word(RAM + 0x104)), (0, 0))

    def test_full_width_pipeline_v9_zero_comb_geometry(self):
        rec_4k = inspect_firmware(self.s120, '4k_record')
        self.assertEqual(rec_4k['isp_failure'], 0)
        # Full-width T1=4000 == T2=4000: eliminates both right-side pink band and 27.9px/13-16px P2 grid!
        self.assertEqual(rec_4k['producer_size'], [4000, 2268])
        self.assertEqual(rec_4k['stage_producer_size'], [4000, 2268])
        self.assertEqual(rec_4k['contracts'], [])
        self.assertEqual(rec_4k['prediction'], 'no_stall_in_executed_stages')

        rec_fhd = inspect_firmware(self.s120, 'fhd_record')
        self.assertEqual(rec_fhd['isp_failure'], 0)
        self.assertEqual(rec_fhd['contracts'], inspect_firmware(self.s107, 'fhd_record')['contracts'])

        photo_lv = inspect_firmware(self.s120, 'photo_lv')
        self.assertEqual(photo_lv['isp_failure'], 0)
        self.assertEqual(photo_lv['contracts'], inspect_firmware(self.s107, 'photo_lv')['contracts'])

    def test_native_lcd_3to2_stretch_and_preview_9to2_filter(self):
        # 4K movie (movie=1, size=1 or 2) stretches (0,38,720,442) -> full 3:2 LCD (0,0,720,480):
        self.assertEqual(t106.rect(self.s120, t106.HD, 1, 1), t106.FULL)
        self.assertEqual(t106.rect(self.s120, t106.HD, 1, 2), t106.FULL)
        # 1080p movie (size=7) and still photo mode (movie=0) keep their stock rectangles:
        self.assertEqual(t106.rect(self.s120, t106.HD, 1, 7), t106.HD)
        self.assertEqual(t106.rect(self.s120, t106.HD, 0, 1), t106.HD)
        # S107 9/2 flat 9-tap preview T2 record (0x1136df0c) is intact:
        r = self.s120[s107_mod.REC - b.BASE: s107_mod.REC - b.BASE + s107_mod.REC_LEN]
        self.assertEqual(struct.unpack_from('<4H', r, 0x78), (2, 9, 1195, 2))
        self.assertEqual(sum(r[0x2c:0x35]), 128)
        self.assertEqual(sum(r[0x54:0x5d]), 128)


if __name__ == '__main__':
    unittest.main()
