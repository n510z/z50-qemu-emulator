# SPDX-License-Identifier: GPL-3.0-or-later
"""S127 verification: S126 with the coded width 3248 -> 3296 (full written width of T1 13/8).

  1. Deterministic rebuild from saved S126; body diff == the declared width sites.
  2. The width sites are exactly what the camera-proven S114-r1 recipe derives from the width:
     b107.build(real=True) at 3248 vs 3296 differs in the same 13 bytes (mode rows + 7 stubs).
  3. Final-stage crop model: last coded column reads buffer column 3424.7 < 3446 - 16.
  4. pipeline_v9 / downstream contracts equal S126 (geometry upstream of the encoder unchanged).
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
import build_open_gate_s122 as s122  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import final_scaler_model as fs  # noqa: E402
from downstream_contract_lab import inspect  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402

S127 = ROOT / 'output/open-gate-s127/EG1630W0.BIN'
S126 = ROOT / 'output/open-gate-s126/EG1630VZ.BIN'


class OpenGateS127Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = S127.read_bytes()
        cls.s126 = S126.read_bytes()

    def test_rebuild_and_diff_vs_s126(self):
        rebuilt, report = s127.build()
        self.assertEqual(rebuilt, self.img)
        self.assertEqual(report['sha256'], b.sha(self.img))
        self.assertEqual(binascii.crc_hqx(self.img, 0), 0)
        self.assertEqual(len(self.img), len(self.s126))
        changed = {b.BASE + i for i in range(len(self.img) - 2) if self.img[i] != self.s126[i]}
        allowed = {int(e['address'], 16) + k for e in report['edits'] for k in range(e['bytes'])}
        self.assertTrue(changed and changed <= allowed, sorted(hex(a) for a in changed - allowed))
        s127.check_width(self.img, 3296)

    def test_width_sites_equal_recipe_derivation(self):
        import build_open_gate_s94 as s94
        import build_open_gate_s107 as b107
        keep = s94.WIDTH
        try:
            s94.WIDTH = 3248
            old, _ = b107.build(real=True)
            s94.WIDTH = 3296
            new, _ = b107.build(real=True)
        finally:
            s94.WIDTH = keep
        recipe = {b.BASE + i for i in range(min(len(old), len(new)) - 2) if old[i] != new[i]}
        mine = {b.BASE + i for i in range(len(old) - 2) if self.img[i] != self.s126[i]}
        self.assertEqual(len(recipe), 13)
        self.assertTrue(recipe <= mine)
        for a in recipe:
            self.assertEqual(self.img[a - b.BASE], new[a - b.BASE], hex(a))

    def test_coded_columns_stay_written(self):
        t1_out = struct.unpack_from('<H', self.img, s122.T1_TAIL - b.BASE)[0]
        self.assertEqual(t1_out, 3446)
        self.assertLess(s127.last_buffer_column(3296), t1_out - 16)
        self.assertTrue(fs.edge_clean(3296, t1_out))
        self.assertFalse(fs.edge_clean(3328, t1_out - 16))
        with self.assertRaises(ValueError):
            s127.build(width=3328)
        with self.assertRaises(ValueError):
            s127.build(width=3300)          # not a multiple of 16

    def test_pipeline_and_downstream_equal_s126(self):
        for mode in ('4k_record', 'fhd_record', 'photo_lv'):
            new, ref = inspect_firmware(self.img, mode), inspect_firmware(self.s126, mode)
            for k in ('producer_size', 'stage_producer_size', 'contracts', 'prediction', 'isp_failure'):
                self.assertEqual(new.get(k), ref.get(k), (mode, k))
        new, ref = inspect(self.img), inspect(self.s126)
        for k in ('resizer', 't2_width', 'quarter', 'eighth', 'hazards', 'residuals'):
            self.assertEqual(new[k], ref[k], k)


if __name__ == '__main__':
    unittest.main()
