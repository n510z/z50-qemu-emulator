# SPDX-License-Identifier: GPL-2.0-or-later
import hashlib
import struct
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from sensor_source import HEIGHT, STRIDE, WIDTH, configure, image_source


class SensorImage(unittest.TestCase):
    def test_full_frame_midgray_is_linear_light(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / 'gray.png'
            raw = image.with_suffix('.raw')
            Image.new('RGB', (2, 2), (128, 128, 128)).save(image)
            manifest = image_source(image, raw, 2, 2, 4, linearize=True)
            self.assertEqual(struct.unpack('<4H', raw.read_bytes()), (884,) * 4)
            self.assertEqual(manifest['transfer'], 'sRGB to linear')

    def test_color_survives_packed_raw_preview(self):
        from native_pipeline_probe import preview_resizer

        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / 'color.png'
            raw = image.with_suffix('.le16')
            packed = image.with_suffix('.raw12')
            color = (224, 128, 32)
            Image.new('RGB', (2, 2), color).save(image)
            image_source(image, raw, 2, 2, 4, linearize=True)
            pairs = struct.iter_unpack('<HH', raw.read_bytes())
            packed.write_bytes(b''.join((a | b << 12).to_bytes(3, 'little') for a, b in pairs))
            preview = preview_resizer(packed, 2, 2, 3)
            with Image.open(preview['preview']) as frame:
                self.assertEqual(frame.getpixel((0, 0)), color)

    def test_cfa_phase_letterbox_padding_and_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / 'scene.png'
            raw = image.with_suffix('.raw')
            Image.new('RGB', (8, 8), (255, 128, 0)).save(image)
            manifest = image_source(image, raw)
            data = raw.read_bytes()
            left = (WIDTH - HEIGHT) // 2
            self.assertEqual(manifest['content_box'], [left, 0, left + HEIGHT, HEIGHT])
            self.assertEqual(manifest['raw_sha256'], hashlib.sha256(data).hexdigest())
            self.assertEqual(manifest['image_sha256'], hashlib.sha256(image.read_bytes()).hexdigest())
            self.assertEqual(len(data), HEIGHT * STRIDE)
            self.assertEqual(data[:2 * left], bytes(2 * left))
            self.assertEqual(struct.unpack_from('<HH', data, 2 * left), (4095, 2056))
            self.assertEqual(struct.unpack_from('<HH', data, STRIDE + 2 * left), (2056, 0))
            self.assertEqual(data[2 * WIDTH:STRIDE], bytes(STRIDE - 2 * WIDTH))
            env = {}
            configure(env, raw)
            self.assertEqual(env['Z50_RAW_NATIVE0_TEST'], str(raw.resolve()))
            self.assertEqual(env['Z50_TG_PAIRED_TEST'], '1')
            with self.assertRaises(FileExistsError):
                image_source(image, raw)
