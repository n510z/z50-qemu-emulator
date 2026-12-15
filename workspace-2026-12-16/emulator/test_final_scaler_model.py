# SPDX-License-Identifier: GPL-3.0-or-later
"""Final scaler model against the native S122 coefficient words (scaler-native.json)."""
import json
import unittest
from pathlib import Path

import final_scaler_model as fs

NATIVE = Path(__file__).resolve().parents[1] / 'reports/s125-research/scaler-native.json'


class FinalScalerTests(unittest.TestCase):
    @unittest.skipUnless(NATIVE.exists(), 'native scaler report missing')
    def test_words_match_native(self):
        cases = json.loads(NATIVE.read_text(encoding='utf8'))['scaler_cases']
        self.assertEqual(len(cases), 4)
        for c in cases:
            with self.subTest(dst=c['destination'], aspect=c['preserve_aspect']):
                w = [int(x, 16) for x in c['words']]
                m = fs.words(tuple(c['source']), tuple(c['destination']))
                self.assertEqual(w[2], m['hstep_q16'])
                self.assertEqual(w[6], m['extent'])
                self.assertEqual(w[3:5] + w[7:], [0, 0, 0])
                if c['preserve_aspect'] == 0:
                    self.assertEqual(w[5], m['vstep_q16'])
                overflow = w[1] >= 0x1000000
                self.assertEqual(overflow, c['preserve_aspect'] == 1 and fs.aspect_overflow(tuple(c['source']), tuple(c['destination'])))

    def test_s122_edge_and_s121r3(self):
        self.assertTrue(fs.edge_clean(3248, 3446))         # S122: ~3375 < 3446 (camera: real right edge)
        self.assertFalse(fs.edge_clean(3248, 3200))        # S121-r3 T1 3200: unwritten columns in file
        self.assertLess(fs.visible_buffer_columns(3316)[1], 3446.5)


if __name__ == '__main__':
    unittest.main()
