# SPDX-License-Identifier: GPL-3.0-or-later
"""Э3/Э4 (TZ-S109): IMP 0x2000 status, b window, phase limit, 3728-row extent.

Every case replays a camera-measured configuration:
  Э3 stock 4000x2268 rect w3980 h2240  -> sync 0xa (working 4K).
  Э3 S78..S87 "Mode B": same rect at input 3968 (and 3440) -> 0x2000.
  Э3 S88 fix: rect shrunk to fit (W-20) -> 0xa again at width 3968.
  Э4 b window 3446: 738/1392 accepted, 492/2708 refused (8-line stall class).
     4000: 280/492/506 accepted. Interior values are flagged as hypotheses.
  Э4 phases: 1/3/4/5 valid, 7 invalid (S53).
  Э4 extent: S54 13/8 out 2268 passes; S52/S55 5/3 out 2236 and S53 23/14 fail.
"""
import ctypes
import unittest

from blind_check_lab import load_c_models_lib

IMP0 = 0x20380000


class ResizerRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()

    def imp_config(self, iw, ih, x, y, w, h):
        m = ctypes.c_void_p(self.lib.z50_v6_alloc())
        for off, val in ((0x48, (iw << 16) | ih), (0x400, (y << 16) | h), (0x40c, (w << 16) | x)):
            self.lib.z50_v6_mmio_write(m, IMP0 + off, 4, val)
        return m

    def sync(self, iw, ih, x, y, w, h):
        m = self.imp_config(iw, ih, x, y, w, h)
        try:
            return self.lib.z50_v6_imp_sync_status_export(m, 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_e3_stock_4k_working_word(self):
        self.assertEqual(self.sync(4000, 2268, 10, 14, 3980, 2240), 0x0a)

    def test_e3_mode_b_reproduces_0x2000(self):
        for iw in (3968, 3440):   # S78..S87 camera inputs with the stock rect
            with self.subTest(input_width=iw):
                self.assertEqual(self.sync(iw, 2268, 10, 14, 3980, 2240), 0x2000)

    def test_e3_s88_shrunk_rectangle_clears_0x2000(self):
        # Rectangle now fits (W-20) exactly at the boundary; camera S88.
        self.assertEqual(self.sync(3968, 2268, 10, 14, 3948, 2240), 0x0a)
        # One pixel over the boundary fails again.
        self.assertEqual(self.sync(3968, 2268, 10, 14, 3949, 2240), 0x2000)

    def test_e3_height_margin_applies_too(self):
        self.assertEqual(self.sync(4000, 2268, 10, 14, 3980, 2249), 0x2000)

    def test_e3_unconfigured_unit_reports_no_word(self):
        m = ctypes.c_void_p(self.lib.z50_v6_alloc())
        try:
            self.assertEqual(self.lib.z50_v6_imp_sync_status_export(m, 0), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_e4_b_window_3446(self):
        for b, verdict in ((738, 1), (1392, 1), (492, 0), (2708, 0)):
            with self.subTest(b=b):
                interior = ctypes.c_bool()
                self.assertEqual(self.lib.z50_v6_isp_b_window_export(3446, b, ctypes.byref(interior)), verdict)
                self.assertFalse(interior.value)

    def test_e4_b_window_4000_and_interior_is_hypothesis(self):
        for b in (280, 492, 506):
            interior = ctypes.c_bool()
            self.assertEqual(self.lib.z50_v6_isp_b_window_export(4000, b, ctypes.byref(interior)), 1)
            self.assertFalse(interior.value)
        interior = ctypes.c_bool()
        self.assertEqual(self.lib.z50_v6_isp_b_window_export(4000, 400, ctypes.byref(interior)), 1)
        self.assertTrue(interior.value)     # interpolated, camera-unverified

    def test_e4_unknown_width_is_refused_not_accepted(self):
        interior = ctypes.c_bool()
        self.assertEqual(self.lib.z50_v6_isp_b_window_export(3440, 741, ctypes.byref(interior)), -1)
        self.assertEqual(self.lib.z50_v6_isp_b_window_export(3968, 506, ctypes.byref(interior)), -1)

    def test_e4_phase_limit(self):
        for phases, ok in ((1, True), (3, True), (4, True), (5, True), (7, False)):
            with self.subTest(phases=phases):
                self.assertEqual(bool(self.lib.z50_v6_isp_phase_count_valid_export(phases)), ok)

    def test_e4_extent_s54_passes_s52_s53_s55_fail(self):
        cases = [  # (out_h, num, den, taps, name)
            (2268, 13, 8, 3, 'S54', True),
            (2236, 5, 3, 4, 'S52/S55', False),
            (2268, 23, 14, 4, 'S53', False),
        ]
        for out_h, num, den, taps, name, ok in cases:
            with self.subTest(step=name):
                consumed = ctypes.c_uint32()
                got = self.lib.z50_v6_isp_vertical_extent_export(
                    out_h, num, den, taps, 3728, ctypes.byref(consumed))
                self.assertEqual(bool(got), ok, f'consumed={consumed.value}')
        # S54 anchor: camera-documented consumption 3686 rows stays within 3728.
        consumed = ctypes.c_uint32()
        self.lib.z50_v6_isp_vertical_extent_export(2268, 13, 8, 3, 3728, ctypes.byref(consumed))
        self.assertLessEqual(consumed.value, 3728)
        self.assertGreaterEqual(consumed.value, 3686)


if __name__ == '__main__':
    unittest.main()
