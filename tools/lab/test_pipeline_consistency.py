# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage-agreement lab against hardware reports (user, 2026-10-31).

Hardware: S13 records; S14/S14A blink in 1080p preview; S14B preview fine,
recording turns green/purple; S16-r1 blinks in 1080p. Each failing state must
show a conflict and each working state none. Agreement in S18 is a prediction,
not proof that 1080p records.
"""
import unittest

from recording_lab import ROOT
from pipeline_consistency_lab import run

IMAGES = {
    'S13': 'output/install-safe/EG1630SD.BIN',
    'S14A': 'output/s14-split/S14A/EG1630SH.BIN',
    'S14B': 'output/s14-split/S14B/EG1630SI.BIN',
    'S16-r1': 'output/open-gate-s16-r1/EG1630SG.BIN',
    'S18': 'output/open-gate-s18/EG1630SK.BIN',
    'S19': 'output/open-gate-s19/EG1630SL.BIN',
    'S23': 'output/open-gate-s23/EG1630SQ.BIN',
    'S24': 'output/open-gate-s24/EG1630SS.BIN',
    'S25': 'output/open-gate-s25/EG1630ST.BIN',
}
# case -> consistent?  (hardware outcome in comment)
EXPECTED = {
    'S13': dict(fhd_record=True, fhd_field4=True),       # records
    'S14A': dict(fhd_record=True, fhd_field4=False),     # preview blinks, hangs
    'S14B': dict(fhd_record=False, fhd_field4=True),     # preview ok, recording green/purple
    'S16-r1': dict(fhd_record=False, fhd_field4=False),  # preview blinks
    # Hardware 2026-10-31: S18 recording is green/purple like S14B. Packets, ISP
    # and statistics agree; the post-ISP frame buffer 0x1b (1862x1050, stride
    # 1872) does not fit ISP row 0 (1388..1398 x 926..932).
    'S18': dict(fhd_record=False, fhd_field4=True),
    # S19: green/purple on hardware. Sensor stage (S22 camera table): mode 15
    # 5600x1058 still feeds a pipeline set up for 1864x1242.
    'S19': dict(fhd_record=False, fhd_field4=True),
    # S23: "turn off and on again" on entering 1080p movie, before buffer setup
    # (S23-diag wrote no log): mode 19 under request type 6.
    'S23': dict(fhd_record=False, fhd_field4=False),
    # S24 hardware: 1080p records; even frames correct 3:2, odd frames
    # mis-laid-out. Quarter buffer 0x22 keeps the movie 467x265.
    'S24': dict(fhd_record=False, fhd_field4=False),
    # S25: quarter/eighth buffers 0x22/0x24 in photo layout; unverified.
    'S25': dict(fhd_record=True, fhd_field4=True),
}


class PipelineConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reports = {name: {c['case']: c for c in run(ROOT / path)['cases']}
                       for name, path in IMAGES.items()}

    def test_no_emulation_errors(self):
        for name, cases in self.reports.items():
            for case, row in cases.items():
                self.assertNotEqual(row['verdict'], 'emulation_error', (name, case, row.get('error')))

    def test_matches_hardware_reports(self):
        for name, expected in EXPECTED.items():
            for case, consistent in expected.items():
                row = self.reports[name][case]
                self.assertEqual(row['verdict'] == 'consistent', consistent, (name, case, row['conflicts']))

    def test_4k_and_photo_untouched(self):
        for name, cases in self.reports.items():
            for case in ('4k_record', '4k_field4', 'photo_lv'):
                self.assertEqual(cases[case]['verdict'], 'consistent', (name, case))
                self.assertEqual(cases[case]['isp_row'], self.reports['S13'][case]['isp_row'])

    def test_s18_record_uses_photo_lv_statistics(self):
        row = self.reports['S18']['fhd_record']
        self.assertEqual(row['readout_type'], 3)
        self.assertEqual(row['statistics_dimensions'], [1864, 1242])
        self.assertEqual(row['isp_output'], [1388, 926])
        self.assertTrue(any('frame buffer 0x1b [1862, 1050]' in c for c in row['conflicts']))
        self.assertTrue(any('sensor mode 15 output [5600, 1058]' in c for c in row['conflicts']))

    def test_sensor_chain_matches_camera_registers(self):
        # S21 on hardware: TG rows 1058 (1080p) and 3174 (4K) in S13-based builds.
        self.assertEqual(self.reports['S13']['fhd_record']['sensor_output'], [5600, 1058])
        self.assertEqual(self.reports['S13']['4k_record']['sensor_output'], [5600, 3174])
        for case in ('fhd_record', 'fhd_field4'):
            row = self.reports['S23'][case]
            self.assertEqual((row['sensor_request'], row['sensor_mode']), (6, 19))
            self.assertEqual(row['sensor_output'], [1864, 1242])
            row = self.reports['S24'][case]
            self.assertEqual((row['sensor_request'], row['sensor_column'], row['sensor_mode']), (8, 19, 19))
        # Preview stays the S13 configuration.
        self.assertEqual({k: v for k, v in self.reports['S18']['fhd_field4'].items() if k != 'fields'},
                         {k: v for k, v in self.reports['S13']['fhd_field4'].items() if k != 'fields'})


if __name__ == '__main__':
    unittest.main()
