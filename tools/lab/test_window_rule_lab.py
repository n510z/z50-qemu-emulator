# SPDX-License-Identifier: GPL-3.0-or-later
"""Э1 acceptance: the 501 window rule marks 32 and passes 26 and 308.

Also executes the S49/S96 sensor window hook inside the real S96 and S97
images so the classified triples come from live firmware bytes, not constants:
S96's unarmed path still emits the S50 rewrite 32 (lines), S97 emits 26 (clean).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from window_rule_lab import classify, report

import test_open_gate_s96 as s96


def emitted_window_start(image, entries=()):
    """Run the S49 hook inside `image` on a stock window packet; return its start."""
    if not isinstance(image, (bytes, bytearray)):
        image = image.read_bytes()
    context = s96.run(image, s96.WINDOW, True, entries)
    _, frame = s96.sent(context, len(s96.WINDOW))
    return frame[13] | (frame[14] << 8), frame[15] | (frame[16] << 8)


class WindowRuleTests(unittest.TestCase):
    def test_tz_acceptance_marks_32_and_passes_26_and_308(self):
        self.assertEqual(classify(32, 190, 285)['verdict'], 'lines')
        self.assertEqual(classify(26, 190, 285)['verdict'], 'clean')
        self.assertEqual(classify(308, 186, 7)['verdict'], 'clean')

    def test_all_camera_anchors_match(self):
        data = report()
        self.assertTrue(data['all_anchors_match'])
        residuals = [c['start'] for c in data['cases'] if c['verdict'] == 'residual']
        self.assertEqual(residuals, [38])   # documented S96 exception

    def test_rule_is_not_a_movie(self):
        for case in report()['cases']:
            self.assertNotIn('record', case['verdict'])
            self.assertNotIn('movie', case['verdict'])

    def test_s96_image_emits_flagged_s50_window(self):
        image = s96.IMAGE.read_bytes()
        start, rows = emitted_window_start(image)
        self.assertEqual((start, rows), (32, 3728))
        self.assertEqual(classify(start, 190, 285)['verdict'], 'lines')

    def test_s97_image_emits_clean_window(self):
        image = s96.b.ROOT / 'output/open-gate-s97/EG1630V5.BIN'
        start, rows = emitted_window_start(image)
        self.assertEqual((start, rows), (26, 3728))
        self.assertEqual(classify(start, 190, 285)['verdict'], 'clean')


if __name__ == '__main__':
    unittest.main()
