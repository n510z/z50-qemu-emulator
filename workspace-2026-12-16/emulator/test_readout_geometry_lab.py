# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from readout_geometry_lab import ROOT, run

STOCK = ROOT / 'firmware/extracted/z50-eg-stock.bin'


class ReadoutGeometryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run(STOCK)
        cls.selector = {r['case']: r for r in cls.report['selector']}
        cls.geometry = {(g['type'], g['area'], g['flag2']): g for g in cls.report['geometry']}

    def test_no_emulation_errors(self):
        rows = self.report['selector'] + self.report['geometry']
        self.assertEqual([r for r in rows if r['verdict'] == 'emulation_error'], [])

    def test_movie_selector(self):
        expected = {'mode1_rec_size2': 8, 'mode1_rec_size1': 9, 'mode1_rec_size0': 10,
                    'mode1_rec_slow0': 11, 'mode1_f4_size2': 4, 'mode1_f4_size1': 5,
                    'mode0': 3, 'byte1_set': 14, 'f10_and_2b90': 12}
        self.assertEqual({k: self.selector[k]['readout_type'] for k in expected}, expected)

    def test_video_geometry(self):
        uhd, fhd, still_lv = self.geometry[(8, 2, 0)], self.geometry[(9, 2, 0)], self.geometry[(3, 0, 0)]
        self.assertEqual((uhd['full_size'], uhd['image_size'], uhd['scale_products']),
                         ([5600, 3174], [3976, 2236], [5, 7, 5, 7]))
        self.assertEqual((fhd['full_size'], fhd['image_size'], fhd['scale_products']),
                         ([5600, 1058], [1856, 1044], [1, 3, 1, 3]))
        self.assertEqual((still_lv['full_size'], still_lv['image_size']), ([1864, 1242], [1388, 926]))

    def test_full_frame_offsets(self):
        self.assertEqual(self.geometry[(0, 2, 0)]['offset'], [16, 300])
        self.assertEqual(self.geometry[(0, 0, 0)]['image_size'], [5568, 3712])


if __name__ == '__main__':
    unittest.main()
