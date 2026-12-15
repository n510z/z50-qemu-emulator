# SPDX-License-Identifier: GPL-3.0-or-later
"""S126 acceptance: pyramid producer/consumer contract and the 27.94-row grid."""
import unittest

import pyramid_contract as pc
from grid_beat_lab import pyramid_grid, PYRAMID_EVIDENCE


class PyramidContractTests(unittest.TestCase):
    def test_native_pitch_formula(self):
        # FUN_10125aa4: ((W*36+7)>>3)+15 & ~15; camera list header 0x11a0 at 1000, 0x1170 at 992.
        self.assertEqual(pc.stride(1000, 36), 0x11a0)
        self.assertEqual(pc.stride(992, 36), 0x1170)
        self.assertEqual(pc.stride(861, 36), 3888)
        self.assertEqual((pc.stride(500, 24), pc.stride(430, 24)), (1504, 1296))

    def test_s122_beat_matches_camera(self):
        r = pc.check(4000, 861, 430)
        self.assertEqual(len(r['hazards']), 2)
        self.assertAlmostEqual(r['beat_rows']['quarter'], 27.9407, delta=0.002)
        self.assertAlmostEqual(r['beat_rows']['eighth'], 2 * r['beat_rows']['quarter'], delta=1e-4)

    def test_stock_and_s126_have_no_beat(self):
        self.assertEqual(pc.check(4000, 1000, 500)['hazards'], [])
        self.assertEqual(pyramid_grid(3446, 4000, 1000, 500)['present'], False)

    def test_evidence_table_agrees(self):
        for t1, t2, q, e, period, _, ev in PYRAMID_EVIDENCE:
            with self.subTest(ev=ev):
                g = pyramid_grid(t1, t2, q, e)
                self.assertEqual(g['present'], period is not None)
                if period is not None:
                    self.assertAlmostEqual(g['beat_rows']['quarter'], period, delta=0.1)
                    self.assertEqual(g['strong'], t1 < t2)

    def test_live_hook_window_of_s89_line(self):
        # Hook fires only for table width 1000; client now sends T2/4, which is a no-op at 4000.
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools/z50_usb'))
        import z50_params
        ps = z50_params.parameter_set(z50_params.ROOT / 'output/open-gate-s122/EG1630VW.BIN',
                                      width=3446, t2_width=4000, buffer_width=4000, stride=6000, keep_row5=True)
        self.assertEqual((ps['quarter'] & 0xffff, ps['quarter'] >> 16), (1000, 500))


if __name__ == '__main__':
    unittest.main()
