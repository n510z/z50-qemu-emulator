# SPDX-License-Identifier: GPL-3.0-or-later
"""Э2/Э5 (TZ-S109): ISP bit-6 rule and the MOV finish chain, camera replay.

Camera scenarios encoded (S88/S90-r1/S91/S93):
  control 4000: every frame carries bit 6 (0x40); Stop closes the file --
      0x2240 arrives, four JPEG thumbnails build, event 0x40 posts,
      FUN_10256f12 finalizes (state "closed", mask 0x1f complete).
  S89/S91 3968: statuses 0x21/0x8/0x10 still arrive but bit 6 never does;
      frames stick in the BACKEND queues, at Stop nothing completes:
      job mask 0x19, zero thumbnails, no event 0x40, state "hung_open_file"
      -- the file never closes. T1 width 3446 must NOT cause this (S93).
The chain distinguishes closing from hanging by configuration alone; it never
claims pixels, a bitstream or a decodable movie.
"""
import ctypes
import unittest

from blind_check_lab import load_c_models_lib

T2_WIDTH_REG = 0x20069e7c   # T2 record +0x1a in the high half
T1_WIDTH_REG = 0x20069e70
STATE_HUNG = 3
STATE_CLOSED = 4


class FinishChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc())
        assert cls.m, "model allocation failed"

    @classmethod
    def tearDownClass(cls):
        cls.lib.z50_v6_free(cls.m)

    def configure_t2(self, out_w, in_w=5600):
        self.lib.z50_v6_mmio_write(self.m, T2_WIDTH_REG, 4, out_w << 16)

    def counters(self):
        thumbs, event40, done, stuck, jpeg = (ctypes.c_uint32() for _ in range(5))
        mask = self.lib.z50_v6_finish_counters_export(
            self.m, ctypes.byref(thumbs), ctypes.byref(event40), ctypes.byref(done),
            ctypes.byref(stuck), ctypes.byref(jpeg))
        return mask, thumbs.value, event40.value, done.value, stuck.value, jpeg.value

    def test_e2_bit6_requires_t2_width_4000(self):
        for width, bit6 in ((4000, True), (3968, False), (3446, False)):
            with self.subTest(t2_width=width):
                self.configure_t2(width)
                status = self.lib.z50_v6_isp_frame_status_export(self.m)
                self.assertEqual(bool(status & 0x40), bit6)
                self.assertEqual(status & 0x39, 0x39)   # 0x21|0x8|0x10 always

    def test_e2_t1_width_does_not_matter(self):
        # S93: T1 3446 with T2 4000 keeps bit 6; the rule reads only T2.
        self.configure_t2(4000)
        for width in (3360, 3446, 4000):
            with self.subTest(t1_width=width):
                self.lib.z50_v6_mmio_write(self.m, T1_WIDTH_REG, 4, width << 16 | 5600)
                self.assertTrue(self.lib.z50_v6_isp_frame_status_export(self.m) & 0x40)

    def test_t1_4000_cannot_complete_unconfigured_or_narrow_t2(self):
        self.lib.z50_v6_mmio_write(self.m, T1_WIDTH_REG, 4, 4000 << 16 | 5600)
        for width in (0, 3446):
            with self.subTest(t2_width=width):
                self.configure_t2(width)
                self.assertFalse(self.lib.z50_v6_isp_frame_status_export(self.m) & 0x40)

    def run_recording(self, t2_width, frames=5):
        self.configure_t2(t2_width)
        self.lib.z50_v6_finish_start_export(self.m)
        for _ in range(frames):
            self.lib.z50_v6_finish_frame_export(self.m)
        self.lib.z50_v6_finish_stop_export(self.m)

    def test_control_4000_closes_with_thumbnails_and_event_40(self):
        self.run_recording(4000)
        self.assertEqual(self.lib.z50_v6_finish_state_export(self.m), STATE_CLOSED)
        mask, thumbs, event40, done, stuck, jpeg = self.counters()
        self.assertEqual(mask, 0x1f)               # all five sub-events arrived
        self.assertEqual((thumbs, event40), (4, 1))
        self.assertEqual((done, stuck), (5, 0))
        self.assertNotEqual(jpeg, 0x19)            # job actually started

    def test_s89_s91_3968_hangs_with_open_file(self):
        self.run_recording(3968)
        self.assertEqual(self.lib.z50_v6_finish_state_export(self.m), STATE_HUNG)
        mask, thumbs, event40, done, stuck, jpeg = self.counters()
        self.assertEqual(mask, 0x07)               # statuses only, no bit 6, no 0x2240
        self.assertEqual((thumbs, event40, done), (0, 0, 0))
        self.assertEqual(stuck, 5)
        self.assertEqual(jpeg, 0x19)               # measured S90-r1 job mask

    def test_t1_3446_t2_4000_closes(self):
        # S94/S97 class: narrow T1 does not block closing while T2 stays 4000.
        self.lib.z50_v6_mmio_write(self.m, T1_WIDTH_REG, 4, 3446 << 16 | 5600)
        self.run_recording(4000)
        self.assertEqual(self.lib.z50_v6_finish_state_export(self.m), STATE_CLOSED)

    def test_zero_frames_does_not_close(self):
        # Stop with no completed frame never finalizes: nothing to build
        # thumbnails from. Kept as fail-closed behaviour.
        self.configure_t2(4000)
        self.lib.z50_v6_finish_start_export(self.m)
        self.lib.z50_v6_finish_stop_export(self.m)
        self.assertEqual(self.lib.z50_v6_finish_state_export(self.m), STATE_HUNG)

    def test_frames_outside_recording_are_ignored(self):
        self.configure_t2(4000)
        self.lib.z50_v6_finish_frame_export(self.m)   # before start: no-op
        self.run_recording(4000, frames=2)
        _, _, _, done, _, _ = self.counters()
        self.assertEqual(done, 2)


if __name__ == '__main__':
    unittest.main()
