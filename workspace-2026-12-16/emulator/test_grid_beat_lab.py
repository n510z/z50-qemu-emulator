# SPDX-License-Identifier: GPL-3.0-or-later
"""Э7 acceptance: beat periods 7.14 / 7.71 / 8.27 reproduced per step."""
import unittest

from grid_beat_lab import coded_period, horizontal_28_present, report


class GridBeatTests(unittest.TestCase):
    def test_camera_periods_reproduced_per_step(self):
        for num, den, measured, _ in (
                (13, 8, 7.14, ''), (3, 2, 7.71, ''), (7, 5, 8.27, '')):
            with self.subTest(step=f'{num}/{den}'):
                self.assertAlmostEqual(coded_period(num, den), measured, delta=0.02)

    def test_monotonic_in_step(self):
        # Smaller step (larger den/num) -> longer coded period.
        self.assertGreater(coded_period(7, 5), coded_period(13, 8))

    def test_report_error_within_tolerance(self):
        data = report()
        self.assertLessEqual(data['max_abs_error'], 0.02)
        self.assertFalse(data['stock_reference']['period_present'])

    def test_horizontal_28_table(self):
        self.assertIs(horizontal_28_present(3446), True)
        self.assertIs(horizontal_28_present(4000), False)
        self.assertIsNone(horizontal_28_present(3328))   # unknown, not guessed

    def test_model_does_not_claim_the_cause(self):
        self.assertIn('unknown', report()['scope'])


if __name__ == '__main__':
    unittest.main()
