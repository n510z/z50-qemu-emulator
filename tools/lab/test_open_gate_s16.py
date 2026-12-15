# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from recording_lab import ROOT, MODES, RecordingLab, load_image
from capture_packet_lab import CapturePacketLab, CASES
from isp_selection_lab import IspSelectionLab
import build_open_gate_s16 as build


class OpenGateS16Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s15 = load_image(build.SOURCE)
        cls.s16 = load_image(ROOT/'output/open-gate-s16-r1/EG1630SG.BIN')

    def test_exact_saved_build(self):
        image, report = build.build(self.s15)
        self.assertEqual(image, self.s16)
        self.assertTrue(report['reverse_patch_verified'])
        self.assertFalse(report['open_gate_verified'])
        # S15 wrapper/trampoline and S13 payload preceding the new ISP hook
        # are byte-identical: all S15 optional-packet/ABI tests still apply.
        start = build.safe.APPEND-build.b.BASE
        self.assertEqual(self.s15[start:start+0x320], self.s16[start:start+0x320])

    def test_native_isp_selection_isolation_all_channels(self):
        previous, current = IspSelectionLab(self.s15), IspSelectionLab(self.s16)
        for name, fields in CASES + [('fhd_field4_2', dict(mode=1, size=1, f4=2)),
                                     ('mode2', dict(mode=2)), ('mode3', dict(mode=3))]:
            for area in (0, 1, 2, 3, 4):
                for channel in (0, 1, 2):
                    with self.subTest(case=name, area=area, channel=channel):
                        old = previous.run(fields, area, channel)
                        new = current.run(fields, area, channel)
                        self.assertEqual(old['verdict'], 'unknown_after_isp_selection', old.get('error'))
                        self.assertEqual(new['verdict'], 'unknown_after_isp_selection', new.get('error'))
                        affected = name in ('fhd_record', 'fhd_field4', 'fhd_field4_2') and area == 2
                        self.assertEqual(new['row_index'], 0 if affected else old['row_index'])
                        if affected:
                            self.assertEqual(new['isp_input'], [1398, 932])
                            self.assertEqual(new['isp_output'], [1388, 926])
                        else:
                            self.assertEqual(new['row_words'], old['row_words'])
                        self.assertEqual(new['statistics_dimensions'], old['statistics_dimensions'])
                        self.assertTrue(new['shared_state_unchanged'])
                        self.assertFalse(new['configuration_executed'])

    def test_packet_and_isp_geometry_agree_for_fhd_full_area(self):
        packet, isp = CapturePacketLab(self.s16), IspSelectionLab(self.s16)
        for fields in (dict(mode=1, size=1), dict(mode=1, size=1, f4=1)):
            p, i = packet.run(fields), isp.run(fields)
            self.assertEqual(p['verdict'], 'observed_native_packets', p.get('error'))
            self.assertEqual(i['verdict'], 'unknown_after_isp_selection', i.get('error'))
            self.assertTrue(all(row['image_size'] == i['isp_output'] for row in p['packets']))
            # An explicit unresolved contract, not a claimed working video mode.
            self.assertEqual(i['statistics_dimensions'], [5600, 1058])
            self.assertFalse(i['movie_written'])

    def test_recording_contract_and_negative_controls(self):
        baseline = RecordingLab(load_image(ROOT/'output/install-safe/EG1630SD.BIN'))
        current = RecordingLab(self.s16)
        for mode in MODES:
            for quality in (1, 0, 2):
                with self.subTest(mode=mode, quality=quality):
                    expected = baseline.run(mode, quality, free_bytes=256*1024**3)
                    actual = current.run(mode, quality, free_bytes=256*1024**3)
                    self.assertEqual(actual, expected)
                    self.assertEqual(actual['verdict'], 'unknown_after_start_gate')
        for kwargs in ({'card_present': False}, {'free_bytes': 0}):
            self.assertEqual(current.run('1080p30', 2, **kwargs)['verdict'], 'native_start_rejected')


if __name__ == '__main__':
    unittest.main(verbosity=2)
