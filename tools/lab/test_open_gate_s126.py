# SPDX-License-Identifier: GPL-3.0-or-later
"""S126 verification: S122 + pyramid tables 0x113690e8 / 0x11369160 back to stock 1000 / 500.

  1. Deterministic rebuild from saved S122; body diff == the 10 table halfwords.
  2. Everything S122 is checked for (recipe, stubs, hooks) is unchanged.
  3. Native FUN_10125aa4 / FUN_10125dda (Unicorn, real S126 bytes, 4K record state):
     quarter 1000x567 pitch 4512, eighth 500x284 pitch 1504 = producer at T2 4000;
     S122 gives 861/3888 and 430/1296 (the 27.94-row beat).
  4. pipeline_v9 4K record / FHD / photo contracts equal S122.
"""
import binascii
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'tools'), str(ROOT / 'tools/z50_usb')]
import build_z50 as b  # noqa: E402
import build_open_gate_s122 as s122  # noqa: E402
import build_open_gate_s126 as s126  # noqa: E402
import pyramid_contract as pc  # noqa: E402
from downstream_contract_lab import inspect  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402

S126 = ROOT / 'output/open-gate-s126/EG1630VZ.BIN'
S122 = ROOT / 'output/open-gate-s122/EG1630VW.BIN'


class OpenGateS126Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = S126.read_bytes()
        cls.s122 = S122.read_bytes()

    def test_rebuild_and_diff_vs_s122(self):
        rebuilt, report = s126.build()
        self.assertEqual(rebuilt, self.img)
        self.assertEqual(report['sha256'], b.sha(self.img))
        self.assertEqual(binascii.crc_hqx(self.img, 0), 0)
        self.assertEqual(len(self.img), len(self.s122))
        changed = {b.BASE + i for i in range(len(self.img) - 2) if self.img[i] != self.s122[i]}
        allowed = {t + 4 * r + k for t in (pc.TABLE_22, pc.TABLE_24) for r in range(5) for k in (0, 1)}
        self.assertTrue(changed and changed <= allowed, sorted(hex(a) for a in changed))

    def test_tables_stock_and_recipe_kept(self):
        self.assertEqual(pc.table_widths(self.img, pc.TABLE_22), [1000] * 5)
        self.assertEqual(pc.table_widths(self.img, pc.TABLE_24), [500] * 5)
        saved = s122.QUARTERS
        try:
            s122.QUARTERS = ((pc.TABLE_22, 1000), (pc.TABLE_24, 500))
            s122.check_recipe(self.img)
        finally:
            s122.QUARTERS = saved

    def test_native_pyramid_matches_producer(self):
        new, old = inspect(self.img), inspect(self.s122)
        self.assertEqual(new['quarter'], [1000, 567, 4512])
        self.assertEqual(new['eighth'], [500, 284, 1504])
        self.assertEqual(new['t2_width'], 4000)
        self.assertEqual(new['pyramid']['hazards'], [])
        self.assertNotIn('pyramid_width_mismatch', new['hazards'])
        self.assertEqual(old['quarter'], [861, 567, 3888])
        self.assertIn('pyramid_width_mismatch', old['hazards'])
        self.assertAlmostEqual(old['pyramid']['beat_rows']['quarter'], 27.940003, places=5)
        for r in (new, old):
            self.assertEqual(r['resizer'], [3446, 2268])
            self.assertEqual(r['residuals'], ['unwritten_buffer_columns'])
            self.assertNotIn('resizer_imp_raster_mismatch', r['hazards'])

    def test_pipeline_v9_equals_s122(self):
        for mode in ('4k_record', 'fhd_record', 'photo_lv'):
            new, ref = inspect_firmware(self.img, mode), inspect_firmware(self.s122, mode)
            for k in ('producer_size', 'stage_producer_size', 'contracts', 'prediction', 'isp_failure'):
                self.assertEqual(new.get(k), ref.get(k), (mode, k))


if __name__ == '__main__':
    unittest.main()
