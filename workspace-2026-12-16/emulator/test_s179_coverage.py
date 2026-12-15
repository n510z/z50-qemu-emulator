# SPDX-License-Identifier: GPL-2.0-or-later
"""Geometric checks only. No guest, camera, SD, encoder or MOV writer."""
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from og_coverage import chart, measure
from sensor_source import image_source
from video_source import video_source


class CoverageTests(unittest.TestCase):
    def check_area(self, image, expected, seed=0):
        result = measure(image, seed)
        self.assertAlmostEqual(result['visible_area_percent'], expected, delta=.16)
        low, high = result['area_range_percent']
        self.assertLessEqual(low, expected)
        self.assertGreaterEqual(high, expected)
        self.assertFalse(result['recording_verified'])
        self.assertFalse(result['physical_sensor_verified'])
        return result

    def test_full_stretched_to_uhd(self):
        result = self.check_area(chart().resize((3840, 2160), Image.Resampling.LANCZOS), 100)
        self.assertTrue(result['uncropped_consistent'])
        self.assertLess(result['area_range_percent'][0], 100)

    def test_cropped_and_stretched_to_lcd(self):
        # Aspect of output matches the target exactly as well as a full preview.
        src = chart()
        for im, expected in ((src, 100), (src.crop((0, 72, 1400, 860)), 100*788/932)):
            result = self.check_area(im.resize((720, 480), Image.Resampling.LANCZOS), expected)
            self.assertEqual(result['uncropped_consistent'], expected == 100)
            if expected < 100:
                self.assertLess(result['area_range_percent'][1], 86)

    def test_asymmetric_crop_with_bars_and_compression(self):
        src = chart(71).crop((140, 87, 1328, 904)).resize((1280, 720), Image.Resampling.LANCZOS)
        stream = io.BytesIO()
        ImageOps.expand(src, (10, 38, 16, 38)).save(stream, format='JPEG', quality=80)
        stream.seek(0)
        with Image.open(stream) as frame:
            result = self.check_area(frame, 100*1188*817/(1400*932), 71)
        for axis, bounds in [('x', (140, 1328)), ('y', (87, 904))]:
            for actual, desired in zip(result[axis]['source_edges_px'], bounds):
                self.assertAlmostEqual(actual, desired, delta=result[axis]['edge_tolerance_px'])

    def test_rejects_unknown_or_insufficient_content(self):
        for image in [Image.new('L', (720, 480)), chart(12), chart().rotate(180),
                      chart().crop((10, 5, 110, 105)).resize((720, 480)),
                      Image.fromarray(np.random.default_rng(4).integers(256, size=(480, 720), dtype='uint8'))]:
            with self.assertRaises(ValueError):
                measure(image)

    def test_video_and_sensor_bayer_inputs(self):
        # Neutral tones let us read CFA codes directly, without demosaicing.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            png, video, raw = folder/'frame.png', folder/'test.z50vid', folder/'scene.le16'
            chart().save(png)
            info = video_source(folder, video)
            self.assertEqual(info['nframes'], 1)
            sensor = image_source(png, raw, 1400, 932, 2800, linearize=True)
            self.assertEqual(sensor['content_box'], [0, 0, 1400, 932])
            plane = np.fromfile(video, '<u2', offset=32).reshape((932, 1400))
            np.testing.assert_array_equal(plane, np.fromfile(raw, '<u2').reshape(plane.shape))
            self.check_area(Image.fromarray((plane >> 4).astype('uint8')), 100)


if __name__ == '__main__':
    unittest.main()
