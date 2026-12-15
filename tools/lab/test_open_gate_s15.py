# SPDX-License-Identifier: GPL-3.0-or-later
"""S15 binary/ABI/isolation regressions, not a hardware recording test."""
import binascii
import unittest

from recording_lab import ROOT, MODES, RecordingLab, load_image
from capture_packet_lab import CapturePacketLab, CASES, AREA_FIELDS, SLOT_SIZE, GUARD
import build_open_gate_s15 as build


class OpenGateS15Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s13 = load_image(build.SOURCE)
        cls.s14 = load_image(ROOT/'output/install-safe/EG1630SE.BIN')
        cls.s15 = load_image(ROOT/'output/open-gate-s15/EG1630SF.BIN')

    def test_reproducible_selected_image_and_guards(self):
        actual, report = build.build(self.s13)
        self.assertEqual(actual, self.s15)
        self.assertEqual(len(actual), len(self.s13))
        self.assertEqual(binascii.crc_hqx(actual, 0), 0)
        self.assertTrue(report['reverse_patch_verified'])
        self.assertFalse(report['camera_verified'])
        self.assertFalse(report['open_gate_verified'])
        with self.assertRaisesRegex(ValueError, 'exact saved S13'):
            build.build(self.s14)
        with self.assertRaisesRegex(ValueError, 'exact saved S13'):
            build.build(bytes([self.s13[0] ^ 1])+self.s13[1:])

    def test_entire_native_builder_changes_only_six_area_bytes(self):
        previous, current = CapturePacketLab(self.s14), CapturePacketLab(self.s15)
        for name, fields in CASES:
            for area in (0, 1, 2, 3, 4):
                for packet_mode in (0, 1):
                    with self.subTest(case=name, area=area, packet_mode=packet_mode):
                        old = previous.run(fields, area=area, packet_mode=packet_mode)
                        new = current.run(fields, area=area, packet_mode=packet_mode)
                        self.assertEqual(old['verdict'], 'observed_native_packets', old.get('error'))
                        self.assertEqual(new['verdict'], 'observed_native_packets', new.get('error'))
                        a, b = bytes.fromhex(old['outputs_hex']), bytes.fromhex(new['outputs_hex'])
                        diff = {i for i, (x, y) in enumerate(zip(a, b)) if x != y}
                        wanted = {i*SLOT_SIZE+GUARD+area_offset for i, _, area_offset in AREA_FIELDS}
                        affected = name in ('fhd_record', 'fhd_field4') and area == 2
                        self.assertEqual(diff, wanted if affected else set())
                        if affected:
                            self.assertTrue(all(a[i] == 2 and b[i] == 0 for i in wanted))
                            self.assertTrue(all(p['image_size'] == [1388, 926] for p in new['packets']))
                            self.assertTrue(all(p['offset'] == [5, 3] for p in new['packets']))
                        self.assertTrue(new['shared_state_unchanged'])
                        self.assertTrue(new['guards_intact'])
                        self.assertIsNone(new['recording_started'])
                        self.assertFalse(new['movie_written'])

    def test_all_optional_packet_combinations_and_switching(self):
        lab = CapturePacketLab(self.s15)
        for mask in range(256):
            with self.subTest(mask=mask):
                got = lab.run(dict(mode=1, size=1), mask=mask)
                self.assertEqual(got['verdict'], 'observed_native_packets', got.get('error'))
                self.assertEqual(len(got['packets']), sum(bool(mask & (1 << i)) for i, _, _ in AREA_FIELDS))
                self.assertTrue(all(p['area'] == 0 for p in got['packets']))
        # Same Unicorn context: no forced area leaks into subsequent photo/4K/slow.
        for fields, kind, area in [(dict(mode=1, size=2), 8, 2), (dict(mode=0), 3, 2),
                                   (dict(mode=1, size=1), 3, 0),
                                   (dict(mode=1, size=1, slow=0), 11, 2)]:
            got = lab.run(fields)
            self.assertEqual(got['verdict'], 'observed_native_packets', got.get('error'))
            self.assertTrue(all((p['readout_type'], p['area']) == (kind, area) for p in got['packets']))

    def test_guard_requires_movie_fhd_ordinary_selected_type3(self):
        lab = CapturePacketLab(self.s15)
        for fields, kind in [(dict(mode=1, size=1), 9), (dict(mode=0), 3),
                             (dict(mode=1, size=2), 3), (dict(mode=1, size=1, slow=0), 3)]:
            got = lab.run(fields, selected_type=kind)
            self.assertEqual(got['verdict'], 'observed_native_packets', got.get('error'))
            self.assertTrue(all(p['area'] == 2 for p in got['packets']))

    def test_connected_recording_contracts_all_three_qualities(self):
        previous, current = RecordingLab(self.s13), RecordingLab(self.s15)
        for mode in MODES:
            for quality in (1, 0, 2):
                with self.subTest(mode=mode, quality=quality):
                    old = previous.run(mode, quality, free_bytes=256*1024**3)
                    new = current.run(mode, quality, free_bytes=256*1024**3)
                    self.assertEqual(new, old)
                    self.assertEqual(new['verdict'], 'unknown_after_start_gate')
                    self.assertIsNone(new['recording_started'])
                    self.assertFalse(new['movie_written'])
        for kwargs in ({'card_present': False}, {'free_bytes': 0}):
            got = current.run('1080p30', 2, **kwargs)
            self.assertEqual(got['verdict'], 'native_start_rejected')


if __name__ == '__main__':
    unittest.main(verbosity=2)
