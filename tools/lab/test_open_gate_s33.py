# SPDX-License-Identifier: GPL-3.0-or-later
"""S33 open-gate attempt: 6 table bytes over S13, photo columns untouched, lab correction rule.

Photo boot in QEMU: reports/photo-safety-s33.json; pipeline lab: reports/pipeline-consistency-s33.json.
"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
sys.path.insert(0, str(ROOT/'emulator'))
import build_z50 as b
import build_open_gate_s33 as s33
import pipeline_consistency_lab as lab

SAVED = ROOT/'output/open-gate-s33/EG1630T2.BIN'


class OpenGateS33(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = s33.SOURCE.read_bytes()
        cls.raw, cls.report = s33.build(cls.source)

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_only_4k_columns_changed(self):
        diff = [i+b.BASE for i in range(len(self.source)-2) if self.raw[i] != self.source[i]]
        expected = [s33.MODE_TABLE + r*s33.ROW + c for r in range(3) for c in (12, 13)]
        self.assertEqual(diff, expected)
        for r in range(3):
            row = self.raw[s33.MODE_TABLE-b.BASE+r*s33.ROW:][:s33.ROW]
            self.assertEqual(row[:12], bytes(range(12)))          # photo LV columns
            self.assertEqual(row[12:14], bytes([20, 21]))
            self.assertEqual(row[14:], bytes(range(14, 24)))      # 1080p, 120p, requests 8-11

    def test_mode_21_is_4k_timing_full_height(self):
        modes = {m['mode']: m['halfwords'] for m in lab.sensor_records()}
        diff = [i for i, (x, y) in enumerate(zip(modes[13], modes[21])) if x != y]
        self.assertEqual(diff, [11, 12, 20])
        self.assertEqual((modes[13][12], modes[21][12]), (3174, 3728))
        self.assertEqual(modes[21][5], 850)

    def test_correction_groups(self):
        self.assertEqual(lab.NATIVE_REQUEST[21], 9)
        self.assertEqual(lab.CORRECTION_GROUP[9], lab.CORRECTION_GROUP[5])
        self.assertNotEqual(lab.CORRECTION_GROUP[lab.NATIVE_REQUEST[19]], lab.CORRECTION_GROUP[6])


if __name__ == '__main__':
    unittest.main()
