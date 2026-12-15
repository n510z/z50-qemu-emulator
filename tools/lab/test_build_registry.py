# SPDX-License-Identifier: GPL-3.0-or-later
"""Э10 (TZ-S109): the S102..S108 list covered by ONE regression run.

The per-build tests (test_open_gate_s102..s107) assert byte-exact builds;
this registry check ties the whole list together in one pass:
  - every output/ EG image matches its sibling manifest sha256;
  - the shipped firmware-builds copies are byte-identical to output/;
  - the chain restored from builders (S78..S101) matches its manifests too.
'Camera-verified' flags come from the manifests and are never inferred here.
"""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = ('open-gate-s102', 'open-gate-s103', 'open-gate-s104', 'open-gate-s105',
            'open-gate-s106', 'open-gate-s107', 'open-gate-s108', 'usb-debug-s70r',
            'open-gate-s94', 'open-gate-s96', 'open-gate-s97', 'open-gate-s98',
            'open-gate-s54', 'open-gate-s50', 'open-gate-s40', 'open-gate-s57',
            'open-gate-s82', 'install-safe')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class BuildRegistryTests(unittest.TestCase):
    def images(self, folder):
        return sorted(folder.glob('EG*.BIN'))

    def test_required_builds_present_with_manifests(self):
        for name in REQUIRED:
            with self.subTest(build=name):
                out = ROOT / 'output' / name
                images = self.images(out)
                self.assertTrue(images, f'{out} has no EG image')
                for image in images:
                    self.assertTrue(image.with_suffix('.json').exists(),
                                    f'{image} lacks its manifest')

    def test_output_images_match_their_manifests(self):
        checked = 0
        for folder in sorted((ROOT / 'output').iterdir()):
            for image in self.images(folder):
                manifest = image.with_suffix('.json')
                if not manifest.exists():
                    continue
                data = json.loads(manifest.read_text(encoding='utf-8'))
                expected = data.get('sha256')
                if not expected:
                    continue
                with self.subTest(image=str(image.relative_to(ROOT))):
                    self.assertEqual(sha(image), expected)
                checked += 1
        self.assertGreaterEqual(checked, 80, 'registry should cover the restored chain')

    def test_firmware_builds_ship_exact_copies(self):
        for name in REQUIRED:
            shipped = ROOT / 'firmware-builds' / name
            if not shipped.is_dir():
                continue
            with self.subTest(build=name):
                for image in self.images(shipped):
                    twin = ROOT / 'output' / name / image.name
                    self.assertTrue(twin.exists(), f'{twin} missing from output/')
                    self.assertEqual(image.read_bytes(), twin.read_bytes())

    def test_camera_verified_flags_are_explicit(self):
        # Builders set camera_verified=False even for builds whose movies were
        # shot on camera (e.g. S102): the flag names whole-build verification,
        # which no S102+ image has. The registry only demands the flag be an
        # explicit boolean, never missing or ambiguous.
        for name in ('open-gate-s102', 'open-gate-s107', 'open-gate-s108'):
            image = self.images(ROOT / 'output' / name)[0]
            data = json.loads(image.with_suffix('.json').read_text(encoding='utf-8'))
            with self.subTest(build=name):
                self.assertIsInstance(data.get('camera_verified'), bool)
                self.assertIsInstance(data.get('open_gate_verified'), bool)
                self.assertFalse(data['camera_verified'])


if __name__ == '__main__':
    unittest.main()
