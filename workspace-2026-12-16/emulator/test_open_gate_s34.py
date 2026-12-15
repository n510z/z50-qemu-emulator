# SPDX-License-Identifier: GPL-3.0-or-later
"""S34: one instruction over S33; native geometry changes only for 4K readout types 4 and 8.

Pipeline lab: reports/pipeline-consistency-s34.json; photo boot: reports/photo-safety-s34.json.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
sys.path.insert(0, str(ROOT/'emulator'))
import build_z50 as b
import build_open_gate_s34 as s34
import readout_geometry_lab as g
from recording_lab import load_image

SAVED = ROOT/'output/open-gate-s34/EG1630T4.BIN'


class OpenGateS34(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = s34.SOURCE.read_bytes()
        cls.raw, cls.report = s34.build(cls.source)

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_only_one_instruction_changed(self):
        diff = [i+b.BASE for i in range(len(self.source)-2) if self.raw[i] != self.source[i]]
        self.assertTrue(diff and all(s34.SITE <= a < s34.SITE+4 for a in diff))

    def test_native_geometry_only_4k_types_change(self):
        before = {(r['type'], r['area'], r['flag2']): r for r in g.geometry_cases(load_image(s34.SOURCE))}
        after = {(r['type'], r['area'], r['flag2']): r for r in g.geometry_cases(load_image(SAVED))}
        for key, r in after.items():
            old = before[key]
            if key[0] in (4, 8):
                self.assertEqual(r['full_size'], [5600, 3728], key)
                self.assertEqual(old['full_size'], [5600, 3174], key)
            else:
                self.assertEqual(r['full_size'], old['full_size'], key)
            self.assertEqual((r['offset'], r['image_size']), (old['offset'], old['image_size']), key)


if __name__ == '__main__':
    unittest.main()
